"""评测引擎 v2：修复 samples 查询为空的 bug

关键修复：
1. 增加详细日志，每一步都打印
2. samples 查询失败时不静默 mark done，改成 mark failed
3. 用更保险的查询写法
"""
import json
import time
import logging
import asyncio
from typing import List, Dict, Any
from datetime import datetime

from sqlmodel import Session as DBSession, select

from app.models.chat import get_engine
from app.models.eval import EvalDataset, EvalSample, EvalRun, EvalResult
from app.services.llm import get_llm
from app.services.retriever import get_retriever
from app.services.rag_service import get_rag_service

logger = logging.getLogger(__name__)


JUDGE_PROMPT = """你是评测专家。请基于参考答案，对系统的实际回答进行打分。

【问题】
{question}

【参考答案】
{expected}

【系统实际回答】
{actual}

请从两个维度打分，每项 0-1（保留两位小数）：

1. **faithfulness（忠实度）**：实际回答是否基于事实、没有编造内容（参考期望答案判断）
2. **relevance（相关度）**：实际回答是否真正回应了用户问题（即使表达方式不同）

严格按以下 JSON 输出，不要其他说明：
{{"faithfulness": 0.xx, "relevance": 0.xx, "reason": "一句话理由"}}"""


CONFIGS = {
    "baseline": {
        "name": "Baseline（纯向量）",
        "description": "纯向量检索，无 BM25，无 Multi-Query，无 Agent",
    },
    "hybrid": {
        "name": "Hybrid（向量+BM25）",
        "description": "向量 + BM25 混合检索 + RRF 融合",
    },
    "multi_query": {
        "name": "Multi-Query",
        "description": "Hybrid + LLM 查询改写",
    },
    "agentic": {
        "name": "Agentic（完整 Agent）",
        "description": "完整 Agent 模式，自主选择工具",
    },
}


