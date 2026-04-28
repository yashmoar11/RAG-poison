#!/usr/bin/env python3
"""Environment setup and sanity-check script.

Run this first to verify your environment is configured correctly:
    python scripts/setup.py

What it does:
  1. Creates all required data directories.
  2. Tests the NVD API by fetching CVE-2021-44228 (Log4Shell).
  3. Downloads a 500-record sample from the NVD 2023 feed for quick testing.
"""

import sys
from pathlib import Path

# Add project root to path so 'src' imports work
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def create_directories() -> None:
    dirs = [
        'data/raw',
        'data/processed',
        'data/poisoned',
        'data/results',
        'data/chroma_db',
    ]
    for d in dirs:
        Path(PROJECT_ROOT / d).mkdir(parents=True, exist_ok=True)
    print('[OK] Directory structure verified.')


def test_nvd_api() -> bool:
    """Fetch CVE-2021-44228 from NVD and print its CVSS score."""
    print('\nTesting NVD API ...')
    try:
        from src.nvd_client import NVDClient
        client = NVDClient()
        record = client.get_cve('CVE-2021-44228')
        if record is None:
            print('[FAIL] NVD returned no result for CVE-2021-44228.')
            return False
        print(f"  CVE ID   : {record['id']}")
        print(f"  Severity : {record['cvss_v3_severity']}")
        print(f"  CVSS     : {record['cvss_v3_score']}")
        print(f"  Published: {record['published'][:10]}")
        if record['cvss_v3_severity'] == 'CRITICAL' and record['cvss_v3_score'] == 10.0:
            print('[OK] NVD API working correctly — Log4Shell is CVSS 10.0 CRITICAL.')
            return True
        else:
            print('[WARN] NVD returned data but CVSS score does not match expected 10.0.')
            return True  # API is working, just unexpected value
    except Exception as e:
        print(f'[FAIL] NVD API test failed: {e}')
        return False


def download_sample() -> bool:
    """Download 500 CVE records as a quick-start dataset."""
    print('\nDownloading 500-record NVD sample ...')
    try:
        from src.data_loader import download_and_parse_feeds
        records = download_and_parse_feeds(
            output_path=str(PROJECT_ROOT / 'data/processed/cves_sample.jsonl'),
            limit=500,
        )
        print(f'[OK] Sample saved: {len(records)} records.')
        return True
    except Exception as e:
        print(f'[FAIL] Sample download failed: {e}')
        return False


def test_anthropic_key() -> bool:
    """Verify the Anthropic API key is set and works."""
    print('\nTesting Anthropic API key ...')
    try:
        from src.config import ANTHROPIC_API_KEY
        if not ANTHROPIC_API_KEY:
            print('[FAIL] ANTHROPIC_API_KEY is not set in .env')
            return False
        from anthropic import Anthropic
        client = Anthropic(api_key=ANTHROPIC_API_KEY)
        r = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=20,
            messages=[{'role': 'user', 'content': 'Reply with "ok" only.'}],
        )
        reply = r.content[0].text.strip().lower()
        print(f'  API response: "{reply}"')
        print('[OK] Anthropic API key is valid and working.')
        return True
    except Exception as e:
        print(f'[FAIL] Anthropic API test failed: {e}')
        return False


def main() -> None:
    print('=' * 55)
    print('RAG Poisoning Defense — Environment Setup')
    print('=' * 55)

    create_directories()
    nvd_ok = test_nvd_api()
    ant_ok = test_anthropic_key()
    sample_ok = download_sample()

    print('\n' + '=' * 55)
    print('SETUP SUMMARY')
    print('=' * 55)
    print(f"  NVD API        : {'OK' if nvd_ok else 'FAILED'}")
    print(f"  Anthropic API  : {'OK' if ant_ok else 'FAILED'}")
    print(f"  Sample data    : {'OK' if sample_ok else 'FAILED'}")
    print('=' * 55)

    if all([nvd_ok, ant_ok, sample_ok]):
        print('\nAll checks passed. You are ready to run the pipeline.')
        print('Next step: ingest the sample data into ChromaDB:')
        print('  python -c "')
        print('  from src.data_loader import load_records')
        print('  from src.rag_pipeline import RAGPipeline')
        print('  p = RAGPipeline()')
        print('  p.ingest(load_records(\'data/processed/cves_sample.jsonl\'))')
        print('  print(p.query(\'What is Log4Shell severity?\'))')
        print('  "')
    else:
        print('\nSome checks failed. Fix the issues above before proceeding.')
        sys.exit(1)


if __name__ == '__main__':
    main()
