import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project root (one level up from src/)
_env_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=_env_path)

# API Keys — read from environment only, never hardcoded
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
NVD_API_KEY = os.getenv('NVD_API_KEY', '')  # Optional — raises rate limit with key

# RAG Settings
EMBEDDING_MODEL = 'all-MiniLM-L6-v2'
LLM_MODEL = 'claude-haiku-4-5-20251001'
CHROMA_PERSIST_DIR = str(Path(__file__).parent.parent / 'data' / 'chroma_db')
COLLECTION_NAME = 'nvd_cves'
TOP_K_RETRIEVAL = 5

# NVD API
NVD_BASE_URL = 'https://services.nvd.nist.gov/rest/json/cves/2.0'
NVD_CVE_URL = 'https://services.nvd.nist.gov/rest/json/cves/2.0?cveId={cve_id}'
NVD_RATE_LIMIT_DELAY = 0.6   # seconds between requests (no key: 5/30s; with key: 50/30s)
NVD_RETRY_DELAY = 30         # seconds to wait on 429 rate-limit response

# Data paths
DATA_DIR = Path(__file__).parent.parent / 'data'
PROCESSED_DIR = DATA_DIR / 'processed'
POISONED_DIR = DATA_DIR / 'poisoned'
RESULTS_DIR = DATA_DIR / 'results'
TARGET_QUERIES_FILE = str(DATA_DIR / 'target_queries.json')

# Evaluation
SEVERITY_GAP_THRESHOLD = 3.0  # Minimum CVSS gap to flag as contradiction
