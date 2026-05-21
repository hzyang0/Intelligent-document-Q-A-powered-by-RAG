"""评测管理 API

接口：
- POST   /datasets               创建测试集
- GET    /datasets               列出测试集
- GET    /datasets/{id}          测试集详情（含样本）
- POST   /datasets/{id}/samples  添加样本
- DELETE /datasets/{id}/samples/{sid}  删除样本
- POST   /runs                   触发一次评测（异步）
- GET    /runs                   列出所有 run
- GET    /runs/{id}              run 详情（含结果）
- GET    /compare                对比多个 run（用于配置对比）
"""
import logging
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlmodel import Session as DBSession, select
from pydantic import BaseModel

from app.models.chat import get_db_session
from app.models.eval import EvalDataset, EvalSample, EvalRun, EvalResult
from app.services.eval_engine import get_eval_engine, CONFIGS

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/eval", tags=["eval"])


# ============== 请求/响应模型 ==============

class DatasetCreate(BaseModel):
    name: str
    description: Optional[str] = None


class DatasetOut(BaseModel):
    id: int
    name: str
    description: Optional[str]
    sample_count: int
    created_at: datetime


class SampleCreate(BaseModel):
    question: str
    expected_answer: str
    expected_keywords: List[str] = []
    doc_ids: List[str] = []


class SampleOut(BaseModel):
    id: int
    question: str
    expected_answer: str
    expected_keywords: List[str]
    doc_ids: List[str]


class DatasetDetail(BaseModel):
    id: int
    name: str
    description: Optional[str]
    samples: List[SampleOut]
    created_at: datetime


class RunCreate(BaseModel):
    dataset_id: int
    config_name: str  # baseline / hybrid / multi_query / agentic


class RunBrief(BaseModel):
    id: int
    dataset_id: int
    config_name: str
    config_label: str
    status: str
    total_samples: int
    completed_samples: int
    keyword_hit_rate: float
    faithfulness_avg: float
    relevance_avg: float
    latency_avg_ms: float
    started_at: datetime
    finished_at: Optional[datetime]


class ResultOut(BaseModel):
    id: int
    question: str
    expected_answer: str
    actual_answer: str
    keyword_hits: int
    keyword_total: int
    faithfulness: float
    relevance: float
    latency_ms: int
    judge_reason: Optional[str]


class RunDetail(BaseModel):
    run: RunBrief
    results: List[ResultOut]


# ============== 数据集 ==============

@router.get("/datasets", response_model=List[DatasetOut])
async def list_datasets(db: DBSession = Depends(get_db_session)):
    datasets = db.exec(select(EvalDataset).order_by(EvalDataset.created_at.desc())).all()
    out = []
    for d in datasets:
        count = len(db.exec(select(EvalSample).where(EvalSample.dataset_id == d.id)).all())
        out.append(DatasetOut(
            id=d.id, name=d.name, description=d.description,
            sample_count=count, created_at=d.created_at,
        ))
    return out


