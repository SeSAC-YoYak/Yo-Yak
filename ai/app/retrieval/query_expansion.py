"""키워드 검색용 검색어 확장: 문서에 없는 말로 물어도 찾게 단어를 덧붙인다.

- 제품명 → 성분명: '타이레놀 부작용' → '아세트아미노펜' 추가 (문서는 대부분 성분명으로 적혀 있다)
- 일상어 → 효능 용어: '머리가 아파' → '두통', '편두통' 추가 (data/mapping/tables/symptom_efficacy.csv)

덧붙인 단어는 원래 검색어와 함께 tokenizer.KoreanTokenizer.tokenize_query로 나눈다.
"""

import csv
import re
from collections.abc import Iterable
from pathlib import Path

# 브랜드 사전 원본: 제품명과 그 성분명, 정렬용 원료 코드.
# DB에서 정렬하면 한글 이름 비교(en_US 정렬 규칙) 때문에 20초쯤 걸려 파이썬에서 정렬한다 (sort_brand_rows, 12/18)
BRAND_SQL = """
SELECT d.item_name, i.ingredient_name, i.mtral_code
FROM drug d JOIN drug_ingredient i USING (item_seq)
"""

# 제품명 끝의 제형. 긴 것부터 떼어 낸다 (예: '연질캡슐'을 '캡슐'보다 먼저)
DOSAGE_FORMS = sorted(
    {
        "정",
        "장용정",
        "서방정",
        "츄어블정",
        "필름코팅정",
        "발포정",
        "구강붕해정",
        "트로키",
        "캡슐",
        "연질캡슐",
        "경질캡슐",
        "시럽",
        "건조시럽",
        "액",
        "현탁액",
        "내복액",
        "점안액",
        "점비액",
        "산",
        "과립",
        "세립",
        "환",
        "엑스",
        "엑스과립",
        "엑스세립",
        "겔",
        "크림",
        "연고",
        "로션",
        "스프레이",
        "첩부제",
        "패취",
        "카타플라스마",
        "좌제",
        "외용액",
        "경구용겔",
        "네일라카",
        "점안겔",
    },
    key=len,
    reverse=True,
)
BRACKETS = re.compile(r"\([^()]*\)")
FIRST_DIGIT = re.compile(r"\d")
MIN_BRAND_LEN = 2
# 검색어에서 브랜드 뒤에 올 수 있는 말: 조사 + 제형. 이 밖이면 다른 낱말의 앞부분으로 본다
# ('아스피린'의 '아스피', '마그네슘'의 '마그네'를 브랜드로 잡지 않게)
BRAND_SUFFIXES = frozenset(
    {
        "",
        "이",
        "가",
        "을",
        "를",
        "은",
        "는",
        "과",
        "와",
        "랑",
        "이랑",
        "하고",
        "도",
        "만",
        "의",
        "에",
        "이나",
        "나",
        "이랑은",
        "하고는",
        "이에요",
        "예요",
        "인데",
        "이요",
        "요",
        "처럼",
        "까지",
        "부터",
    }
) | frozenset(DOSAGE_FORMS)
# 일반 단어와 같은 브랜드: 문서 일반명사 3,603개와 겹친 것 (12/16 확인). '진정 효과'가 제품 질문이 되지 않게 뺀다
COMMON_WORD_BRANDS = frozenset(
    {
        "무통",
        "베타",
        "변통",
        "사포",
        "소요",
        "안정",
        "장비",
        "진정",
        "추천",
        "프로",
        "알레르겐",
        "폴리엔",
        "레이온",
        "스테리",
    }
)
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
    return (
        name
        if len(name) >= MIN_BRAND_LEN and re.fullmatch(r"[가-힣A-Za-z]+", name)
        else None
    )


def brand_token(item_name: str) -> str | None:
    """문서 조각에 붙일 브랜드 토큰. 검색어 쪽 find_brands와 같은 규칙으로 고른다."""
    brand = extract_brand(item_name)
    return brand if brand and brand not in COMMON_WORD_BRANDS else None


def sort_brand_rows(rows: Iterable[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """BRAND_SQL 행을 제품명·원료 코드 순으로 정렬해 (제품명, 성분명)만 남긴다. 실행마다 같은 사전이 나오게 한다."""
    return [
        (name, ingredient)
        for name, ingredient, _ in sorted(rows, key=lambda row: (row[0], row[2]))
    ]


def build_brand_map(rows: Iterable[tuple[str, str]]) -> dict[str, tuple[str, ...]]:
    """(제품명, 성분명) 행 → 브랜드 → 성분명. 같은 브랜드의 제품끼리 성분을 합친다.

    성분이 많은 브랜드(베아제 등)도 남긴다: 브랜드 이름 자체는 검색어 토큰으로 쓴다 (find_brands).
    """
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
        if brand not in COMMON_WORD_BRANDS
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
    def __init__(
        self,
        brand_map: dict[str, tuple[str, ...]],
        symptom_map: dict[str, tuple[str, ...]],
    ) -> None:
        self._brand_map = brand_map
        self._symptom_map = symptom_map

    def find_brands(self, query: str) -> list[str]:
        """검색어에 든 브랜드 이름. '베아제를' → '베아제'.

        Kiwi가 모르는 제품명은 조사와 함께 한 덩어리로 남을 수 있어, 토큰화와 별도로 찾아 토큰으로 넣는다.
        적재 쪽도 조각마다 브랜드 토큰을 붙인다 (data/load/load_doc_chunk.py).
        """
        found = (self._longest_brand_prefix(word) for word in query.split())
        return list(dict.fromkeys(brand for brand in found if brand))

    def expand(self, query: str) -> list[str]:
        """덧붙일 단어만 돌려준다 (원래 검색어는 빼고, 중복 없이)."""
        added: dict[str, None] = {}
        for brand in self.find_brands(query):
            ingredients = self._brand_map[brand]
            if len(ingredients) <= MAX_BRAND_INGREDIENTS:
                added.update(dict.fromkeys(ingredients))
        for expression, keywords in self._symptom_map.items():
            if expression in query:
                added.update(dict.fromkeys(keywords))
        return [term for term in added if term not in query]

    def _longest_brand_prefix(self, word: str) -> str | None:
        """'타이레놀이랑' → '타이레놀'. 띄어쓴 낱말의 앞부분이 브랜드이고 나머지가 조사·제형일 때만."""
        for end in range(len(word), MIN_BRAND_LEN - 1, -1):
            if word[:end] in self._brand_map and word[end:] in BRAND_SUFFIXES:
                return word[:end]
        return None
