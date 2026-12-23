"""全局配置：从 .env 读取，带默认值。"""
from pathlib import Path
from pydantic import field_validator, model_validator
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
    llm_model: str = "Qwen2.5-7B-Instruct"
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
    similarity_threshold: float = 0.5

    # Rerank
    rerank_enabled: bool = True
    rerank_model: str = "BAAI/bge-reranker-v2-m3"

    # Admin：管理接口令牌，留空表示本地开发环境不启用鉴权
    admin_token: str = ""

    # Vector Store
    chroma_persist_dir: str = str(BASE_DIR / "data" / "storage" / "vectorstore")
    collection_name: str = "ideology_policy"

    # Knowledge
    knowledge_dir: str = str(BASE_DIR / "data" / "knowledge")

    # Server
    server_host: str = "0.0.0.0"
    server_port: int = 8000

    @field_validator("chroma_persist_dir", "knowledge_dir", mode="before")
    @classmethod
    def _force_absolute_path(cls, v: str) -> str:
        """强制转为 BASE_DIR 下的绝对路径，抵御 .env 里写相对路径的坑。"""
        p = Path(v)
        if not p.is_absolute():
            parts = [part for part in p.parts if part not in (".", "")]
            return str(BASE_DIR.joinpath(*parts))
        return str(p)

    @model_validator(mode="after")
    def _fallback_embedding_key(self):
        """EMBEDDING_API_KEY 缺省时回退到 LLM_API_KEY（硅基流动一个 Key 通吃）。

        避免 Render Blueprint 部署时漏填 embedding key 导致重建索引失败。
        """
        if not self.embedding_api_key.strip():
            self.embedding_api_key = self.llm_api_key
        return self


settings = Settings()
