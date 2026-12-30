"""주의사항 글에서 음주 주의 문장을 고르는 규칙 (이슈 #164, 12/30 기준 결정).

뽑는 문장: 술을 피하라는 지시, 지나친 음주를 피하라는 지시, 매일 세 잔 이상 마시면 상의, 술을 마신 사람, 술과 함께일 때의 영향.
뽑지 않는 문장: 알코올 중독·간 질환 병명, 영향이 없거나 알 수 없다는 내용, 첨가제·소독·추출 용매.
문장은 원문을 그대로 자르기만 하고 고치지 않는다. 문장 중간에서 바뀐 줄만 띄어쓰기로 잇는다.
"""
import hashlib
import re
from dataclasses import dataclass

AVOID = "술을 피하라는 지시"
AVOID_HEAVY = "지나친 음주를 피하라는 지시"
DAILY = "매일 세 잔 이상 마시면 상의"
DRINKER = "술을 마신 사람"
EFFECT = "술과 함께일 때의 영향"
KINDS = (AVOID, AVOID_HEAVY, DAILY, DRINKER, EFFECT)

NOT_DRINKING = "첨가제·소독·추출 용매"
DISEASE = "중독·질환 병명"
NO_EFFECT = "영향이 없거나 알 수 없다는 내용"
SIDE_EFFECT = "부작용 이름"
TITLE = "아래 설명의 제목"
UNCLEAR = "음주 주의로 보기 어려움"

# DB에서 글을 거를 때 쓰는 낱말. '수술'까지 걸리지 않게 '술'은 조사나 띄어쓰기를 붙인다
SEARCH_WORDS = ("음주", "알코올", "알콜", "에탄올", "과음", "주류", "맥주", "소주", "와인", "포도주", "술을", "술과", "술이", "술은", "술에", " 술", "술취")

LINE_WORDS = ("음주", "알코올", "알콜", "에탄올", "과음", "포도주", "술", "주류", "맥주", "소주", "와인")

_WORD = (
    r"(?:(?<!다)음주|과음|알코올|알콜|에탄올|포도주|(?<![가-힣])(?:주류|맥주(?!효모)|소주|와인)"
    r"|(?<![가-힣])술(?=[을과이은에도의,()\s]|취|$))"
)
_TERM = re.compile(_WORD)
_ALCOHOL = r"(?:에틸\s*)?(?:알코올|알콜|에탄올)"

# 술이 아닌 알코올과 병명은 지우고 본다. 지운 뒤에도 술 이야기가 남으면 음주 주의일 수 있다
_NOT_DRINKING = re.compile(
    r"(?:벤질|벤질릭|세틸|세토|스테아릴|미리스틸|이소프로필|아이소프로필|라놀린|폴리비닐|페닐에틸|지방|다가)\s*(?:알코올|알콜)"
    rf"|(?:소독용?|무수|변성)\s*{_ALCOHOL}|{_ALCOHOL}\s*(?:솜|스왑|스펀지|스폰지|티슈|물티슈|거즈|면봉|패드|소독|탈수소\s*효소|주입)"
    rf"|\d+\s*(?:v/v)?\s*%?\s*{_ALCOHOL}\s*(?:연조|유동|건조)?\s*(?:엑스|추출)|{_ALCOHOL}\s*(?:연조|유동|건조)?\s*(?:엑스|추출)"
    r"|(?<![가-힣])술\s?[전후중](?![가-힣]{2})|(?:입|문합|절제|이식)\s술|술을\s*받은|무\s*(?:알코올|알콜)"
    rf"|{_ALCOHOL}\s*(?:의\s*)?함량|{_ALCOHOL}이?\s*자극할|{_ALCOHOL}에는?\s*잘\s*녹"
)
_DISEASE = re.compile(
    rf"(?:비\s*)?{_ALCOHOL}\s*(?:성|에 의한)?\s*(?:급성|만성)?\s*(?:지방|간|경화|췌장|심근|케톤|케토|치매|정신)[가-힣\s]{{0,8}}"
    rf"|{_ALCOHOL}(?:\s*(?:성|의|이나|또는|및|과|,|·|ㆍ|/)?\s*(?:약물|마약|물질|기타|니코틴|진정제)*\s*(?:의|에)?\s*(?:과)?)\s*(?:중독|남용|의존|오용|금단|사용\s*장애)[가-힣]{{0,4}}(?:\([^)]*\))?"
    rf"|(?:중독|남용|의존성?|금단)\s*(?:\([^)]*{_ALCOHOL}[^)]*\))"
)
_SIDE_EFFECT = re.compile(rf"{_ALCOHOL}\s*(?:에 대한\s*)?(?:불내성|내성\s*저하|과민|알레르기)|술\s*취한\s*(?:듯한|것\s*같은)?\s*(?:느낌|기분)")

