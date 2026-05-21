"""评测数据模型

数据库表：
- EvalDataset：测试集（每个 dataset 多个 sample）
- EvalSample：单个测试样本（问题 + 期望答案 + 期望命中的文档/chunk）
- EvalRun：一次评测运行（用某个 dataset + 某个配置）
- EvalResult：单个样本的评测结果（属于某个 run）
"""
from datetime import datetime
from typing import Optional, List
import json

from sqlmodel import SQLModel, Field
from sqlalchemy import Column, Text


class EvalDataset(SQLModel, table=True):
    __tablename__ = "eval_datasets"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)


class EvalSample(SQLModel, table=True):
    __tablename__ = "eval_samples"

    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="eval_datasets.id", index=True)
    question: str = Field(sa_column=Column(Text))
    # 期望答案（用于 LLM-as-Judge）
    expected_answer: str = Field(sa_column=Column(Text))
    # 期望命中的关键词（出现这些词说明答案大致对）
    expected_keywords_json: str = Field(default="[]", sa_column=Column(Text))
    # 限定在哪些文档（doc_id 列表）
    doc_ids_json: str = Field(default="[]", sa_column=Column(Text))
    created_at: datetime = Field(default_factory=datetime.now)

    @property
    def expected_keywords(self) -> List[str]:
        try:
            return json.loads(self.expected_keywords_json)
        except Exception:
            return []

    @expected_keywords.setter
    def expected_keywords(self, v: List[str]):
        self.expected_keywords_json = json.dumps(v or [], ensure_ascii=False)

    @property
    def doc_ids(self) -> List[str]:
        try:
            return json.loads(self.doc_ids_json)
        except Exception:
            return []

    @doc_ids.setter
    def doc_ids(self, v: List[str]):
        self.doc_ids_json = json.dumps(v or [])


class EvalRun(SQLModel, table=True):
    __tablename__ = "eval_runs"

    id: Optional[int] = Field(default=None, primary_key=True)
    dataset_id: int = Field(foreign_key="eval_datasets.id", index=True)
    config_name: str  # baseline / hybrid / multi_query / agentic
    status: str = Field(default="running")  # running / done / failed
    error: Optional[str] = Field(default=None, sa_column=Column(Text))

    # 汇总指标
    total_samples: int = 0
    completed_samples: int = 0
    keyword_hit_rate: float = 0.0  # 关键词命中率（粗指标，快速看效果）
    faithfulness_avg: float = 0.0
    relevance_avg: float = 0.0
    latency_avg_ms: float = 0.0

    started_at: datetime = Field(default_factory=datetime.now)
    finished_at: Optional[datetime] = None


class EvalResult(SQLModel, table=True):
    __tablename__ = "eval_results"

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="eval_runs.id", index=True)
    sample_id: int = Field(foreign_key="eval_samples.id", index=True)

    actual_answer: str = Field(sa_column=Column(Text))
    keyword_hits: int = 0  # 命中多少个期望关键词
    keyword_total: int = 0
    faithfulness: float = 0.0  # 0-1
    relevance: float = 0.0  # 0-1
    latency_ms: int = 0
    judge_reason: Optional[str] = Field(default=None, sa_column=Column(Text))

    created_at: datetime = Field(default_factory=datetime.now)
