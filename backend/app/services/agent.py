"""ReAct Agent v4

修复：
1. 答案复读 bug：第一轮直接回答时用 msg.content，不再重发 messages（避免复读问题）
2. 走过工具后用干净的总结提示，不把原始 system 重发
3. summary 类问题也会调 get_document_summary 工具，保证有"思考过程"
"""
import json
import logging
from typing import AsyncGenerator, List, Dict, Any, Optional

from openai import AsyncOpenAI

from app.services.tools import get_tool_registry
from app.services.llm import get_llm
from app.core.config import settings

logger = logging.getLogger(__name__)


AGENT_SYSTEM_PROMPT = """你是 PaperMind，一个智能论文阅读助手 Agent。你必须使用工具来回答用户关于已上传文档的问题。

## 强制规则
1. **任何关于文档内容的问题，你都必须先调用工具获取信息，再回答**
   - 宏观问题（"讲什么"、"总结"、"贡献"、"研究方向"）→ 调用 get_document_summary
   - 细节问题（"X 怎么实现"、"实验数据"）→ 调用 search_documents
   - 对比问题 → 调用 compare_documents
2. **绝对不要在没有调用任何工具的情况下直接回答文档相关问题**
3. 如果工具返回"摘要未就绪"，立即改用 search_documents 检索原文
4. 拿到工具结果后，用简洁的中文回答，不要复述用户的问题，直接给出答案内容
5. 不要编造工具没有返回的信息

## 回答格式
- 直接给出答案，不要用"你问的是..."、"关于你的问题..."这类开场白
- 不要重复用户的问题
- 简洁、有条理，必要时分点"""


# 走过工具后，让 LLM 总结的干净提示
FINAL_ANSWER_INSTRUCTION = """基于上面工具返回的信息，现在直接回答用户的问题。

要求：
- 直接给出答案内容，不要重复用户的问题
- 不要用"你问的是"、"根据你的问题"这类开场白
- 简洁、准确、有条理
- 只使用工具返回的真实信息，不要编造"""


MAX_ITERATIONS = 6


