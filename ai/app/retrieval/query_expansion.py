"""키워드 검색용 검색어 확장: 문서에 없는 말로 물어도 찾게 단어를 덧붙인다.

- 제품명 → 성분명: '타이레놀 부작용' → '아세트아미노펜' 추가 (문서는 대부분 성분명으로 적혀 있다)
- 일상어 → 효능 용어: '머리가 아파' → '두통', '편두통' 추가 (data/mapping/tables/symptom_efficacy.csv)

덧붙인 단어는 원래 검색어와 함께 tokenizer.KoreanTokenizer.tokenize_query로 나눈다.
"""
import csv
import re
from collections.abc import Iterable
from pathlib import Path

# 브랜드 사전 원본: 제품명과 그 성분명
BRAND_SQL = """
SELECT d.item_name, i.ingredient_name
FROM drug d JOIN drug_ingredient i USING (item_seq)
ORDER BY d.item_name, i.mtral_code
"""

# 제품명 끝의 제형. 긴 것부터 떼어 낸다 (예: '연질캡슐'을 '캡슐'보다 먼저)
DOSAGE_FORMS = sorted(
    {
        "정", "장용정", "서방정", "츄어블정", "필름코팅정", "발포정", "구강붕해정", "트로키",
        "캡슐", "연질캡슐", "경질캡슐", "시럽", "건조시럽", "액", "현탁액", "내복액", "점안액", "점비액",
        "산", "과립", "세립", "환", "엑스", "엑스과립", "엑스세립", "겔", "크림", "연고", "로션",
        "스프레이", "첩부제", "패취", "카타플라스마", "좌제", "외용액", "경구용겔", "네일라카", "점안겔",
    },
    key=len,
    reverse=True,
)
BRACKETS = re.compile(r"\([^()]*\)")
FIRST_DIGIT = re.compile(r"\d")
MIN_BRAND_LEN = 2
# 성분이 이보다 많은 브랜드(종합감기약·종합비타민 등)는 덧붙이지 않는다: 단어가 너무 많아져 검색이 흐려진다
MAX_BRAND_INGREDIENTS = 3


def extract_brand(item_name: str) -> str | None:
    """'타이레놀정500밀리그람(아세트아미노펜)' → '타이레놀'."""
    name = BRACKETS.sub("", item_name)
    digit = FIRST_DIGIT.search(name)
    if digit:
        name = name[: digit.start()]
    name = name.strip()
    stripped = True
    while stripped:
        stripped = False
        for form in DOSAGE_FORMS:
            if name.endswith(form) and len(name) - len(form) >= MIN_BRAND_LEN:
                name = name[: -len(form)]
                stripped = True
                break
    return name if len(name) >= MIN_BRAND_LEN and re.fullmatch(r"[가-힣A-Za-z]+", name) else None


def build_brand_map(rows: Iterable[tuple[str, str]]) -> dict[str, tuple[str, ...]]:
    """(제품명, 성분명) 행 → 브랜드 → 성분명. 같은 브랜드의 제품끼리 성분을 합친다."""
    brands: dict[str, dict[str, None]] = {}
    for item_name, ingredient in rows:
        brand = extract_brand(item_name)
        words = ingredient.split()
        if brand and words:
            # '아세트아미노펜 과립'처럼 원료 형태가 붙은 이름은 성분명(첫 낱말)만 쓴다
            brands.setdefault(brand, {})[words[0]] = None
    return {
        brand: tuple(ingredients)
        for brand, ingredients in brands.items()
        if len(ingredients) <= MAX_BRAND_INGREDIENTS and brand not in ingredients
    }


def load_symptom_map(path: Path) -> dict[str, tuple[str, ...]]:
    """symptom_efficacy.csv → 일상어 표현 → 효능 용어."""
    symptom_map: dict[str, tuple[str, ...]] = {}
    with path.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            keywords = tuple(k for k in row["efficacy_keywords"].split("|") if k)
            for expression in row["user_expressions"].split("|"):
                if expression:
                    symptom_map[expression] = keywords
    return symptom_map


class QueryExpander:
    def __init__(self, brand_map: dict[str, tuple[str, ...]], symptom_map: dict[str, tuple[str, ...]]) -> None:
        self._brand_map = brand_map
        self._symptom_map = symptom_map

    def expand(self, query: str) -> list[str]:
        """덧붙일 단어만 돌려준다 (원래 검색어는 빼고, 중복 없이)."""
        added: dict[str, None] = {}
        for word in query.split():
            brand = self._longest_brand_prefix(word)
            if brand:
                added.update(dict.fromkeys(self._brand_map[brand]))
        for expression, keywords in self._symptom_map.items():
            if expression in query:
                added.update(dict.fromkeys(keywords))
        return [term for term in added if term not in query]

    def _longest_brand_prefix(self, word: str) -> str | None:
        """'타이레놀이랑' → '타이레놀'. 띄어쓴 낱말의 앞부분만 본다 (낱말 중간에 우연히 든 브랜드는 무시)."""
        for end in range(len(word), MIN_BRAND_LEN - 1, -1):
            if word[:end] in self._brand_map:
                return word[:end]
        return None