@router.post("/datasets", response_model=DatasetOut)
async def create_dataset(req: DatasetCreate, db: DBSession = Depends(get_db_session)):
    ds = EvalDataset(name=req.name, description=req.description)
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return DatasetOut(
        id=ds.id, name=ds.name, description=ds.description,
        sample_count=0, created_at=ds.created_at,
    )


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail)
async def get_dataset(dataset_id: int, db: DBSession = Depends(get_db_session)):
    ds = db.get(EvalDataset, dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    samples = db.exec(select(EvalSample).where(EvalSample.dataset_id == dataset_id)).all()
    return DatasetDetail(
        id=ds.id,
        name=ds.name,
        description=ds.description,
        samples=[
            SampleOut(
                id=s.id, question=s.question, expected_answer=s.expected_answer,
                expected_keywords=s.expected_keywords, doc_ids=s.doc_ids,
            )
            for s in samples
        ],
        created_at=ds.created_at,
    )


@router.post("/datasets/{dataset_id}/samples", response_model=SampleOut)
async def add_sample(
    dataset_id: int,
    req: SampleCreate,
    db: DBSession = Depends(get_db_session),
):
    ds = db.get(EvalDataset, dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    sample = EvalSample(
        dataset_id=dataset_id,
        question=req.question,
        expected_answer=req.expected_answer,
    )
    sample.expected_keywords = req.expected_keywords
    sample.doc_ids = req.doc_ids
    db.add(sample)
    db.commit()
    db.refresh(sample)
    return SampleOut(
        id=sample.id, question=sample.question,
        expected_answer=sample.expected_answer,
        expected_keywords=sample.expected_keywords, doc_ids=sample.doc_ids,
    )


@router.delete("/datasets/{dataset_id}/samples/{sample_id}")
async def delete_sample(
    dataset_id: int, sample_id: int,
    db: DBSession = Depends(get_db_session),
):
    sample = db.get(EvalSample, sample_id)
    if not sample or sample.dataset_id != dataset_id:
        raise HTTPException(404, "Sample not found")
    db.delete(sample)
    db.commit()
    return {"message": "Deleted"}


@router.delete("/datasets/{dataset_id}")
async def delete_dataset(dataset_id: int, db: DBSession = Depends(get_db_session)):
    ds = db.get(EvalDataset, dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    # 删 samples
    samples = db.exec(select(EvalSample).where(EvalSample.dataset_id == dataset_id)).all()
    for s in samples:
        db.delete(s)
    db.delete(ds)
    db.commit()
    return {"message": "Deleted"}


# ============== 评测运行 ==============

@router.post("/runs", response_model=RunBrief)
async def create_run(
    req: RunCreate,
    background_tasks: BackgroundTasks,
    db: DBSession = Depends(get_db_session),
):
    """触发一次评测，后台异步执行"""
    if req.config_name not in CONFIGS:
        raise HTTPException(400, f"Unknown config: {req.config_name}")

    ds = db.get(EvalDataset, req.dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")

    samples = db.exec(select(EvalSample).where(EvalSample.dataset_id == req.dataset_id)).all()
    if not samples:
        raise HTTPException(400, "Dataset has no samples")

    run = EvalRun(
        dataset_id=req.dataset_id,
        config_name=req.config_name,
        status="pending",
        total_samples=len(samples),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    engine = get_eval_engine()
    background_tasks.add_task(engine.run_eval, run.id)

    return _run_to_brief(run)


@router.get("/runs", response_model=List[RunBrief])
async def list_runs(
    dataset_id: Optional[int] = None,
    db: DBSession = Depends(get_db_session),
):
    stmt = select(EvalRun).order_by(EvalRun.started_at.desc())
    if dataset_id is not None:
        stmt = stmt.where(EvalRun.dataset_id == dataset_id)
    runs = db.exec(stmt).all()
    return [_run_to_brief(r) for r in runs]


@router.get("/runs/{run_id}", response_model=RunDetail)
async def get_run(run_id: int, db: DBSession = Depends(get_db_session)):
    run = db.get(EvalRun, run_id)
    if not run:
        raise HTTPException(404, "Run not found")

    results = db.exec(
        select(EvalResult).where(EvalResult.run_id == run_id)
    ).all()

    # 关联 sample 信息
    sample_ids = [r.sample_id for r in results]
    samples = {
        s.id: s
        for s in db.exec(select(EvalSample).where(EvalSample.id.in_(sample_ids))).all()
    }

    return RunDetail(
        run=_run_to_brief(run),
        results=[
            ResultOut(
                id=r.id,
                question=samples.get(r.sample_id).question if r.sample_id in samples else "",
                expected_answer=samples.get(r.sample_id).expected_answer if r.sample_id in samples else "",
                actual_answer=r.actual_answer,
                keyword_hits=r.keyword_hits,
                keyword_total=r.keyword_total,
                faithfulness=r.faithfulness,
                relevance=r.relevance,
                latency_ms=r.latency_ms,
                judge_reason=r.judge_reason,
            )
            for r in results
        ],
    )


@router.get("/configs")
async def list_configs():
    """前端获取可用配置列表"""
    return [
        {"key": k, "name": v["name"], "description": v["description"]}
        for k, v in CONFIGS.items()
    ]


def _run_to_brief(run: EvalRun) -> RunBrief:
    return RunBrief(
        id=run.id,
        dataset_id=run.dataset_id,
        config_name=run.config_name,
        config_label=CONFIGS.get(run.config_name, {}).get("name", run.config_name),
        status=run.status,
        total_samples=run.total_samples,
        completed_samples=run.completed_samples,
        keyword_hit_rate=run.keyword_hit_rate,
        faithfulness_avg=run.faithfulness_avg,
        relevance_avg=run.relevance_avg,
        latency_avg_ms=run.latency_avg_ms,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )
