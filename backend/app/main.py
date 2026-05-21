"""FastAPI 应用入口 v5：PaperMind"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api import documents, chat, sessions, eval as eval_api
from app.services.vector_store import get_vector_store
from app.services.llm import get_llm
from app.models.chat import get_engine

# 强制导入 eval 模型，让 SQLModel 建表
from app.models import eval as eval_models  # noqa

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting PaperMind...")
    logger.info(f"LLM provider: {settings.LLM_PROVIDER}")

    get_engine()
    logger.info("Database initialized")

    get_vector_store()
    get_llm()
    logger.info("All services initialized")
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="PaperMind",
    description="AI-powered academic paper assistant with evaluation",
    version="5.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router, prefix=settings.API_PREFIX)
app.include_router(chat.router, prefix=settings.API_PREFIX)
app.include_router(sessions.router, prefix=settings.API_PREFIX)
app.include_router(eval_api.router, prefix=settings.API_PREFIX)


@app.get("/")
async def root():
    return {"app": "PaperMind", "version": "5.0.0", "docs": "/docs"}


@app.get("/health")
async def health():
    return {"status": "ok"}
