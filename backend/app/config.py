"""全局配置：从 .env 读取，带默认值。"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    llm_provider: str = "siliconflow"
    llm_api_key: str = ""
    llm_model: str = "Qwen/Qwen2.5-7B-Instruct"
    llm_base_url: str = "https://api.siliconflow.cn/v1"

    # Embedding
    embedding_provider: str = "siliconflow"
    embedding_api_key: str = ""
    embedding_model: str = "BAAI/bge-m3"
    embedding_base_url: str = "https://api.siliconflow.cn/v1"
    embedding_dim: int = 1024

    # RAG
    vector_top_k: int = 6
    keyword_top_k: int = 3
    rerank_top_n: int = 4
    similarity_threshold: float = 0.35

    # Rerank
    rerank_enabled: bool = False
    rerank_model: str = "BAAI/bge-reranker-v2-m3"

    # Vector Store
    chroma_persist_dir: str = str(BASE_DIR / "data" / "storage" / "vectorstore")
    collection_name: str = "ideology_policy"

    # Knowledge
    knowledge_dir: str = str(BASE_DIR / "data" / "knowledge")

    # Server
    server_host: str = "0.0.0.0"
    server_port: int = 8000


settings = Settings()
