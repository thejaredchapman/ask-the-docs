import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent.parent


class Config:
    # LLM
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    openai_api_key: str    = os.getenv("OPENAI_API_KEY", "")
    model: str             = os.getenv("LLM_MODEL", "claude-haiku-4-5-20251001")
    embed_model: str       = os.getenv("EMBED_MODEL", "text-embedding-3-small")

    # Retrieval
    chunk_size: int    = int(os.getenv("CHUNK_SIZE", "800"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "150"))
    top_k: int         = int(os.getenv("TOP_K", "5"))
    cache_threshold: float = float(os.getenv("CACHE_THRESHOLD", "0.95"))

    # Paths
    data_dir: Path    = BASE_DIR / os.getenv("DATA_DIR", "data")
    docs_dir: Path    = BASE_DIR / os.getenv("DOCS_DIR", "docs")
    index_path: Path  = property(lambda self: self.data_dir / "index.faiss")  # type: ignore
    meta_path: Path   = property(lambda self: self.data_dir / "metadata.json")  # type: ignore

    # Features
    agent_enabled: bool = os.getenv("AGENT_ENABLED", "true").lower() == "true"

    # Discourse (optional)
    discourse_url: str      = os.getenv("DISCOURSE_URL", "")
    discourse_api_key: str  = os.getenv("DISCOURSE_API_KEY", "")
    discourse_api_user: str = os.getenv("DISCOURSE_API_USER", "system")
    discourse_category: str = os.getenv("DISCOURSE_CATEGORY", "")

    # Compliance
    policies_file: Path = BASE_DIR / os.getenv("POLICIES_FILE", "policies/default.yaml")

    # Flask
    flask_secret: str = os.getenv("FLASK_SECRET", "dev-secret-change-me")
    port: int         = int(os.getenv("PORT", "5000"))
    debug: bool       = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    @property
    def index_path(self) -> Path:  # type: ignore[override]
        return self.data_dir / "index.faiss"

    @property
    def meta_path(self) -> Path:  # type: ignore[override]
        return self.data_dir / "metadata.json"
