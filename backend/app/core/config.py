"""应用配置：从环境变量加载所有可配置项"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # 应用基础
    APP_NAME: str = "DocuChat"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    # LLM 配置（支持多家切换）
    LLM_PROVIDER: str = "openai"  # openai | anthropic | deepseek | aliyun
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"

    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-5"

    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    # ====================== 新增 阿里云百炼 配置 ======================
    ALIYUN_API_KEY: str = ""
    ALIYUN_MODEL: str = "qwen-turbo"  # qwen-turbo / qwen-plus / qwen-max
    # =================================================================

    # Embedding 配置
    # EMBEDDING_MODEL: str = "BAAI/bge-m3"  # 本地模型，免 API
    EMBEDDING_MODEL: str = "BAAI/bge-base-zh-v1.5"
    EMBEDDING_DEVICE: str = "cpu"  # cpu | cuda

    # 向量数据库
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    COLLECTION_NAME: str = "documents"

    # 检索参数
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50
    TOP_K_VECTOR: int = 10  # 向量检索召回
    TOP_K_FINAL: int = 5    # Rerank 后保留

    # 文件存储
    UPLOAD_DIR: str = "./data/uploads"
    MAX_FILE_SIZE_MB: int = 50

    # 跨域
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"  # 关键：解决 Extra inputs 报错！


@lru_cache
def get_settings() -> Settings:
    """单例模式，避免重复加载"""
    return Settings()


settings = get_settings()