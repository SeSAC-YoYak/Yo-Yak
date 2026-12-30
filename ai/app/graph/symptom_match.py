"""질문 속 증상 표현을 허가 효능 용어로 바꾼다 (증상 문의 Agent: 사용자 표현 → 매핑표 → 효능)

매핑표는 data/mapping/tables/symptom_efficacy.csv. '머리가 아파'를 글자 그대로만 찾으면
'머리가 좀 아픈데'를 놓쳐서, 표현마다 조사·어미·사이에 낀 말을 허용하는 정규식을 만들어 찾는다.
형태소 분석기(Kiwi)는 하나에 메모리 260MB를 더 써서(services/common_words.py) 띄우지 않는다.
"""

import re
from functools import lru_cache

from app.graph.state import Symptom
from app.retrieval.query_expansion import load_symptom_map
from app.services.drug_name_normalizer import MAPPING_DIR

# 한글 음절 = 가 + 초성 × 588 + 모음 × 28 + 받침
HANGUL_BASE = ord("가")
VOWELS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
VOWEL_STEP = 28
INITIAL_STEP = VOWEL_STEP * len(VOWELS)
# 어미로 붙는 받침: 없음, ㄴ(아픈), ㄹ(아플), ㅁ(아픔), ㅂ(가렵), ㅆ(아팠)
FINAL_B = 17
FINAL_SS = 20
ENDING_FINALS = (0, 4, 8, 16, FINAL_B, FINAL_SS)
# 매핑표에 적힌 꼴의 원래 모음: 아파 → 아프, 막혀 → 막히, 나와 → 나오
STEM_VOWELS = {"ㅏ": "ㅡ", "ㅓ": "ㅡ", "ㅕ": "ㅣ", "ㅘ": "ㅗ"}
CONJUGATED_VOWELS = "ㅏㅐㅓㅕㅘ"

PARTICLES = "이랑|한테|에서|이|가|은|는|도|을|를|에|만|랑"
PARTICLE_AT_END = re.compile(rf"(?:{PARTICLES})$")
# 부위와 서술어 사이에 낄 수 있는 말: '무릎이 [걸을 때만 좀] 아파', '허리가 [며칠째] 아파'
# 다른 말로 넘어가는 낱말은 막는다: '머리가 [가렵고 목이] 아파', '머리는 [안] 아픈데'
WORDS_BETWEEN = (
    r"(?:(?!(?:안|못)\s)[가-힣0-9]+(?<![고며서데면이가])(?<!지만)(?<!거나)\s+){0,3}?"
)
# 증상이 없다는 말: 두통은 없는데, 기침은 안 나, 아프지 않아
# '두통이 안 나아', '두통이 없어지지 않아'는 증상이 남아 있다는 말이라 빼지 않는다
NOT_NEGATED = (
    r"(?!(?:은|는|이|가|도)?\s*"
    r"(?:없(?!어지[지질])|아니|안\s*(?:하|해|나(?![아았으을은음])|났)|지도?\s*않))"
)
# '감기약 먹는 중인데'의 감기는 지금 물어본 증상이 아니다. '두통약 뭐 있어?'는 증상으로 본다
NOT_TAKING_MEDICINE = r"(?!\s*약\S*\s*(?:먹|복용|드시|드셨|드신|등록))"

# 매핑표 용어로 잘못 읽히는 말. '견관절주위염'에 쓰는 진통제를 '위염'에 쓰는 약으로 보지 않는다
NOT_EFFICACY_TERMS = frozenset({"주위염"})

