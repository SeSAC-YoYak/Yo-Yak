"""약 이름이 아닌 일반 낱말인지 본다. 약 이름 오타 보정에서 '두통' → '무통환' 같은 잘못된 보정을 막는다.

- 증상·효능 표현: data/mapping/tables/symptom_efficacy.csv (문서 검색의 검색어 확장과 같은 표)
- 일반 명사: app/resources/common_nouns.txt (Kiwi 기본 사전에서 뽑은 목록)

형태소 분석기(Kiwi)를 띄우지 않는다. 하나에 메모리 260MB를 더 쓰고 (12/21 측정), 하이브리드 검색기의
것을 빌리면 검색기가 준비될 때까지 약 이름 검색이 기다려야 한다.
"""

import re
from functools import lru_cache
from pathlib import Path

from app.retrieval.query_expansion import load_symptom_map
from app.services.drug_name_normalizer import MAPPING_DIR

COMMON_NOUNS_FILE = (
    Path(__file__).resolve().parents[1] / "resources" / "common_nouns.txt"
)
SPACES = re.compile(r"\s+")


@lru_cache
def _common_words() -> frozenset[str]:
    lines = COMMON_NOUNS_FILE.read_text(encoding="utf-8").splitlines()
    words = {w for line in lines if not line.startswith("#") for w in line.split()}
    symptoms = load_symptom_map(MAPPING_DIR / "symptom_efficacy.csv")
    for expression, efficacy_terms in symptoms.items():
        words.update(SPACES.sub("", w) for w in (expression, *efficacy_terms))
    return frozenset(words)


def is_common_word(text: str) -> bool:
    """검색어 전체가 일반 낱말이나 증상 표현 하나인가. 실제 약 이름과 같은 낱말('안정')도 True다."""
    return SPACES.sub("", text) in _common_words()