_NO_EFFECT = re.compile(
    r"영향을?\s*(?:미치지|주지|받지|끼치지)\s*않|(?:변화|차이|영향|상호작용)[은는이가]?\s*(?:관찰되지|나타나지|없)"
    r"|(?:증가|증강|강화|상승|변화)(?:시키지|되지|하지)\s*않|(?:관찰|보고)되지\s*않|평가(?:\s*분석)?되지\s*않|효과[는가]\s*나타나지\s*않|안전하였다|(?:자료|데이터|정보)[은는이가]?\s*없|알려져\s*있지\s*않|연구(?:되지|가\s*없)|시험은?\s*(?:실시|수행)되지"
)
_BUT = re.compile(r"지만|[지하]나(?=[\s,(])|할지라도|바람직하지|그러나|하지만|으나|피해|피하|주의|삼가|하지\s*(?:마|말)|권장")
_SOLVENT = re.compile(r"소독|소득하|절단|혼합|희석|용해(?!도)|용제|세척|닦|바르(?!비)|도포|신경\s*(?:차단|파괴)|경화\s*요법|색전|증발|점적|침전")
_CONTAINS = re.compile(rf"(?:이\s*약|본\s*제|첨가제|이\s*제품|1회|㎖|ml|%).{{0,60}}{_WORD}.{{0,30}}(?:함유|포함(?:되|하고\s*있|한다)|첨가|들어\s*있)|(?:본\s*제제|이\s*약)의\s*{_WORD}|(?:맥주|와인|포도주).{{0,30}}(?:해당|같다)", re.IGNORECASE)
_CONTAINING_DRINK = re.compile(r"(?:함유|포함|들어).{0,12}(?:음료|식품|음식|약물|제품|제제|의약품).{0,30}(?:피|금|삼가|지\s*(?:마|말|않)|병용|함께)")
# 술이 병의 여러 원인 중 하나로만 나오거나, 증상을 술에 빗댄 문장
_NOT_ABOUT_DRUG = re.compile(r"다인성|다인자|병인|다른\s*원인.{0,60}제외|나타난\s*것과\s*유사한\s*금단|위험\s*인자[들]?을\s*가지고\s*있었")
_DAILY = re.compile(rf"(?:매일|정기적|(?:세|3)\s*잔\s*이상).{{0,30}}{_WORD}|{_WORD}.{{0,20}}(?:매일|정기적|(?:세|3)\s*잔\s*이상)")
_HEAVY = re.compile(r"과량|과다|과도|과음|다량|많은\s*양|상당량|지나친|폭음")
_DRINKER = re.compile(
    rf"{_WORD}(?:성\s*음료)?[을를]?\s*(?:과다|과량|상습적?으?로?|습관적?으?로?|많이|자주)?\s*"
    r"(?:복용|섭취|투여|상용|상습|마시|마신|음용)(?:\s*받)?[가-힣]*\s*(?:사람|환자|자(?![가-힣])|경우|중인)"
    rf"|{_WORD}\s*(?:복용|섭취|상용|상습)?\s*(?:자(?![가-힣])|환자|습관)|술\s*취한|{_WORD}[을를]?\s*(?:상당량|다량)|{_WORD}[을를]?\s*(?:과다|과량)\s*(?:섭취|복용)하(?:거나|는)"
)
_AVOID = re.compile(
    rf"{_WORD}.{{0,70}}(?:피하|피해|피한|피할|삼가|금하|금한|금해|금지|금기|지\s*(?:마|말|않는다|않도록|않아야)|해서는\s*안|하여서는\s*안|안\s*된다|아니\s*된다|않도록|마십시오"
    r"|말아야|중단한다|중단하|중지|자제|제한|(?:권장|권고|추천)(?:되|하)지|바람직하지|재고|경고해야|위험에\s*대해\s*조언)|금주"
)
_EFFECT = re.compile(
    r"증강|증가|증대|상승|강화|심화|심해|초래|저하|악화|감소|유발|발생|나타[날나난났낸]|일으[킬킨켜키]|마시면|상호작용|상가|병용|함께|동시|상의|상담|주의|위험|신중|영향|억제|반응|알려야|알려\s*주|알린다|고려해야"
)
_PREDICATE = re.compile(r"(?:다|오|요|것|음|함)[.\s)\]]*$")
_POISONED_LIST = re.compile(rf"{_WORD}.{{0,100}}(?:중독|남용|의존)[가-힣]{{0,3}}\s*(?:환자|자|병력|상태|$)")

