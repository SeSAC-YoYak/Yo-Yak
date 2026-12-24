"""일반의약품 용법 글을 나이별 1회 용량·하루 횟수·하루 최대 용량으로 나눈다 (이슈 #88, drug_dosage_limit).

    parse_usage("성인 1회 1~2정씩 1일 3회 식후에 복용한다.").limits
    → (DosageLimit(age_from=None, age_to=None, dose_min=1, dose_max=2, dose_unit="정", freq_min=3, freq_max=3, ...),)

추정하지 않는 방법: 글을 앞에서부터 아는 표현(나이·1회량·횟수·하루 최대·뜻에 영향 없는 말)으로 하나씩 읽는다.
모르는 말이 하나라도 있으면 그 약은 통째로 읽지 못한 것으로 하고 reason에 이유를 남긴다. 숫자만 골라 읽으면
'심할 때는 2정' 같은 조건이나 어린이 용량을 놓치기 때문이다. 바르는 약, 성분량(mg)만 적힌 글, 표, 증상별 용법도
같은 방법으로 걸러진다.

나이: '성인'만 있거나 나이 말이 없으면 age_from·age_to가 None이다 (schema.sql: 성인 기준이면 NULL).
하루 최대: 글에 있으면 그 값(UD_DOC), 없으면 1회 최대량 × 하루 최대 횟수(CALCULATED).
DUR 용량주의(DUR_CAPACITY)는 성분 기준이라 여기서 보지 않는다.
"""
import re
import unicodedata
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

UD_DOC = "UD_DOC"
CALCULATED = "CALCULATED"

UNITS = {
    "정": "정", "캡슐": "캡슐", "캅셀": "캡슐", "캎셀": "캡슐", "캅슐": "캡슐", "연질캡슐": "캡슐",
    "포": "포", "병": "병", "환": "환", "앰플": "앰플", "앰풀": "앰플", "바이알": "바이알", "팩": "팩", "스틱": "스틱",
    "매": "매", "젤리": "젤리", "트로키": "트로키", "ml": "mL", "cc": "mL", "밀리리터": "mL",
}
# 하루 24번보다 많거나 한 번에 이보다 많이 먹는 값은 잘못 읽은 것으로 본다. 환약은 한 번에 수십 환을 먹기도 한다
MAX_FREQUENCY = 12
MAX_DOSE = {"mL": 200, "환": 100}
DEFAULT_MAX_DOSE = 20


@dataclass(frozen=True)
class DosageLimit:
    """drug_dosage_limit 한 행 (item_seq 제외)."""

    age_from: int | None
    age_to: int | None
    dose_min: Decimal
    dose_max: Decimal
    dose_unit: str
    freq_min: int
    freq_max: int
    daily_max: Decimal
    daily_max_unit: str
    limit_source: str
    source_text: str


@dataclass(frozen=True)
class ParseResult:
    """limits가 비어 있으면 reason에 읽지 못한 이유가 있다."""

    limits: tuple[DosageLimit, ...] = ()
    reason: str | None = None


class UnreadableUsage(Exception):
    """확실히 읽을 수 없는 용법 글."""


# --- 글자 정리 ---

# NFKC는 '1½'을 '11⁄2'로 만든다. 먼저 '1½' → '3/2'로 바꾼다
_VULGAR = "½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞"
_MIXED_FRACTION = re.compile(rf"(\d*)\s*([{_VULGAR}])")


def _fraction_text(match: re.Match[str]) -> str:
    numerator, denominator = unicodedata.normalize("NFKC", match[2]).split("\u2044")
    whole = int(match[1] or 0)
    return f"{whole * int(denominator) + int(numerator)}/{denominator}"