# 다른 병 때문에 생긴 증상을 적은 부분. 이 안에 적힌 용어는 물어본 증상에 쓰는 약으로 보지 않는다.
# (효능 문장에서 찾을 부분, 빼는 용어). 띄어쓰기는 지우고 비교한다. '두통, 멀미에 의한 구토'의 두통처럼
# 앞이나 다음 항목에 따로 적힌 용어는 남긴다. '감기로 인한 발열'처럼 물어본 증상에 써도 되는 표현은
# 넣지 않는다 (12/29 일반의약품 효능 문장의 '에 의한·에 따른·로 인한' 표현을 모아 정함)
# 문장 끝이나 다음 번호('2.', '2)') 앞까지. '구역.구토'의 점은 나열이라 끝으로 보지 않는다
# '…어지러움, 수술후 구역·구토'처럼 다른 원인이 이어지면 거기서 끊는다
_CLAUSE = r".*?(?=다\.|수술후|(?<!\d)\d{1,2}[.)](?!\d)|$)"
OTHER_CAUSE_TERMS: tuple[tuple[re.Pattern[str], frozenset[str]], ...] = (
    # 멀미약: '멀미에 의한 어지러움·구토·두통', '멀미·메니에르증후군·방사선숙취에 의한 구역·구토'.
    # 나열된 원인은 마지막 하나만 보면 된다. '멀미, 두통, 감기로 인한 발열'은 감기가 원인이라 걸리지 않는다
    (
        re.compile(
            r"(?:멀미|미로염|메니에르증후군|방사선숙취)"
            r"(?:에의한|으?로인한|에따른|에따르는)" + _CLAUSE
        ),
        frozenset({"두통", "구역", "구토", "메스꺼"}),
    ),
    # 수술 때문에 생긴 증상: '수술후 구역·구토' (보나링에이정). 바로 이어 적힌 것만 뺀다.
    # '수술후 통증, 두통'처럼 다른 증상이 이어진 문장은 그대로 둔다
    (
        re.compile(r"수술후(?:[·ㆍ,.]?(?:구역질?|구토|오심|메스꺼움))+"),
        frozenset({"구역", "구토", "메스꺼"}),
    ),
    # 변비약: '변비에 따른 식욕부진, 복부팽만, 장내이상발효, 치질'
    (
        re.compile(rf"변비에따른{_CLAUSE}"),
        frozenset({"복부팽만", "장내이상발효", "장내 이상발효", "치질"}),
    ),
    # 콧물약: '비염 또는 부비동염에 의한 코막힘, 콧물, 인후통, 머리무거움'
    (
        re.compile(
            r"(?:비염|코염|부비동염|부비강염)(?:\([^)]*\))?(?:에의한|로인한)" + _CLAUSE
        ),
        frozenset({"머리무거움", "인후통"}),
    ),
    # 피임약: '피임, 이 약을 복용할 수 있는 여성의 중등도의 여드름 치료'. 글 전체에서 뺀다
    (re.compile("^.*피임(?!제|약).*$"), frozenset({"여드름"})),
)


def _split_syllable(char: str) -> tuple[int, int, int]:
    code = ord(char) - HANGUL_BASE
    return code // INITIAL_STEP, code % INITIAL_STEP // VOWEL_STEP, code % VOWEL_STEP


def _join_syllable(initial: int, vowel: int, final: int) -> str:
    return chr(HANGUL_BASE + initial * INITIAL_STEP + vowel * VOWEL_STEP + final)


def _ending_pattern(word: str) -> str:
    """서술어의 활용을 허용한다. '아파' → 아파·아픈·아프고·아팠어, '가려워' → 가려워·가려운·가렵다"""
    if word[-1] in "어었":
        # 부풀어 → 부풀, 있어 → 있. '데었'은 '데'만 남기면 '아픈데'와 겹친다
        return word[:-1] if len(word) > 2 or word == "있어" else f"{word[:-1]}[어었]"
    initial, vowel, final = _split_syllable(word[-1])
    if word[-1] == "워":
        # ㅂ 불규칙: 무거워 → 무거운, 무겁다
        before, before_vowel, _ = _split_syllable(word[-2])
        stem = word[:-2] + _join_syllable(before, before_vowel, FINAL_B)
        return f"(?:{word[:-1]}[워웠운울움]|{stem})"
    if final not in (0, FINAL_SS) or VOWELS[vowel] not in CONJUGATED_VOWELS:
        return word
    vowels = [vowel]
    if VOWELS[vowel] in STEM_VOWELS:
        vowels.append(VOWELS.index(STEM_VOWELS[VOWELS[vowel]]))
    last = "".join(_join_syllable(initial, v, f) for v in vowels for f in ENDING_FINALS)
    return f"{word[:-1]}[{last}]"