class EvalEngine:
    def __init__(self):
        self.llm = get_llm()
        self.retriever = get_retriever()
        self.rag = get_rag_service()

    async def run_eval(self, run_id: int):
        """跑一次完整评测（后台任务）"""
        logger.info(f"========== 开始评测 Run #{run_id} ==========")

        # 1. 加载 run 和 samples（独立事务，立即关闭）
        try:
            with DBSession(get_engine()) as db:
                run = db.get(EvalRun, run_id)
                if not run:
                    logger.error(f"Run #{run_id} 不存在")
                    return

                logger.info(
                    f"Run #{run_id}: dataset_id={run.dataset_id}, "
                    f"config={run.config_name}"
                )

                # 用更直白的查询，避免 SQLModel 字段引用问题
                stmt = select(EvalSample).where(
                    EvalSample.dataset_id == run.dataset_id
                )
                samples = db.exec(stmt).all()

                # 转成纯 dict 列表，脱离 ORM session
                sample_data = [
                    {
                        "id": s.id,
                        "dataset_id": s.dataset_id,
                        "question": s.question,
                        "expected_answer": s.expected_answer,
                        "expected_keywords": s.expected_keywords,
                        "doc_ids": s.doc_ids,
                    }
                    for s in samples
                ]

                logger.info(
                    f"Run #{run_id}: 查到 {len(sample_data)} 个样本"
                )

                run.total_samples = len(sample_data)
                run.status = "running"
                db.add(run)
                db.commit()

            if not sample_data:
                logger.error(
                    f"Run #{run_id}: 数据集 {run.dataset_id} 下没有样本！"
                    f"请检查 eval_samples 表"
                )
                self._mark_failed(run_id, "数据集下没有样本")
                return

        except Exception as e:
            logger.exception(f"Run #{run_id} 初始化失败: {e}")
            self._mark_failed(run_id, f"初始化失败: {e}")
            return

        # 2. 并发跑（限制并发数）
        config_name = None
        with DBSession(get_engine()) as db:
            run = db.get(EvalRun, run_id)
            config_name = run.config_name if run else None

        if not config_name:
            self._mark_failed(run_id, "无法读取 config_name")
            return

        logger.info(f"Run #{run_id}: 开始跑 {len(sample_data)} 个样本，config={config_name}")

        semaphore = asyncio.Semaphore(2)  # 降到 2 防 LLM 限流
        tasks = [
            self._run_single_sample(run_id, sample, config_name, semaphore)
            for sample in sample_data
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 统计 task 级别的异常
        task_errors = [r for r in results if isinstance(r, Exception)]
        if task_errors:
            logger.warning(
                f"Run #{run_id}: {len(task_errors)} 个 task 抛出异常"
            )
            for e in task_errors[:3]:
                logger.warning(f"  Task 异常: {e}")

        # 3. 标记完成
        self._mark_done(run_id)
        logger.info(f"========== 评测 Run #{run_id} 完成 ==========")

    async def _run_single_sample(
        self,
        run_id: int,
        sample: Dict[str, Any],
        config_name: str,
        semaphore: asyncio.Semaphore,
    ):
        """跑单个测试样本"""
        async with semaphore:
            sample_id = sample["id"]
            logger.info(
                f"Run #{run_id} Sample #{sample_id}: "
                f"开始 - Q: {sample['question'][:50]}"
            )

            try:
                # 1. 跑配置，得到实际答案
                start = time.time()
                actual = await self._run_config(config_name, sample)
                latency_ms = int((time.time() - start) * 1000)

                logger.info(
                    f"Sample #{sample_id}: 答案生成完成 ({latency_ms}ms), "
                    f"长度 {len(actual)}"
                )

                # 2. 关键词命中率
                expected_keywords = sample["expected_keywords"]
                hits = sum(
                    1 for kw in expected_keywords
                    if kw.lower() in actual.lower()
                )

                # 3. LLM-as-Judge
                judge = await self._llm_judge(
                    question=sample["question"],
                    expected=sample["expected_answer"],
                    actual=actual,
                )

                # 4. 持久化
                with DBSession(get_engine()) as db:
                    result = EvalResult(
                        run_id=run_id,
                        sample_id=sample_id,
                        actual_answer=actual,
                        keyword_hits=hits,
                        keyword_total=len(expected_keywords),
                        faithfulness=judge.get("faithfulness", 0),
                        relevance=judge.get("relevance", 0),
                        latency_ms=latency_ms,
                        judge_reason=judge.get("reason"),
                    )
                    db.add(result)

                    run = db.get(EvalRun, run_id)
                    if run:
                        run.completed_samples += 1
                        db.add(run)
                    db.commit()

                logger.info(
                    f"Sample #{sample_id} 完成: "
                    f"keywords {hits}/{len(expected_keywords)}, "
                    f"faith={judge.get('faithfulness')}, "
                    f"rel={judge.get('relevance')}, {latency_ms}ms"
                )

            except Exception as e:
                logger.exception(f"Sample #{sample_id} 失败: {e}")
                # 把失败也存进 DB，方便排查
                try:
                    with DBSession(get_engine()) as db:
                        result = EvalResult(
                            run_id=run_id,
                            sample_id=sample_id,
                            actual_answer=f"[ERROR] {type(e).__name__}: {str(e)[:500]}",
                            keyword_total=len(sample["expected_keywords"]),
                        )
                        db.add(result)
                        run = db.get(EvalRun, run_id)
                        if run:
                            run.completed_samples += 1
                            db.add(run)
                        db.commit()
                except Exception as save_e:
                    logger.error(f"保存失败结果时再次出错: {save_e}")

    async def _run_config(
        self,
        config_name: str,
        sample: Dict[str, Any],
    ) -> str:
        """按配置执行检索 + 生成"""
        query = sample["question"]
        doc_ids = sample["doc_ids"] if sample["doc_ids"] else None

        logger.debug(f"_run_config: {config_name}, doc_ids={doc_ids}")

        if config_name == "baseline":
            hits = self.retriever.vector_store.search(
                query, top_k=5, doc_ids=doc_ids
            )
            logger.debug(f"  baseline: 检索到 {len(hits)} 个 chunk")
            return await self._generate_from_hits(query, hits)

        elif config_name == "hybrid":
            hits = self.retriever.retrieve(query, top_k=5, doc_ids=doc_ids)
            logger.debug(f"  hybrid: 检索到 {len(hits)} 个 chunk")
            return await self._generate_from_hits(query, hits)

        elif config_name == "multi_query":
            hits = await self.retriever.retrieve_async(
                query=query, top_k=5,
                doc_ids=doc_ids, use_multi_query=True,
            )
            logger.debug(f"  multi_query: 检索到 {len(hits)} 个 chunk")
            return await self._generate_from_hits(query, hits)

        elif config_name == "agentic":
            full_answer = ""
            async for line in self.rag.chat_stream(
                query=query, history=None, doc_ids=doc_ids,
            ):
                try:
                    event = json.loads(line.strip())
                    if event.get("type") == "delta":
                        full_answer += event["data"]
                except Exception:
                    pass
            logger.debug(f"  agentic: 答案长度 {len(full_answer)}")
            return full_answer

        else:
            raise ValueError(f"未知配置: {config_name}")

    async def _generate_from_hits(
        self,
        query: str,
        hits: List[Dict[str, Any]],
    ) -> str:
        if not hits:
            return "（未检索到相关内容）"

        context_parts = [f"[{i+1}] {h['text']}" for i, h in enumerate(hits)]
        context = "\n\n".join(context_parts)

        messages = [
            {
                "role": "user",
                "content": (
                    f"基于以下文档内容回答问题。\n\n"
                    f"文档：\n{context}\n\n问题：{query}\n\n"
                    f"请简洁回答。"
                ),
            }
        ]

        full = ""
        async for delta in self.llm.stream_chat(messages, temperature=0.3):
            full += delta
        return full

    async def _llm_judge(
        self,
        question: str,
        expected: str,
        actual: str,
    ) -> Dict[str, Any]:
        try:
            prompt = JUDGE_PROMPT.format(
                question=question, expected=expected, actual=actual,
            )
            messages = [{"role": "user", "content": prompt}]
            full = ""
            async for delta in self.llm.stream_chat(messages, temperature=0.0):
                full += delta

            start = full.find("{")
            end = full.rfind("}")
            if start == -1 or end == -1:
                logger.warning(f"Judge 输出无 JSON: {full[:200]}")
                return {"faithfulness": 0, "relevance": 0, "reason": "JSON 解析失败"}

            data = json.loads(full[start:end + 1])
            return {
                "faithfulness": float(data.get("faithfulness", 0)),
                "relevance": float(data.get("relevance", 0)),
                "reason": data.get("reason", ""),
            }
        except Exception as e:
            logger.warning(f"LLM judge 失败: {e}")
            return {
                "faithfulness": 0, "relevance": 0,
                "reason": f"打分失败: {e}",
            }

    def _mark_done(self, run_id: int):
        with DBSession(get_engine()) as db:
            run = db.get(EvalRun, run_id)
            if not run:
                return

            results = db.exec(
                select(EvalResult).where(EvalResult.run_id == run_id)
            ).all()

            logger.info(f"Run #{run_id}: 统计 {len(results)} 条结果")

            if results:
                run.keyword_hit_rate = sum(
                    r.keyword_hits / max(r.keyword_total, 1) for r in results
                ) / len(results)
                run.faithfulness_avg = sum(r.faithfulness for r in results) / len(results)
                run.relevance_avg = sum(r.relevance for r in results) / len(results)
                run.latency_avg_ms = sum(r.latency_ms for r in results) / len(results)

            run.status = "done"
            run.finished_at = datetime.now()
            db.add(run)
            db.commit()
            logger.info(
                f"Run #{run_id} done: "
                f"keyword={run.keyword_hit_rate:.2f}, "
                f"faith={run.faithfulness_avg:.2f}, "
                f"rel={run.relevance_avg:.2f}"
            )

    def _mark_failed(self, run_id: int, error: str):
        with DBSession(get_engine()) as db:
            run = db.get(EvalRun, run_id)
            if run:
                run.status = "failed"
                run.error = error[:500]
                run.finished_at = datetime.now()
                db.add(run)
                db.commit()
                logger.error(f"Run #{run_id} 标记失败: {error}")


_eval_engine = None


def get_eval_engine() -> EvalEngine:
    global _eval_engine
    if _eval_engine is None:
        _eval_engine = EvalEngine()
    return _eval_engine
