"""应用配置 v2：支持更多 LLM provider"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    APP_NAME: str = "PaperMind"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    # LLM 配置
    LLM_PROVIDER: str = "openai"

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Anthropic
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-5"

    # DeepSeek
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    # ⭐ 阿里云 DashScope（OpenAI 兼容模式）
    ALIYUN_API_KEY: str = ""
    ALIYUN_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    ALIYUN_MODEL: str = "qwen-plus"

    # ⭐ Moonshot
    MOONSHOT_API_KEY: str = ""
    MOONSHOT_BASE_URL: str = "https://api.moonshot.cn/v1"
    MOONSHOT_MODEL: str = "moonshot-v1-8k"

    # Embedding 配置
    EMBEDDING_MODEL: str = "BAAI/bge-base-zh-v1.5"
    EMBEDDING_DEVICE: str = "cpu"

    # 向量数据库
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    COLLECTION_NAME: str = "documents"

    # 检索参数
    CHUNK_SIZE: int = 800
    CHUNK_OVERLAP: int = 100
    TOP_K_VECTOR: int = 10
    TOP_K_FINAL: int = 5

    # 文件存储
    UPLOAD_DIR: str = "./data/uploads"
    MAX_FILE_SIZE_MB: int = 50

    # 跨域
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    class Config:
        env_file = ".env"
        case_sensitive = True
        # 允许 .env 里有不在此处定义的字段（避免新加变量时旧 .env 报错）
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