def _noun_pattern(word: str, is_first: bool) -> str:
    """서술어 앞 낱말. 조사가 달라도 찾는다.

    표에 조사 없이 적힌 한 글자('이 아파')는 바로 이어질 때만 본다. '이 약 때문에 아파'를 잡지 않는다
    """
    noun = PARTICLE_AT_END.sub("", word) or word
    if is_first and noun == word and len(noun) == 1:
        return rf"{noun}\s*"
    is_optional = len(noun) > 1 or not is_first
    return rf"{noun}(?:{PARTICLES}){'?' if is_optional else ''}\s*{WORDS_BETWEEN}"


def build_pattern(expression: str) -> re.Pattern[str]:
    *nouns, last = expression.split()
    body = "".join(_noun_pattern(word, i == 0) for i, word in enumerate(nouns))
    body += _ending_pattern(last)
    if nouns:
        # '무릎이 아파'의 '이 아파'를 치통으로 보지 않는다
        body = rf"(?<![가-힣]){body}"
    elif len(last) == 1:
        # '구멍', '머리가 멍해'의 '멍'을 타박상으로 보지 않는다
        body = rf"(?<![가-힣]){body}(?=(?:{PARTICLES})|\s|$)"
    return re.compile(body + NOT_NEGATED + NOT_TAKING_MEDICINE)


@lru_cache
def _patterns() -> tuple[tuple[re.Pattern[str], Symptom], ...]:
    symptom_map = load_symptom_map(MAPPING_DIR / "symptom_efficacy.csv")
    return tuple((build_pattern(e), keywords) for e, keywords in symptom_map.items())


@lru_cache
def _efficacy_terms() -> tuple[str, ...]:
    """매핑표의 허가 효능 용어 전부. 긴 것부터"""
    terms = {term for _, symptom in _patterns() for term in symptom}
    return tuple(sorted(terms | NOT_EFFICACY_TERMS, key=len, reverse=True))


# 증상 문의마다 같은 효능 문장 약 3,500개를 다시 읽지 않게 한다 (처음 약 0.2초, 12/29 로컬)
@lru_cache(maxsize=4096)
def find_efficacy_terms(text: str) -> frozenset[str]:
    """효능 문장에 적힌 용어. '코 막힘'처럼 띄어쓰기가 달라도 찾는다.

    긴 용어부터 찾고 지운다. '눈의 가려움'에 쓰는 안약을 피부 '가려움'에 쓰는 약으로 보지 않는다
    """
    rest = "".join(text.split())
    other_causes = [
        (match.span(), terms)
        for pattern, terms in OTHER_CAUSE_TERMS
        for match in pattern.finditer(rest)
    ]
    found: set[str] = set()
    for term in _efficacy_terms():
        compact = "".join(term.split())
        if compact not in rest:
            continue
        spans = [span for span, terms in other_causes if term in terms]
        if any(
            not any(start <= match.start() < end for start, end in spans)
            for match in re.finditer(re.escape(compact), rest)
        ):
            found.add(term)
        # 자리(위치)가 밀리지 않게 같은 길이의 공백으로 지운다
        rest = rest.replace(compact, " " * len(compact))
    return frozenset(found - NOT_EFFICACY_TERMS)


def find_symptoms(text: str) -> list[Symptom]:
    """질문에 나온 순서대로 돌려준다. 매핑표에 없는 증상이면 빈 리스트"""
    spans: dict[Symptom, tuple[int, int]] = {}
    for pattern, symptom in _patterns():
        match = pattern.search(text)
        if match is None:
            continue
        start, end = match.span()
        known_start, known_end = spans.get(symptom, (0, 0))
        if end - start > known_end - known_start:
            spans[symptom] = (start, end)
    # '생리 때 배 아파'의 '배 아파'처럼 더 긴 표현 안에서 시작하는 것은 뺀다
    kept = [
        symptom
        for symptom, (start, end) in spans.items()
        if not any(s <= start < e and e - s > end - start for s, e in spans.values())
    ]
    return sorted(kept, key=lambda symptom: spans[symptom][0])
