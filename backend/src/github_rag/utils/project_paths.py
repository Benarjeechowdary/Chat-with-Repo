from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[4]
BACKEND_DIR = PROJECT_ROOT / "backend"
CONFIG_ENV_PATH = BACKEND_DIR / "config.env"
DATA_DIR = PROJECT_ROOT / "data"
REPOSITORIES_DIR = DATA_DIR / "repositories"
CHUNKS_PATH = PROJECT_ROOT / "chunks.pkl"
CHROMA_DB_PATH = PROJECT_ROOT / "chroma_db"