def normalize_usage(text: str) -> str:
    """전각 숫자, 여러 가지 물결표·줄표, 단위 표기를 하나로 맞춘다."""
    text = _MIXED_FRACTION.sub(_fraction_text, text)
    text = unicodedata.normalize("NFKC", text).replace("\u2044", "/").replace("&nbsp;", " ")
    text = re.sub(r"[∼〜–—―−‐‑]", "~", text)
    text = re.sub(r"(?<=[\d세월회정포환병슐셀상과])\s*-\s*(?=만?\s*\d)", "~", text)
    text = re.sub(r"[ \t\u200b\ufeff]+", " ", text)
    return re.sub(r" ?~ ?", "~", text).strip()


# --- 표현 ---

_NUMBER = r"(?<![\d.,/])(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?(?:/\d+)?)(?![\d/])"
_UNIT = "(?i:" + "|".join(sorted(UNITS, key=len, reverse=True)) + r")(?!도)"
# 앞의 단위는 '1정~2정'에서만 넘긴다. 그러지 않으면 '1정 매 식후'의 단위를 '매'로 읽는다
_AMOUNT = rf"(?P<low>{_NUMBER})\s*(?:(?:{_UNIT})?~(?P<high>{_NUMBER}))?\s*(?P<unit>{_UNIT})"
_MASS = r"(?i:mg|g|㎎|밀리그램|밀리그람|그램|그람)"
_AGE = r"만?\s*\d+\s*(?:세|개월)"
_AGE_RANGE = (
    r"만?\s*(?P<from>\d+)(?!\d)\s*(?P<from_unit>세|개월)?\s*"
    r"(?:(?P<from_word>이상|초과|부터)\s*(?:의\s*)?(?:소아|어린이)?\s*[~,]?|~)\s*"
    r"만?\s*(?P<to>\d+)(?!\d)\s*(?P<to_unit>세|개월)\s*(?P<to_word>미만|이하|까지)?"
)
_DAY = r"(?:1\s*일|하루)(?:\s*에)?"
_TAKE = r"(?:복용|투여|경구\s*투여|경구\s*복용|경구복용|사용|섭취)"
# 1회량 뒤 괄호. 같은 양을 다르게 적은 것만 넘긴다. '(1일 4정)'이나 나이가 들어 있으면 모르는 말로 둔다
_SAME_AMOUNT = (
    rf"(?:\s*\(\s*(?:1\s*회\s*(?:용량|복용량))?\s*,?\s*"
    rf"(?:성인\s*(?:용량의\s*)?{_NUMBER}|{_UNIT}|[^()\n일세]{{0,30}}?{_NUMBER}(?:~{_NUMBER})?\s*(?:{_MASS}|{_UNIT}))?\s*\))*"
)