class AgentEngine:
    def __init__(self):
        self.tool_registry = get_tool_registry()
        self._init_client()

    def _init_client(self):
        provider = settings.LLM_PROVIDER.lower()

        if provider == "openai":
            api_key = settings.OPENAI_API_KEY
            base_url = settings.OPENAI_BASE_URL
            model = settings.OPENAI_MODEL
        elif provider == "deepseek":
            api_key = settings.DEEPSEEK_API_KEY
            base_url = settings.DEEPSEEK_BASE_URL
            model = settings.DEEPSEEK_MODEL
        elif provider in ("aliyun", "dashscope"):
            api_key = getattr(settings, "ALIYUN_API_KEY", "") or getattr(settings, "DASHSCOPE_API_KEY", "")
            base_url = getattr(settings, "ALIYUN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
            model = getattr(settings, "ALIYUN_MODEL", "qwen-plus")
        elif provider == "moonshot":
            api_key = getattr(settings, "MOONSHOT_API_KEY", "")
            base_url = getattr(settings, "MOONSHOT_BASE_URL", "https://api.moonshot.cn/v1")
            model = getattr(settings, "MOONSHOT_MODEL", "moonshot-v1-8k")
        else:
            api_key = settings.OPENAI_API_KEY
            base_url = settings.OPENAI_BASE_URL
            model = settings.OPENAI_MODEL
            logger.warning(f"未知 provider '{provider}'，回退 OPENAI_*")

        if not api_key:
            raise ValueError(f"provider '{provider}' 的 API key 未配置")

        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        logger.info(f"AgentEngine: provider={provider}, model={model}")

    async def run_stream(
        self,
        query: str,
        history: Optional[List[Dict[str, str]]] = None,
        doc_ids: Optional[List[str]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT}
        ]

        if history:
            for m in history[-6:]:
                messages.append({"role": m["role"], "content": m["content"]})

        user_content = query
        if doc_ids:
            user_content = (
                f"[上下文：用户选定了文档 ID = {doc_ids}，请优先在这些文档中查找]\n\n"
                f"用户问题：{query}"
            )
        messages.append({"role": "user", "content": user_content})

        tools = self.tool_registry.get_schemas()

        collected_sources: List[Dict[str, Any]] = []
        seen_chunk_ids = set()
        used_any_tool = False

        for iteration in range(MAX_ITERATIONS):
            try:
                # 第一轮强制调用工具（tool_choice="required"），避免 qwen 偷懒直接答
                tool_choice = "required" if iteration == 0 else "auto"

                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=tools,
                    tool_choice=tool_choice,
                    temperature=0.3,
                )

                msg = response.choices[0].message

                assistant_msg: Dict[str, Any] = {
                    "role": "assistant",
                    "content": msg.content,
                }
                if msg.tool_calls:
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                messages.append(assistant_msg)

                if msg.tool_calls:
                    used_any_tool = True
                    for tc in msg.tool_calls:
                        tool_name = tc.function.name
                        try:
                            tool_args = json.loads(tc.function.arguments or "{}")
                        except json.JSONDecodeError:
                            tool_args = {}

                        yield {
                            "type": "tool_call",
                            "data": {
                                "id": tc.id,
                                "name": tool_name,
                                "args": tool_args,
                                "iteration": iteration + 1,
                            },
                        }

                        tool = self.tool_registry.get(tool_name)
                        if not tool:
                            result = f"未知工具: {tool_name}"
                        else:
                            try:
                                if tool_name == "search_documents":
                                    result_obj = await tool.execute_detailed(**tool_args)
                                    result = result_obj["text"]
                                    for hit in result_obj.get("hits", []):
                                        chunk_id = hit.get("id")
                                        if chunk_id and chunk_id not in seen_chunk_ids:
                                            seen_chunk_ids.add(chunk_id)
                                            collected_sources.append({
                                                "index": len(collected_sources) + 1,
                                                "doc_id": hit["metadata"].get("doc_id"),
                                                "doc_name": hit["metadata"]["doc_name"],
                                                "chunk_index": hit["metadata"]["chunk_index"],
                                                "page_number": hit["metadata"].get("page_number"),
                                                "text": hit["text"][:200] + ("..." if len(hit["text"]) > 200 else ""),
                                                "score": hit.get("score", 0),
                                                "is_summary": False,
                                            })
                                else:
                                    result = await tool.execute(**tool_args)
                            except Exception as e:
                                logger.exception(f"工具执行失败 {tool_name}: {e}")
                                result = f"工具执行失败: {str(e)}"

                        result_truncated = result[:3000] + ("..." if len(result) > 3000 else "")

                        yield {
                            "type": "tool_result",
                            "data": {
                                "id": tc.id,
                                "name": tool_name,
                                "result": result_truncated,
                            },
                        }

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": result_truncated,
                        })

                    continue

                # 模型不再调工具，给最终答案
                if collected_sources:
                    yield {"type": "sources", "data": collected_sources}

                # ⭐ 修复复读：如果这轮 LLM 已经给了 content，直接流式输出它本身
                # 而不是重发整个 messages（那会导致复读问题）
                if msg.content and msg.content.strip():
                    # 直接把已生成的 content 按块吐出（模拟流式）
                    async for chunk in self._emit_text(msg.content):
                        yield {"type": "delta", "data": chunk}
                else:
                    # content 为空，追加一个干净的总结指令再请求一次
                    messages.append({"role": "user", "content": FINAL_ANSWER_INSTRUCTION})
                    async for chunk in self._stream_clean_answer(messages):
                        yield {"type": "delta", "data": chunk}

                yield {"type": "done"}
                return

            except Exception as e:
                logger.exception(f"Agent 循环出错: {e}")
                yield {"type": "error", "data": str(e)}
                return

        # 达到最大轮次还没结束：用现有 messages 强制总结一次
        messages.append({"role": "user", "content": FINAL_ANSWER_INSTRUCTION})
        if collected_sources:
            yield {"type": "sources", "data": collected_sources}
        async for chunk in self._stream_clean_answer(messages):
            yield {"type": "delta", "data": chunk}
        yield {"type": "done"}

    async def _emit_text(self, text: str) -> AsyncGenerator[str, None]:
        """把已有文本按小块吐出，模拟流式（避免复读问题，直接用现成 content）"""
        # 按句子切，体验更自然
        chunk_size = 8
        for i in range(0, len(text), chunk_size):
            yield text[i:i + chunk_size]

    async def _stream_clean_answer(self, messages) -> AsyncGenerator[str, None]:
        """流式生成最终答案（不带 tools，纯文本）"""
        try:
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.3,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            yield f"\n[生成出错: {e}]"


_agent: Optional[AgentEngine] = None


def get_agent() -> AgentEngine:
    global _agent
    if _agent is None:
        _agent = AgentEngine()
    return _agent
