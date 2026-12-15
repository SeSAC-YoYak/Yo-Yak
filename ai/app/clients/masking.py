"""OpenAI로 보내거나 저장하기 전 개인정보 마스킹 (정책정의서 2·4번).

대상: 이름, 주민번호, 연락처, 병원명.
찾기(PiiDetector)와 바꾸기(mask_text)를 나눴다. 사전·NER 탐지기는 PiiDetector로 만들어
DEFAULT_DETECTORS에 더하면 되고, mask_text를 쓰는 코드는 바꾸지 않는다.

정규식만으로는 단서 없는 이름("홍길동이 약 먹었어")이나 "병원"이 없는 병원명("세브란스")을
찾지 못한다. 알려진 한계는 tests/test_masking.py의 KNOWN_MISSES에 모아 둔다.
찾은 원문은 로그·예외 메시지에 남기지 않는다 (코드 컨벤션 8번).
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class PiiType(Enum):
    """값은 치환 표시. 구간이 겹치면 먼저 적은 유형의 표시를 쓴다."""

    RESIDENT_ID = "[주민번호]"
    CONTACT = "[연락처]"
    HOSPITAL = "[병원]"
    NAME = "[이름]"


_PRIORITY = {pii_type: order for order, pii_type in enumerate(PiiType)}


@dataclass(frozen=True)
class PiiSpan:
    """text[start:end]가 개인정보라는 뜻. 원문은 담지 않는다."""

    start: int
    end: int
    type: PiiType


class PiiDetector(Protocol):
    def detect(self, text: str) -> list[PiiSpan]: ...


# ---------- 숫자로 된 개인정보 ----------


def _words(*lines: str) -> list[str]:
    return " ".join(lines).split()


# 탐지할 때만 전각 문자를 반각으로 본다. 길이가 같아 위치가 어긋나지 않는다.
_FULL_WIDTH = str.maketrans("０１２３４５６７８９－（）", "0123456789-()")

_DASH = r"[ \t]?[-–—]?[ \t]?"
_PHONE_SEP = r"[ \t]?[-–—.·)]?[ \t]?"
_NOT_IN_NUMBER = r"(?<!\d)(?<!\d-)(?<!\d\.)"

# 생년월일 6자리(월·일 확인) + 성별 1~8 + 6자리. 뒤를 *로 가린 것도 포함
_RESIDENT_ID = re.compile(
    r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])"
    + _DASH
    + r"[1-8](?:\d{6}|[*●○xX]{6})(?!\d)"
)

_CONTACTS = (
    # 휴대폰
    re.compile(
        _NOT_IN_NUMBER
        + r"(?:\+?82[ \t]?[-–.]?[ \t]?\(?0?\)?|0)1[016789]"
        + _PHONE_SEP
        + r"\d{3,4}"
        + _PHONE_SEP
        + r"\d{4}(?!\d)"
    ),
    # 지역번호, 070·080·050X
    re.compile(
        _NOT_IN_NUMBER
        + r"\(?0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4]|70|80|50\d)"
        + _PHONE_SEP
        + r"\d{3,4}"
        + _PHONE_SEP
        + r"\d{4}(?!\d)"
    ),
    # 대표번호. "1600-1800mg" 같은 범위 표기는 단위로 거른다
    re.compile(
        r"(?<![\d-])(?:15(?:22|33|44|66|77|88|99)|16(?:00|44|61|66|70|88)"
        r"|18(?:00|11|33|55|77|99))[-–—]\d{4}(?![\d-])"
        r"(?![ \t]?(?:mg|mcg|g|μg|µg|㎎|㎍|㎖|ml|mL|IU|kcal|단위|칼로리|밀리|보|원|정))"
    ),
    # 지역번호가 없으면 단서가 있을 때만
    re.compile(
        r"(?:전화번호|전화|연락처|휴대폰(?:[ ]?번호)?|핸드폰(?:[ ]?번호)?|TEL|Tel|tel)"
        r"[은는이가]?[ \t]*:?[ \t]*(?P<pii>\d{3,4}[-–— ]\d{4})(?!\d)"
    ),
    # 이메일
    re.compile(
        r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{2,63}){1,3}"
    ),
)

# 숫자 개인정보를 찾은 자리에 채우는 문자. "홍길동010-..."처럼 붙어 있어도 경계로 본다.
_FOUND = "\x00"


# ---------- 병원명 ----------

# 긴 것부터 맞춰 본다
_HOSPITAL_KINDS = sorted(
    _words(
        "정형외과 신경외과 성형외과 흉부외과 일반외과 대장항문외과 항문외과 외과",
        "소화기내과 순환기내과 호흡기내과 신장내과 내분비내과 류마티스내과",
        "혈액종양내과 감염내과 심장내과 일반내과 내과 이비인후과 소아청소년과 소아과",
        "산부인과 비뇨의학과 비뇨기과 정신건강의학과 정신과 신경과 피부과 안과 치과",
        "가정의학과 재활의학과 마취통증의학과 통증의학과 영상의학과 응급의학과",
        "한의원 의원 병원 의료원 보건소 보건지소 클리닉 메디컬센터",
    ),
    key=len,
    reverse=True,
)
# 한 글자 이름("차병원")은 이 종류에서만 인정한다. "불안과"의 '안과'를 피하기 위해서다.
_ONE_LETTER_KINDS = ("병원", "의원")

# 특정 병원을 가리키지 않는 말. 앞부분이 이 말로만 되어 있으면 가리지 않는다.
_GENERIC_WORDS = sorted(
    {
        *_HOSPITAL_KINDS,
        *_words(
            "대학교 대학 종합 상급종합 상급 전문 요양 한방 재활 정신 어린이 아동 여성",
            "동물 노인 개인 공공 국립 시립 협력 지역 일반 제휴 응급 야간 당직 주말",
            "동네 근처 집앞 주변 시내 시골 읍내 해외 가까운 작은 유명한 단골 친구",
            "엄마 아빠 우리 저희 다른 같은 어느 무슨 어떤 여러 아무 모든 처음 원래",
            "다음 다니던 다니는 가던 갔던 어제 오늘 내일 지난번 그때 저번 이번 매번",
            "자주 보통 담당 또는 국회 교감 부교감 말초 자율 중추",
            "그 이 저 내 네 제 큰 새 옆 전 간 갈 타 본 한 두 몇 각 및 시 구 군 도",
        ),
    },
    key=len,
    reverse=True,
)
_GENERIC_ONLY = re.compile(f"(?:{'|'.join(_GENERIC_WORDS)})*")

_HOSPITAL = re.compile(
    r"(?<![가-힣A-Za-z0-9])(?P<university>[가-힣]{2,10}대학교[ ])?"
    r"(?P<front>[가-힣A-Za-z0-9]{0,15}?)"
    rf"(?P<kind>(?:{'|'.join(_HOSPITAL_KINDS)}){{1,3}})(?!(?<=병원)[성체균])"
)


def _is_proper_hospital(match: re.Match[str]) -> bool:
    if match["university"]:
        return True
    front = match["front"]
    if len(front) < 2 and not match["kind"].endswith(_ONE_LETTER_KINDS):
        return False
    return _GENERIC_ONLY.fullmatch(front) is None


# ---------- 이름 ----------

_SURNAME = (
    r"(?:남궁|황보|선우|제갈|독고|사공|"
    r"[김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진지"
    r"엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용])"
)
_NAME = rf"(?P<pii>{_SURNAME}[가-힣]{{1,2}})"
_FULL_NAME = rf"(?P<pii>{_SURNAME}[가-힣]{{2}})"
_WORD_START = r"(?<![가-힣])"
_NAME_END = (
    r"(?=이에요|예요|이예요|입니다|이고|이야|야|이라고|라고|이며|인데|이요"
    rf"|[\s,.!?()/\[\]{_FOUND}]|$)"
)
_NAME_LABEL = (
    r"(?:환자[ ]?(?:명|성명|이름)|성명|성함|수진자명?|피보험자명?"
    r"|보호자[ ]?(?:명|성명|이름))"
)
_AGE = r"(?:만[ ]?)?\d{1,3}"
_SEX = r"(?:남자?|여자?|M|F)"

# 성씨로 시작하는 약 이름(우루사, 이가탄)과 일반 명사가 많아 단서가 있을 때만 이름으로 본다.
_NAMES = (
    # 환자명: 홍길동 / 환자명 홍길동
    re.compile(_NAME_LABEL + r"[ \t]*:[ \t]*" + _NAME + _NAME_END),
    re.compile(_NAME_LABEL + r"[ \t]+" + _FULL_NAME + _NAME_END),
    re.compile(r"(?:환자|보호자)[ \t]*:[ \t]*" + _NAME + _NAME_END),
    # 이름: 홍길동 ("약 이름:", "제품 이름:"은 제외)
    re.compile(
        r"(?<!약)(?<!약 )(?<!제품)(?<!제품 )(?<!성분)(?<!성분 )(?<!영양제)(?<!영양제 )"
        r"(?<!병)(?<!병 )(?<!병원)(?<!병원 )이름[ \t]*:[ \t]*" + _NAME + _NAME_END
    ),
    # 제 이름은 홍길동이에요
    re.compile(
        _WORD_START
        + r"(?:제|내|저의|나의|본인|환자|보호자|엄마|아빠|어머니|아버지|남편"
        r"|아내|할머니|할아버지|아들|딸)[ ]?이름[은이]?[ \t]*" + _NAME + _NAME_END
    ),
    # 저는 홍길동이라고 합니다
    re.compile(
        _WORD_START
        + r"(?:저는|나는|전|난|제가)[ ]"
        + _NAME
        + r"(?=이?라고[ ]?(?:합니다|해|하는데|불러))"
    ),
    # 홍길동님, 홍길동 씨
    re.compile(_WORD_START + _NAME + r"(?=[ ]?(?:님|씨))"),
    # 홍길동 원장님
    re.compile(
        _WORD_START
        + _FULL_NAME
        + r"(?=[ ]?(?:선생님|원장|과장님|약사님|간호사님|교수))"
    ),
    # 홍길동(남/62세), 홍길동 (M/62), 홍길동(62세)
    re.compile(
        _WORD_START
        + _FULL_NAME
        + rf"(?=[ ]?\([ ]?(?:{_SEX}[ ]?[/,]?[ ]?{_AGE}[ ]?세?"
        + rf"|{_AGE}[ ]?세?[ ]?[/,][ ]?{_SEX}|{_AGE}[ ]?세)[ ]?\))"
    ),
    # 홍길동010-1234-5678
    re.compile(_WORD_START + _FULL_NAME + rf"(?={_FOUND})"),
)

# 성씨로 시작하지만 이름이 아닌 말
_NOT_NAMES = frozenset(
    _words(
        # 호칭·직업
        "선생 고객 이모 고모 장모 장인 원장 과장 소장 주인 은사 조상 공주 신부 하느",
        "주치의 담당의 전문의 전공의 간호사 안경사 이용자 신청자 조카 손주 손자 손녀",
        "어머 어머니 제부 제수 형부 오라버 여러분 우리",
        # 건강 상태·대상
        "임산부 임신부 수유부 고령자 신생아 장애인 남학생 여학생 고혈압 저혈압 고지혈",
        "신부전 심부전 천식",
        # 진료과와 꾸미는 말
        "정신과 신경과 소아과 한의원 유명한 조용한 오늘도",
        # 씨앗 ("홍화씨")
        "홍화 고추 오이 유채 배추 호박 마음",
        # "연락처010-..."
        "연락처 전화는 전화로 남편은 이상해",
    )
)


def _span(match: re.Match[str], pii_type: PiiType) -> PiiSpan:
    group = "pii" if "pii" in match.re.groupindex else 0
    return PiiSpan(match.start(group), match.end(group), pii_type)


class RegexDetector:
    """정규식으로 찾는다. 외부 호출을 하지 않는다."""

    def detect(self, text: str) -> list[PiiSpan]:
        text = text.translate(_FULL_WIDTH).replace("：", ":")
        spans = [_span(m, PiiType.RESIDENT_ID) for m in _RESIDENT_ID.finditer(text)]
        for pattern in _CONTACTS:
            spans += [_span(m, PiiType.CONTACT) for m in pattern.finditer(text)]

        for span in spans:
            filler = _FOUND * (span.end - span.start)
            text = text[: span.start] + filler + text[span.end :]

        spans += [
            _span(m, PiiType.HOSPITAL)
            for m in _HOSPITAL.finditer(text)
            if _is_proper_hospital(m)
        ]
        for pattern in _NAMES:
            spans += [
                _span(m, PiiType.NAME)
                for m in pattern.finditer(text)
                if m["pii"] not in _NOT_NAMES
            ]
        return spans


DEFAULT_DETECTORS: tuple[PiiDetector, ...] = (RegexDetector(),)


def _merge_spans(spans: Iterable[PiiSpan]) -> list[PiiSpan]:
    """겹치는 구간을 하나로 합친다. 일부만 가려지고 나머지가 남는 일을 막는다."""
    merged: list[PiiSpan] = []
    for span in sorted(spans, key=lambda s: (s.start, s.end)):
        if merged and span.start < merged[-1].end:
            last = merged[-1]
            merged[-1] = PiiSpan(
                last.start,
                max(last.end, span.end),
                min(last.type, span.type, key=_PRIORITY.__getitem__),
            )
        else:
            merged.append(span)
    return merged


def mask_text(text: str, detectors: Sequence[PiiDetector] = DEFAULT_DETECTORS) -> str:
    """개인정보를 [이름]·[주민번호]·[연락처]·[병원]으로 바꾼다. 여러 번 적용해도 같다."""
    masked, _ = mask_types(text, PiiType, detectors)
    return masked


def mask_types(
    text: str,
    types: Collection[PiiType] | type[PiiType],
    detectors: Sequence[PiiDetector] = DEFAULT_DETECTORS,
) -> tuple[str, Counter[PiiType]]:
    """고른 유형만 바꾸고, 유형별로 몇 군데 바꿨는지 함께 돌려준다 (원문은 돌려주지 않는다)."""
    # 자모가 풀린 한글(macOS 등)은 정규식에 걸리지 않으므로 먼저 합친다
    text = unicodedata.normalize("NFC", text)
    parts: list[str] = []
    cursor = 0
    counts: Counter[PiiType] = Counter()
    found = (s for d in detectors for s in d.detect(text) if s.type in types)
    for span in _merge_spans(found):
        counts[span.type] += 1
        parts += [text[cursor : span.start], span.type.value]
        cursor = span.end
    return "".join([*parts, text[cursor:]]), counts


class RegexMasker:
    """상담 그래프의 Masker 약속(graph/adapters/base.py)에 맞춘 어댑터."""

    async def mask(self, text: str) -> str:
        return mask_text(text)