_PEOPLE = r"(?:의|인)?\s*(?:(?:소아|어린이|유아|영아|영ᆞ유아|유ᆞ소아|환자)\s*[,및]?\s*)*"
_NEVER = r"(?:않는다|말\s*것|않습니다|마십시오|마세요|않도록\s*한다|않으며|않는\s*것이\s*바람직하다)"
# 위에서부터 먼저 맞는 것을 쓴다
_TOKENS = [
    # '1일 3회 식후 및 필요 시 취침 시': 하루 3회인지 4회인지 정할 수 없다
    ("EXTRA", re.compile(r"필요(?:한\s*경우|\s*시)\s*(?:에는|에|는)?\s*,?\s*(?:취침|자기\s*전)")),
    # 먹지 않는 나이. 저장하지 않는다
    ("SKIP", re.compile(
        rf"(?:{_AGE_RANGE}|{_AGE}\s*(?:미만|이하)){_PEOPLE}(?:은|는|에게는|에게|에는|에)?\s*:?\s*(?:이\s*약을\s*)?"
        rf"(?:{_TAKE}(?:하지|시키지)\s*{_NEVER}|{_TAKE}\s*금지|의사의\s*지시에\s*따른다|이\s*약에\s*대한\s*안전성\s*및\s*유효성이\s*확립되지\s*않았다)"
    )),
    # 하루 최대. '1일 최대 4그램(8정)을 초과하여 복용하지 않는다', '24시간 동안 6정을 초과하지 말 것'
    ("CAP", re.compile(
        rf"(?:{_DAY}|24\s*시간\s*(?:동안|이내에|내에?))\s*(?:최대\s*(?:용량은|복용량은)?\s*)?"
        rf"(?:{_NUMBER}\s*{_MASS}\s*\(\s*(?:이\s*약\s*)?)?{_AMOUNT}(?:\s*\))?{_SAME_AMOUNT}\s*(?:을|를)?\s*"
        rf"(?:초과|넘)(?:하여|해서|하지|지|어)?\s*(?:복용|투여)?(?:하지)?\s*{_NEVER}"
    )),
    # 표나 줄 앞에 '1회 용량'을 한 번만 적은 글. 뒤에 나오는 양은 모두 1회량이다
    ("SHARED", re.compile(
        r"다음(?:의)?\s*1\s*회(?:의)?\s*(?:용량|복용량)(?:을|를)?|연령\s*\|\s*1\s*회\s*(?:용량|복용량)(?=\s*\n)"
        r"|1\s*회(?=\s*만?\s*\d+\s*(?:세\s*)?~\s*\d+\s*세)"
    )),
    ("RANGE", re.compile(_AGE_RANGE)),
    ("AGE", re.compile(r"만?\s*(?P<age>\d+)(?!\d)\s*(?P<age_unit>세|개월)?\s*(?P<word>이상|초과|미만|이하)")),
    ("FREQ", re.compile(
        rf"(?:{_DAY}|매일)\s*(?P<most>최대\s*)?(?P<low>\d+)\s*(?:회|번)?(?:~(?P<high>\d+))?\s*(?:회|번)(?!\s*(?:용?량|분|이상))"
        r"\s*(?P<limit>까지로?|이내|(?:의|를)?\s*한도로)?(?:\s*하(?:여|고|되|며))?"
    )),
    ("DOSE", re.compile(
        rf"1\s*회(?:\s*(?:복용량|투여량|용량|량))?\s*(?:에|당|:|은|,)?\s*(?:[가-힣A-Za-z]+로서\s*)?"
        rf"(?:{_NUMBER}(?:~{_NUMBER})?\s*{_MASS}\s*\(\s*)?{_AMOUNT}(?:\s*\))?{_SAME_AMOUNT}"
    )),
    # '은행엽건조엑스로서 1회 240mg, 1일 1회 1정'의 240mg. 개수가 따로 적혀 있을 때만 넘긴다
    ("MASS", re.compile(rf"1\s*회\s*(?P<mass_low>{_NUMBER})(?:~(?P<mass_high>{_NUMBER}))?\s*{_MASS}(?![a-z/])")),
    ("EVERY", re.compile(
        rf"(?:매\s*)?(?P<hours>\d+)\s*시간\s*(?:마다|간격으로)(?=\s*(?:1\s*회\s*)?{_AMOUNT}|\s*(?:충분한\s*)?물)"
        .replace("(?P<low>", "(?:").replace("(?P<high>", "(?:").replace("(?P<unit>", "(?:")
    )),
    # '1병을 1일 1회'는 하루 한 번이라 1회량이 분명하다
    ("DOSE", re.compile(rf"{_AMOUNT}{_SAME_AMOUNT}\s*(?:씩\s*)?(?:을|를)?\s*,?\s*(?=1\s*일\s*1\s*회(?!\s*~))")),
    # '1일 1회 1정', '만 15세 이상 1포'처럼 '1회' 없이 적은 양
    ("BARE_DOSE", re.compile(rf"{_AMOUNT}(?P<each>\s*씩)?{_SAME_AMOUNT}")),
    ("ADULT", re.compile(r"(?:보통\s*|통상\s*)?(?:성인|대인)")),
]
# 나이·양·횟수에 영향이 없는 말. 숫자가 든 표현은 복용 시각과 간격뿐이다
_HARMLESS = re.compile("|".join([
    r"^1~1\s*\.", r"\d+\s*[.)](?=\s*(?:보통|성인|만\s*\d))",
    r"[가-힣A-Za-z]+로서(?=\s*(?:1\s*회|1\s*일))",
    r"식사와\s*(?:관계|상관)\s*없이|식사\s*여부와\s*(?:관계|상관)\s*없이",
    # 먹는 때
    r"(?:식사\s*(?:후|전)|식후|식전|취침\s*전?)\s*(?:약\s*)?30\s*분(?:\s*~\s*1\s*시간)?(?:\s*(?:이내|전|후))?",
    r"식후\s*즉시|식사\s*(?:직전|직후|전|후|중|시)|(?:매\s*)?식(?:전|후|간|사)|공복(?:\s*\(빈\s*속\))?\s*시?(?:\s*(?:를|을)?\s*피하여)?",
    r"취침\s*(?:전|시)|자기\s*전|아침|점심|저녁|직후|직전|매",
    r"\(?\s*식사\s*때와?\s*식사\s*때\s*사이(?:에)?\s*\)?",
    r"필요\s*시|필요한\s*경우|(?:동통(?:\(통증\))?|통증|발작|증상)\s*시|동통(?:\(통증\))?|증상이\s*있을\s*때",
    # 간격. 1회량과 하루 횟수는 따로 읽는다
    r"\(\s*\d+(?:~\d+)?\s*시간\s*마다\s*\)|\d+(?:~\d+)?\s*시간\s*마다",
    rf"(?:다만\s*,?\s*)?1\s*일\s*2\s*회\s*이상\s*{_TAKE}\s*(?:하는\s*경우|시|할\s*때|할\s*경우)(?:에)?는?",
    r"(?:원칙적으로\s*)?(?:안전성을\s*고려하여\s*)?(?:복용|투여)?\s*간격[은을]?\s*(?:약\s*)?\d+(?:~\d+)?\s*시간(?:\s*이상)?(?:으로)?",
    r"(?:약\s*)?\d+(?:~\d+)?\s*시간\s*(?:이상)?(?:의)?\s*간격(?:을|으로)?",
    # 되풀이되는 안내 문장
    r"연령\s*(?:\(나이\)|\[나이\])?\s*,?\s*(?:및|과)?\s*증상에\s*따라\s*(?:적절(?:히|하게)|적의)\s*증감(?:한다|합니다|하십시오|할\s*수\s*있(?:다|습니다))",
    (r"다만\s*,?\s*초회(?:\(처음(?:\s*복용)?\))?는\s*최소량(?:\(적은\s*양\))?을?\s*복용하고\s*,?\s*변의\s*모양과\s*상태를?\s*보면서\s*조금씩\s*"
     r"증량(?:\([^()\n\d]*\))?\s*또는\s*감량(?:\([^()\n\d]*\))?(?:한다|합니다|하여\s*복용한다)?"),
    r"이\s*약은\s*가능한\s*최단\s*기간\s*동안\s*최소\s*유효\s*용량으로\s*복용(?:한다|합니다|하며)?",
    r"의사의\s*처방\s*없이\s*고용량을\s*복용하지\s*않는다",
    r"다만\s*,?\s*꼭\s*필요한\s*경우(?:에는)?\s*의사의\s*진료를\s*받는다",
    r"아스피린을\s*함유하는\s*제제는\s*위장관\s*출혈의\s*이상반응으로\s*인하여[^\d\n]*?식전에\s*복용할\s*수\s*있다",
    r"출혈의\s*위험이\s*있으므로\s*수술\(치과수술\s*포함\)을\s*하는\s*경우에는[^\d\n]*?상담을\s*실시하여야\s*한다",
    # 얼마나 오래 먹는지. 한 번·하루 양과는 관계없다
    rf"(?:단|다만)?\s*,?\s*\d+\s*(?:주|개월|일)\s*(?:이상|을\s*초과하여)\s*(?:계속\s*)?{_TAKE}하지\s*{_NEVER}",
    r"치료\s*기간은\s*\d+(?:~\d+)?\s*(?:주|개월)(?:이다|입니다)",
    rf"급성\s*호흡기\s*질환에\s*{_TAKE}\s*시\s*연속으로\s*\d+\s*일\s*이상\s*{_TAKE}하지\s*{_NEVER}",
    # 뒤의 하루 최대는 CAP으로 읽는다
    r"단\s*,(?=\s*1\s*일)",
    r"의사의\s*지시에\s*따른다|상기량을|되도록이면?|하여(?=\s*(?:되도록|식|공복))",
    # 먹는 방법
    r"\((?:빈\s*속|나이|먹는다|복용한다|먹습니다|사용|투여)\)",
    r"(?:큰\s*컵으로\s*)?(?:충분한|적당한|소량의|다량의|한\s*컵의|적은|따뜻한|미지근한|찬)?\s*(?:양의\s*)?물(?:\s*한\s*컵)?(?:\s*또는\s*생강차)?(?:과|이나|에|로|또는)?(?:\s*함께)?",
    r"장용정이므로(?=\s*충분한\s*물)|물\s*없이|개어서|혀\s*위에\s*놓고|직접|생강차로|식사와\s*함께",
    r"입\s*안에서|녹이거나|녹여서?|씹어서?|씹거나|씹지\s*(?:않고|말고)|삼켜서?|삼킨다|타서|반드시|충분히|흔들어서?|잘|그대로|천천히|서서히",
    rf"{_TAKE}\s*(?:한다|합니다|하십시오|하세요|할\s*것|할\s*수\s*있(?:다|습니다)|함|하며|하고|하되|하도록\s*한다|시)?|먹는다|먹습니다|마신다|한다|합니다|할\s*것|하십시오",
    # 이어 주는 말
    r"청소년|소아|어린이|유아|고령자\s*포함|이상(?=\s*(?:및|이상|의|,|\)|성인|인))",
    r"보통|통상|각각|각|이\s*약(?:을|은)?|경구|다음\s*용량을|만(?=\s*(?:성인|청소년))",
    r"또는|및|이나|그리고|혹은|와|과|씩|의|을|를|에는|에|은|는|인|으로|로|시(?:에)?|이내에?|두고|나누어",
    r"1\s*회(?=\s*(?:[:,]|\n))",
    r"[\s.,:;·ᆞ•○ㅇᄋ◦●■□*※()\[\]/|~-]",
]))