# 글머리의 단계. 숫자가 작을수록 위 단계다
_MARKERS = tuple(re.compile(p) for p in (
    r"\d{1,2}\s*\.(?!\d)", r"[가-하]\s*\.", r"\d{1,2}\s*\)", r"[가-하]\s*\)", r"[(（]\s*\d{1,2}\s*[)）]", r"[(（]\s*[가-하]\s*[)）]", r"[①-⑳]", r"[-•·∙○※*]",
))
_MARKER = re.compile(r"^\s*(?:" + "|".join(p.pattern for p in _MARKERS) + r")\s*")
_SENTENCE_END = re.compile(r"(?<=[다요오음함것])\.(?:\s+(?=\S)|(?=[가-힣A-Z(①-⑳]))")

# 문장 중간에서 바뀐 줄을 찾는 기준 (12/30 정상 허가 약에서 술이 나오는 줄 확인). 잘린 첫 줄은 37자 이상이었고, 그보다 긴 목록 항목과 제목은 아래 낱말로 거른다
_WRAPPED_LENGTH = 37
_CONTINUED_LENGTH = 30   # 앞줄과 이미 이어진 줄은 글머리가 빠져 조금 짧다
_LINE_CLOSED = re.compile(r"(?:[.:：;)\]】>|]|환자|사람|(?<![가-힣])자|질환|장애|증상|병|제|약물|투여|경우|상호작용|저하|저혈압|출혈|예방|사망)$")
_NEW_ITEM = re.compile(r"[^가-힣A-Za-z(]|[^\s:：]{1,8}(?:\s[^\s:：]{1,8}){0,2}\s*(?:[:：]|-\s)")   # 번호·기호로 시작하거나 '드물게:'처럼 이름표로 시작
_TABLE = re.compile(r"\s[|/]\s")

_NO_CONTENT = re.compile(r"^(?:\s|[.\-])*$|^\s*(?:없음|해당\s*없음)\s*\.?\s*$|^\s*<삭제>|^\s*★[^\n]*신설\s*또는\s*추가할\s*것\.?\s*$")


@dataclass(frozen=True)
class Found:
    sentence: str   # 원문 그대로
    heading: str    # 문장이 놓인 위 제목들. '알코올을 복용한 사람'처럼 문장만으로 뜻을 알 수 없을 때 본다
    kind: str | None
    reason: str     # 뽑지 않은 이유. 뽑았으면 빈 글자
    is_joined: bool = False   # 줄이 바뀐 곳을 이은 문장이 든 줄에서 나왔으면 True


def has_content(text: str | None) -> bool:
    """'없음', '<삭제>', '~항에 다음 사항을 신설할 것'만 적힌 글은 주의사항을 확인한 것으로 보지 않는다."""
    return bool(text) and not _NO_CONTENT.search(text)


def split_sentences(line: str) -> list[str]:
    """한 줄을 문장으로 나눈다. 괄호 안에서 끝난 문장은 자르지 않는다."""
    sentences, start = [], 0
    for end in _SENTENCE_END.finditer(line):
        body = _MARKER.sub("", line[start:end.start()])
        if body.count("(") > body.count(")"):
            continue
        sentences.append(line[start:end.start() + 1].strip())
        start = end.end()
    sentences.append(line[start:].strip())
    return [s for s in sentences if s]


def _level(line: str) -> int:
    return next((i for i, marker in enumerate(_MARKERS) if marker.match(line)), len(_MARKERS))


def find_heading(lines: list[str], index: int) -> str:
    """index번째 줄보다 위 단계인 제목들을 '큰 제목 > 작은 제목'으로 잇는다."""
    level, parents = _level(lines[index]), []
    for line in reversed(lines[:index]):
        if level == 0:
            break
        if (above := _level(line)) < level:
            parents.append(line if len(line) <= 120 else line[:120] + "…")
            level = above
    return " > ".join(reversed(parents))


def _is_title(lines: list[str], index: int) -> bool:
    """'10) 알코올 섭취' 다음 줄에 설명이 이어지면 제목이다. 설명 문장은 따로 뽑힌다."""
    if len(lines[index]) > 30 or not is_fragment(lines[index]) or index + 1 == len(lines):
        return False
    return _level(lines[index]) < _level(lines[index + 1]) and bool(_TERM.search(lines[index + 1]))


def is_fragment(sentence: str) -> bool:
    """'6) 음주 환자'처럼 서술어 없이 끝난 목록 항목."""
    return not _PREDICATE.search(sentence)


