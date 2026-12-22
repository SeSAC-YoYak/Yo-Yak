# 적재 데이터 공통 설정
# API 키는 .env에서만 읽고 로그에서는 가림

import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
MAPPING_DIR = ROOT_DIR / "data" / "mapping" / "tables"

load_dotenv(ROOT_DIR / ".env")

SERVICE_KEY = os.environ.get("DATA_GO_KR_SERVICE_KEY", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://yoyak:yoyak@localhost:5432/yoyak")

NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "yoyak-local")


def mask_secret(text: str) -> str:
    """URL·오류 메시지에 섞인 서비스키를 가린다."""
    text = re.sub(r"(serviceKey=)[^&\s]+", r"\1***", text)
    return text.replace(SERVICE_KEY, "***") if SERVICE_KEY else text