@dataclass
class _Block:
    """나이 하나에 딸린 값들."""

    ages: list[tuple[int | None, int | None]]
    doses: list[tuple[Fraction, Fraction, str]]
    frequencies: list[tuple[int, int]]
    caps: list[tuple[Fraction, str]]
    masses: list[bool]  # 성분량으로 적은 1회량이 범위인지
    intervals: list[int]  # '8시간마다'의 시간. 하루 횟수가 따로 없을 때만 쓴다

    @property
    def has_values(self) -> bool:
        return bool(self.doses or self.frequencies or self.caps or self.masses or self.intervals)


def _new_block() -> _Block:
    return _Block([], [], [], [], [], [])


def _to_fraction(text: str) -> Fraction:
    text = text.replace(",", "")
    # 원문이 '1⅓포'를 '11/3포'로 적은 경우가 있다. 분자가 두 자리면 어느 쪽인지 알 수 없다
    if "/" in text and (len(text.split("/")[0]) > 1 or "." in text):
        raise UnreadableUsage("분수를 읽지 못함")
    value = Fraction(text)
    if value <= 0:
        raise UnreadableUsage("0 이하의 양")
    return value


def _read_amount(match: re.Match[str]) -> tuple[Fraction, Fraction, str]:
    low = _to_fraction(match["low"])
    high = _to_fraction(match["high"]) if match["high"] else low
    unit = UNITS[match["unit"].lower()]
    if high < low:
        raise UnreadableUsage("양의 범위가 거꾸로임")
    if high > MAX_DOSE.get(unit, DEFAULT_MAX_DOSE):
        raise UnreadableUsage("한 번에 먹는 양이 너무 많음")
    return low, high, unit