def classify(sentence: str, heading: str = "") -> tuple[str | None, str]:
    """(뽑을 종류, 뽑지 않는 이유). 둘 중 하나만 채운다."""
    text = _NOT_DRINKING.sub(" ", sentence)
    if not _TERM.search(text):
        return None, NOT_DRINKING
    text = _SIDE_EFFECT.sub(" ", text)
    if not _TERM.search(text):
        return None, SIDE_EFFECT
    text = _DISEASE.sub(" ", text)
    if not _TERM.search(text):
        return None, DISEASE
    if _NO_EFFECT.search(text) and not _BUT.search(text):
        return None, NO_EFFECT
    if _DAILY.search(text):
        return DAILY, ""
    if _CONTAINS.search(text) and not _CONTAINING_DRINK.search(text):
        return None, NOT_DRINKING
    if _SOLVENT.search(text) and not re.search(r"음주|음료|마시|섭취|복용", text):
        return None, NOT_DRINKING
    if _NOT_ABOUT_DRUG.search(text):
        return None, UNCLEAR
    if _DRINKER.search(text):
        return DRINKER, ""
    if _AVOID.search(text):
        return (AVOID_HEAVY if _HEAVY.search(text) else AVOID), ""
    if is_fragment(sentence) and re.search(r"행위를\s*하지\s*말", heading):
        return AVOID, ""
    if _POISONED_LIST.search(text) and not re.search(r"병용|함께|증강", text):
        return None, DISEASE
    if is_fragment(sentence) and re.search(r"환자|사람|투여하지|복용하지|신중", heading) and not re.search(r"이상반응|부작용", heading):
        return DRINKER, ""
    if _EFFECT.search(text) or (is_fragment(sentence) and re.search(r"상호작용|병용|함께", heading)):
        return EFFECT, ""
    return None, UNCLEAR


def _is_wrapped(line: str, next_line: str, is_continued: bool = False) -> bool:
    """문장 중간에서 줄이 바뀌어 다음 줄로 이어지면 True. 목록 항목, 제목, 표는 잇지 않는다."""
    if len(line) < (_CONTINUED_LENGTH if is_continued else _WRAPPED_LENGTH) or not is_fragment(line):
        return False
    if _LINE_CLOSED.search(line) and not next_line.startswith("반드시"):   # '복용해야 할 경우 ⏎ 반드시 의사와 상의'
        return False
    if _TABLE.search(line) or _TABLE.search(next_line):
        return False
    return _level(next_line) == len(_MARKERS) and not _NEW_ITEM.match(next_line)


def join_wrapped_lines(text: str) -> list[tuple[int, str, bool]]:
    """(빈 줄을 뺀 첫 줄 번호, 이은 글, 이었는지). 빈 줄을 사이에 둔 줄은 잇지 않는다."""
    joined, index, previous = [], 0, ""
    for line in (line.strip() for line in text.split("\n")):
        if line:
            if previous and _is_wrapped(previous, line, joined[-1][2]):
                start, body, _ = joined[-1]
                joined[-1] = (start, f"{body} {line}", True)
            else:
                joined.append((index, line, False))
            index += 1
        previous = line
    return joined


def find_sentences(text: str | None) -> list[Found]:
    """글에서 술 관련 낱말이 든 문장을 모두 찾아 나눈다. 뽑지 않은 문장도 이유와 함께 돌려준다."""
    if not text or not any(word in text for word in SEARCH_WORDS):
        return []
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    found: dict[str, Found] = {}
    for i, line, is_joined in join_wrapped_lines(text):
        if not any(word in line for word in LINE_WORDS) or not _TERM.search(line):
            continue
        heading = find_heading(lines, i)
        for sentence in split_sentences(line):
            if _TERM.search(sentence):
                kind, reason = classify(sentence, heading)
                if not is_joined and _is_title(lines, i):
                    kind, reason = None, TITLE
                found.setdefault(sentence_id(sentence, heading), Found(sentence, heading, kind, reason, is_joined))
    return list(found.values())


def _key(text: str) -> str:
    return re.sub(r"[\s.,ㆍ·․∙]", "", _MARKER.sub("", text))


def sentence_id(sentence: str, heading: str = "") -> str:
    """글머리 번호·띄어쓰기·가운뎃점만 다른 문장은 같은 문장으로 본다. 목록 항목은 제목에 따라 뜻이 달라 제목까지 본다."""
    key = _key(sentence)
    if is_fragment(sentence):
        key += "|" + "|".join(_key(part) for part in heading.split(" > "))
    return hashlib.sha256(key.encode()).hexdigest()[:12]
