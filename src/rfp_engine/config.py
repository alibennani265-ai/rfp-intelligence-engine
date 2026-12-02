"""Configuration lue dans l'environnement ou un fichier `.env` (voir `.env.example`)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    data_dir: Path = Path("data")
    qdrant_path: str = "data/qdrant_db"
    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    use_reranker: bool = True
    llm_model: str = "ollama/llama3.1:8b"
    api_llm_model: str | None = None  # ex. mistral/mistral-large-latest (clé dans .env)
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_s: int = 180
    ocr_enabled: bool = True
    max_upload_mb: int = 200
    retrieve_k: int = 8
    override_k: int = 2  # extraits Q&R / avenants ajoutés à chaque question
    analysis_k: int = 3  # extraits par requête lors de l'analyse d'avant-vente
    log_level: str = "INFO"

    @property
    def dossiers_dir(self) -> Path:
        return self.data_dir / "dossiers"


@lru_cache
def get_settings() -> Settings:
    return Settings()