def _to_years(value: str, unit: str | None) -> Fraction:
    return Fraction(int(value), 12) if unit == "개월" else Fraction(int(value))


def _lowest_age(years: Fraction, word: str | None) -> int:
    """'8세 이상' → 8, '7세 초과' → 8. 개월은 만 나이로 다 채운 해부터 본다 (30개월 이상 → 3세)."""
    if word == "초과":
        return int(years) + 1
    return -(-years.numerator // years.denominator)


def _highest_age(years: Fraction, unit: str | None, word: str | None) -> int:
    """'15세 미만' → 14, '14세 이하'·'14세' → 14. 개월은 그 나이가 모두 들어가는 해까지만 본다 (24개월 미만 → 1)."""
    if word == "미만" or unit == "개월":
        return int(years) - 1
    return int(years)


def _read_tokens(text: str) -> list[_Block]:
    """글을 끝까지 읽어 나이별 묶음으로 나눈다. 모르는 말이 있으면 UnreadableUsage."""
    blocks = [_new_block()]
    shared_header = False
    position = 0
    while position < len(text):
        for kind, pattern in _TOKENS:
            if match := pattern.match(text, position):
                break
        else:
            if not (match := _HARMLESS.match(text, position)) or match.end() == position:
                raise UnreadableUsage(f"모르는 말: {text[position:position + 15].strip()!r}")
            position = match.end()
            continue
        position = match.end()
        block = blocks[-1]
        if kind in ("RANGE", "AGE", "ADULT"):
            if block.has_values:
                block = _new_block()
                blocks.append(block)
            block.ages.append(_read_age(kind, match))
        elif kind == "DOSE":
            block.doses.append(_read_amount(match))
        elif kind == "BARE_DOSE":
            # '1일 3회 6정'은 하루 양일 수 있다. 하루 한 번이거나, '씩'이 있거나, 앞에서 1회 용량을 적는다고 밝혔거나,
            # 앞 나이의 1회량에 이어 나이와 양만 적었을 때만 1회량이다 ('성인 1회 1포, 7~14세 1/2포를 1일 3회')
            once = block.frequencies and block.frequencies[-1] == (1, 1)
            continued = block.ages and not block.frequencies and any(earlier.doses for earlier in blocks[:-1])
            if not (shared_header or match["each"] or once or continued):
                raise UnreadableUsage("1회량인지 알 수 없는 양")
            block.doses.append(_read_amount(match))
        elif kind == "FREQ":
            low = int(match["low"])
            high = int(match["high"] or low)
            if not 1 <= low <= high <= MAX_FREQUENCY:
                raise UnreadableUsage("하루 횟수가 이상함")
            # '1일 3회까지'는 3회를 다 먹으라는 뜻이 아니다
            block.frequencies.append((1 if match["most"] or match["limit"] else low, high))
        elif kind == "EVERY":
            hours = int(match["hours"])
            if hours == 0 or 24 % hours:
                raise UnreadableUsage("하루 횟수로 나눌 수 없는 간격")
            block.intervals.append(hours)
        elif kind == "MASS":
            block.masses.append(match["mass_high"] is not None)
        elif kind == "CAP":
            _, high, unit = _read_cap(match)
            block.caps.append((high, unit))
        elif kind == "SHARED":
            shared_header = True
        elif kind == "EXTRA":
            raise UnreadableUsage("필요할 때 더 먹는 용법")
    return blocks


def _read_cap(match: re.Match[str]) -> tuple[Fraction, Fraction, str]:
    low = _to_fraction(match["low"])
    high = _to_fraction(match["high"]) if match["high"] else low
    if high != low:
        raise UnreadableUsage("하루 최대가 범위로 적힘")
    return low, high, UNITS[match["unit"].lower()]


def _read_age(kind: str, match: re.Match[str]) -> tuple[int | None, int | None]:
    if kind == "ADULT":
        return None, None
    if kind == "RANGE":
        to_unit = match["to_unit"]
        # '3~12세'의 앞 숫자는 뒤와 같은 단위다
        low = _to_years(match["from"], match["from_unit"] or to_unit)
        high = _to_years(match["to"], to_unit)
        if low > high:
            # '15~8세'는 8~15세를 큰 나이부터 적은 것이다. '이상'·'미만'이 붙으면 어느 쪽이 틀렸는지 알 수 없다
            if match["from_word"] or match["to_word"]:
                raise UnreadableUsage("나이의 범위가 거꾸로임")
            return _lowest_age(high, None), _highest_age(low, match["from_unit"] or to_unit, None)
        return _lowest_age(low, match["from_word"]), _highest_age(high, to_unit, match["to_word"])
    years = _to_years(match["age"], match["age_unit"])
    if match["word"] in ("이상", "초과"):
        return _lowest_age(years, match["word"]), None
    return 0, _highest_age(years, match["age_unit"], match["word"])


def _merge_ages(ages: list[tuple[int | None, int | None]]) -> tuple[int | None, int | None]:
    """'성인 및 12세 이상 소아', '성인(만 15세 이상)' → (12, None), (15, None). '성인'만 있거나 없으면 (None, None)."""
    numbered = sorted({age for age in ages if age != (None, None)})
    if not numbered:
        return None, None
    if len(numbered) > 1:
        raise UnreadableUsage("나이가 여러 개")
    age_from, age_to = numbered[0]
    if len(numbered) < len(set(ages)) and age_to is not None and age_to < 19:
        raise UnreadableUsage("성인과 어린이 나이가 함께 적힘")
    return age_from, age_to


def _to_decimal(value: Fraction) -> Decimal:
    return (Decimal(value.numerator) / Decimal(value.denominator)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _only(values: list, name: str):
    unique = set(values)
    if len(unique) != 1:
        raise UnreadableUsage(f"{name} 여러 개" if unique else f"{name} 없음")
    return values[0]


def _interval_to_frequency(block: _Block) -> tuple[int, int]:
    """'8시간마다' → 하루 1~3회. 간격이 짧으면 하루 최대가 적혀 있을 때만 쓴다.

    간격은 가장 자주 먹을 때의 기준이라 최소는 1회로 둔다. 3~3회로 두면 하루 2번 먹는 사람이 등록할 수 없다.
    """
    hours = _only(block.intervals, "간격이")
    if hours < 8 and not block.caps:
        raise UnreadableUsage("하루 횟수가 없음")
    return 1, 24 // hours


def _to_limits(blocks: list[_Block], source_text: str) -> tuple[DosageLimit, ...]:
    dosed = [block for block in blocks if block.doses]
    if not dosed:
        raise UnreadableUsage("1회량이 없음")
    for block in dosed:
        if not block.frequencies and block.intervals:
            block.frequencies.append(_interval_to_frequency(block))
    # 나이별로 1회량만 있고 횟수는 앞이나 끝에 한 번만 적은 글: 모든 나이에 같은 횟수를 쓴다
    frequencies = [frequency for block in blocks for frequency in block.frequencies]
    own_frequency = all(block.frequencies for block in dosed)
    if own_frequency and any(block.frequencies for block in blocks if not block.doses):
        raise UnreadableUsage("하루 횟수가 여러 개")
    shared = None if own_frequency else _only(frequencies, "하루 횟수가")
    if not own_frequency and len(frequencies) > 1:
        raise UnreadableUsage("하루 횟수가 여러 개")
    if any(block.masses or block.intervals for block in blocks if not block.doses):
        raise UnreadableUsage("개수 없이 성분량이나 간격만 적힘")
    if any(block.caps for block in blocks if not block.doses) or (
        len(dosed) > 1 and any(block.caps for block in dosed) and not all(block.caps for block in dosed)
    ):
        raise UnreadableUsage("하루 최대가 어느 나이의 것인지 알 수 없음")
    # '1회 1정 성인(15세 이상) 1일 3회'처럼 나이가 1회량 뒤에 오면 나이를 놓치게 된다
    if any(block.ages for block in blocks if not block.doses):
        raise UnreadableUsage("1회량이 없는 나이")

    limits = []
    for block in dosed:
        age_from, age_to = _merge_ages(block.ages)
        if len(dosed) > 1 and not block.ages:
            raise UnreadableUsage("나이가 없는 용량")
        if age_to is not None and age_to < (age_from or 0):
            continue  # '3개월 이상~12개월 미만'처럼 만 나이로 나타낼 수 없는 나이. 저장하지 않으면 등록되지 않는다
        low, high, unit = _only(block.doses, "1회량이")
        if any(is_range != (low != high) for is_range in block.masses):
            raise UnreadableUsage("성분량과 개수의 범위가 맞지 않음")
        freq_min, freq_max = shared or _only(block.frequencies, "하루 횟수가")
        # 2/3포는 0.67로 저장된다. 0.67 × 3 = 2.01이 하루 최대 2.00을 넘지 않게 큰 쪽을 쓴다
        daily, source = max(high, Fraction(_to_decimal(high))) * freq_max, CALCULATED
        if block.caps:
            daily, cap_unit = _only(block.caps, "하루 최대가")
            source = UD_DOC
            if cap_unit != unit:
                raise UnreadableUsage("하루 최대의 단위가 1회량과 다름")
            if daily < high:
                raise UnreadableUsage("하루 최대가 1회량보다 적음")
        limits.append(DosageLimit(
            age_from, age_to, _to_decimal(low), _to_decimal(high), unit, freq_min, freq_max,
            _to_decimal(daily), unit, source, source_text,
        ))
    if not limits:
        raise UnreadableUsage("만 나이로 나타낼 수 없음")
    return _without_overlap(limits)


def _without_overlap(limits: list[DosageLimit]) -> tuple[DosageLimit, ...]:
    """나이가 겹치지 않게 한다. '3~12세'와 '12세 이상'은 12세를 뒤쪽에 넣는다. 그 밖에 겹치면 읽지 못한 것으로 한다."""
    adults = [limit for limit in limits if limit.age_from is None]
    numbered = sorted((limit for limit in limits if limit.age_from is not None), key=lambda limit: limit.age_from)
    if len(adults) > 1:
        raise UnreadableUsage("성인 용량이 여러 개")
    if adults and any(limit.age_to is None for limit in numbered):
        raise UnreadableUsage("성인과 나이가 겹침")
    result = []
    for index, limit in enumerate(numbered):
        if index + 1 < len(numbered):
            following = numbered[index + 1].age_from
            if limit.age_to is None or limit.age_to > following or limit.age_from >= following:
                raise UnreadableUsage("나이가 겹침")
            if limit.age_to == following:
                limit = DosageLimit(**(vars(limit) | {"age_to": following - 1}))
        result.append(limit)
    return tuple(adults + result[::-1])


def parse_usage(text: str | None) -> ParseResult:
    """용법 글을 나이별 범위로 나눈다. 확실히 읽지 못하면 limits는 비어 있고 reason에 이유가 있다."""
    if not text or not text.strip():
        return ParseResult(reason="용법 글이 없음")
    try:
        return ParseResult(limits=_to_limits(_read_tokens(normalize_usage(text)), text.strip()))
    except UnreadableUsage as exc:
        return ParseResult(reason=str(exc))
