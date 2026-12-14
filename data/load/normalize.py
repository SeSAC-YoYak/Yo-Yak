"""약 이름 정규화: mapping/tables/drug_name_normalization.yaml 규칙을 순서대로 적용."""
import re
import unicodedata
from functools import lru_cache

import yaml

from config import MAPPING_DIR


@lru_cache
def _load_rules() -> list[dict]:
    path = MAPPING_DIR / "drug_name_normalization.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))["rules"]
    # 정규식은 처음 한 번만 컴파일해 둔다 (품목 4만 건에 반복 적용)
    for rule in rules:
        if rule["type"] == "regex":
            rule["compiled"] = re.compile(rule["pattern"], re.IGNORECASE)
    return rules


def normalize_drug_name(name: str) -> str:
    for rule in _load_rules():
        kind = rule["type"]
        if kind == "nfkc":
            name = unicodedata.normalize("NFKC", name)
        elif kind == "lower":
            name = name.lower()
        elif kind == "regex":
            name = rule["compiled"].sub(rule.get("replace", ""), name)
    return name