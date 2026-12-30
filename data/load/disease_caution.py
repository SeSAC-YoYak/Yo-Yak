"""주의사항 글에서 질환·수유 주의 문장을 고르는 규칙 (이슈 #184).

뽑는 문장: 질환이 있거나 수유 중인 사람에게 먹지 말라거나, 상의·주의·감량·관찰하라는 내용.
뽑지 않는 문장: 부작용으로 생기는 질환, 약이 치료하는 질환, 함께 먹는 약 이름, 지시가 없는 설명.
문장을 자르고 줄을 잇는 방법은 음주 주의(alcohol_caution.py)와 같다. 원문은 고치지 않는다.
"""
import html
import re
from dataclasses import dataclass

from alcohol_caution import (
    find_heading,
    is_fragment,
    join_wrapped_lines,
    sentence_id,
    split_sentences,
)

AVOID = "먹지 말 것"
CONSULT = "의사와 상의"   # 신중히 투여, 감량, 관찰, '권장되지 않는다'도 여기에 넣는다

SIDE_EFFECT = "부작용·과량·시험 설명"
NOT_PATIENT = "그 질환이 있는 사람 이야기가 아님"
NO_ORDER = "지시가 없는 설명"

LACTATION = "LACTATION"

_S = r"\s*"
_HEPATIC = r"(?<![가-힣])(?:중증|경증|중등증|활동성|급성|만성|알코올성|알콜성)?간"
_RENAL = r"(?<![가-힣])(?:중증|경증|중등증|진행된|말기|만성|급성)?신"
_BROKEN = r"(?:장애|부전|손상|이상|저하|감소|질환)"
# seed_common.sql의 질환 코드 16개. 앞 글자까지 봐서 '정신질환'의 신질환, '전신장애'의 신장애, '기관지경련'을 거른다
_TERMS = {
    "HYPERTENSION": r"(?<!폐)(?<!폐동맥)(?<!폐동맥\s)(?<!문맥)(?<!안)고혈압(?!성\s*(?:위기|뇌증))|혈압이\s*높은",
    "DIABETES": r"당뇨(?!병?성\s*(?:말초\s*)?(?:신경|망막))",
    "DYSLIPIDEMIA": r"고지혈|이상지질|고지단백|고콜레스테롤|고트리글리세라이드",
    "HEART_DISEASE": (
        rf"심{_S}부전|심부전|심{_S}질환|심{_S}장애|심{_S}기능|심장{_S}(?:애|질환|병|기능|혈관|판막|장애)|심혈관|심근|심막|협심증|부정맥|서맥|방실{_S}(?:차단|블록)|동기능{_S}부전"
        rf"|관상?동맥{_S}(?:심?{_S}질환|부전|증후군|경화)|관상혈관|대동맥판|승모판|허혈\s*심장|순환기계?{_S}(?:기능|질환|장애)|QT{_S}(?:간격)?{_S}연장"
    ),
    "CEREBROVASCULAR": r"뇌혈관|뇌졸중|뇌경색|뇌출혈|두개\s*내\s*출혈|일과성\s*(?:뇌)?\s*허혈",
    "KIDNEY_DISEASE": (
        rf"{_RENAL}{_S}(?:장{_S})?(?:기능{_S})?(?:이|의)?{_S}{_BROKEN}|{_RENAL}장애|간{_S}[·ㆍ,/]{_S}신{_S}장애|(?<![가-힣])콩팥{_S}(?:기능)?{_S}{_BROKEN}"
        r"|신증후군|신결석|신장\s*결석|사구체\s*여과율|크레아티닌\s*청소율|(?:혈액|복막|신장)\s*투석|투석을|투석\s*환자"
    ),
    "LIVER_DISEASE": rf"{_HEPATIC}{_S}(?:장{_S})?(?:기능{_S})?(?:이|의)?{_S}{_BROKEN}|{_HEPATIC}장애|간{_S}[·ㆍ,/]{_S}신{_S}장애|{_HEPATIC}{_S}(?:경변|경화|염(?!{_S}C{_S}프로테아제))|간{_S}기능이\s*약한",
    "GASTRITIS_ULCER": r"(?<!장)위염|(?:소화성|위장관|위|십이지장)\s*궤양|궤양성\s*(?:위장관\s*)?질환|소화관\s*궤양",
    "ASTHMA": r"천식",
    "THYROID_DISEASE": r"(?<!부)갑상(?:선|샘)",
    "GLAUCOMA": r"녹내장|안(?:내|구\s*내)?압\s*상승",
    "BPH": r"전립(?:선|샘)\s*비대",
    "GOUT": r"통풍",
    "BLOOD_DISORDER": (
        r"혈액\s*(?:이상|질환|장애|응고\s*(?:장애|이상))|출혈\s*(?:경향|성\s*(?:소인|질환))|혈우병|혈소판\s*감소|(?<![가-힣])응고\s*(?:장애|이상)|빈혈|백혈구\s*감소|과립구\s*감소"
        r"|메트헤모글로빈혈증|탈수소\s*효소\s*\(?(?:G6PD)?\)?\s*결핍"
    ),
    "EPILEPSY": r"뇌전증|간질(?!환(?!자)|성|\s*질환)|(?<![가-힣])경련성\s*(?:질환|장애)|(?<![가-힣])(?:경련|발작)(?:\s*(?:또는|이나)\s*\S+)?\s*(?:환자|병력|의\s*(?:병력|위험|가능성)|발생\s*가능성|\s*가능성)",
    "OSTEOPOROSIS": r"골다공증(?!성)",
    LACTATION: r"(?<!산)수유(?:부|\s*중|\s*여성|를|하는|\s*기간)|모유|유즙",
}
TERMS = {code: re.compile(pattern) for code, pattern in _TERMS.items()}

# 질환 이름이 든 약 이름과 수치. 지우고 본다
_DRUG = re.compile(
    r"항\s*(?:고혈압|당뇨병?|부정맥|뇌전증|간질|경련|천식|통풍|협심증|갑상선|갑상샘|녹내장)\s*(?:약물|약제|약|제)[가-힣]{0,2}"
    r"|(?:고혈압|당뇨병?|부정맥|뇌전증|간질|천식|통풍|협심증|갑상선|갑상샘|녹내장|고지혈증|심부전|심장|빈혈|전립선비대증?|골다공증)\s*(?:의\s*)?(?:치료\s*(?:약물|약|제)|용\s*(?:약|제)|약물|약(?![가-힣]{2})|제제)"
    r"|메트헤모글로빈혈증\s*유발|QT\s*(?:간격)?\s*연장을\s*(?:유발|일으)\S*\s*(?:수\s*있는\s*|것으로\s*알려진\s*)?(?:약|제제)\S*"
)
_SEIZURE = re.compile(r"간질(?!환)|경련|발작|페니토인|뇌전증")
_REFERENCE = re.compile(r"[(（\[‘'’][^()（）\[\]]{0,60}(?:참조|참고)[^()（）\[\]]{0,6}[)）\]’']|\d+\.\s*임부\s*및\s*수유부에\s*대한\s*투여")
_GLOSS = re.compile(r"\(([^()]{1,10})\)(?=[가-힣])")   # '신장(콩팥)장애'처럼 낱말 사이에 든 풀이
_PAREN = re.compile(r"[(\[]([^()\[\]]*(?:\([^()]*\)[^()\[\]]*)*)[)\]]")
_EXPLAINS = re.compile(r"다[.\s]*$|수\s*있|때문|유발|보고|필요")   # 질환자를 더 자세히 적은 괄호가 아니라 이유를 설명한 괄호

_SKIP_SECTION = re.compile(r"즉각\s*중지|과[량랑]\s*투여|전문가를\s*위한|임상\s*시험\s*(?:정보|결과)|약리|독성\s*시험|취급상|보관")
_SIDE_EFFECT_SECTION = re.compile(r"이상\s*반응|부작용")
_AVOID_SECTION = re.compile(r"(?:환자|사람|경우|분).{0,20}(?:투여|복용|사용)(?:\([^)]*\))?\s*하지\s*(?:말|마)|다음.{0,15}금기|투여\s*금기")
_CONSULT_SECTION = re.compile(r"(?:환자|사람|경우|분).{0,30}신중|(?:복용|사용|투여)(?:\(사용\))?\s*(?:하기\s*)?전에.{0,40}상의|다음과\s*같은.{0,40}환자에")

_PATIENT = re.compile(r"환자|사람|병력|경험자|기왕력|여성|수유부|수유\s*중|수유하는|(?:이|가)\s*있는|인\s*경우|있을\s*경우|있던|수반")
_AVOID_ORDER = re.compile(
    r"(?:투여|투약|복용|사용)\S{0,4}\s*(?:하지\s*(?:말|마|않(?!는\s*것이))|(?:해서|하여서)는\s*(?:안|아니)|금지|금한다)|(?:투여|복용|사용)를\s*(?:금|피(?!하는\s*것이))|금기|병용\s*투여하지\s*않|투여해서는\s*안|수유를\s*(?:중단|피|하지|해서는\s*안)"
)
_CONSULT_ORDER = re.compile(
    r"신중|주의|상의|상담|감량|용량.{0,20}(?:조절|조정|감소|감량)|투여량.{0,12}(?:조절|조정|감소|감량|줄)|투여\s*간격|소량|낮은\s*용량|모니터링|관찰|검사를?|고려|권장\S{0,3}\s*(?:하지|되지|않)|바람직|악화|중단|중지|지시가\s*없는|피해야|필요하다|필요한\s*(?:상황|경우)에(?:서)?만|유의하(?:도록|여야)|투여(?:되어|하여|해)야"
    r"|위험.{0,15}(?:증가|높)(?!(?:은|된|한)\s*환자)|가능성.{0,6}(?:증가|높)|나타나기\s*쉽|(?:유발|초래)할\s*수|일으킬\s*(?:수|가능성|우려)|치명적|안전성.{0,12}확립되"
)
_NO_ADJUSTMENT = re.compile(r"용량\s*(?:조절|조정)\S{0,2}\s*(?:필요|요구)(?:하|되)지\s*않\S*")
_MAX_DOSE = re.compile(r"초과하여\s*(?:투여|투약|복용|사용)")   # '2정을 초과하여 투약하지 않는다'는 금지가 아니라 용량 제한이다
_WITHOUT = re.compile(r"\S{0,2}\s*(?:(?:병력|기왕력)\S?\s*)?(?:유무|없)")
_ENDS_WITH_AVOID = re.compile(r"(?:복용|사용|투여)\s*하지\s*(?:마십시오|말\s*것|마세요)[.\s]*$")
_CHOOSE_ONE = re.compile(r"중단.{0,40}(?:결정|정)(?:하|해)")   # '수유를 중단할지 투여를 중단할지 결정한다'는 금지가 아니다
_NOT_PATIENT = re.compile(r"(?:발생|발병)할\s*위험|제외되|참여\s*대상|대상으로\s*(?:한|실시)")
_ELDERLY = re.compile(r"^\W*(?:\d+\)\s*)?(?:일반적으로\s*)?고령(?:자|의?\s*환자)")
_SYMPTOM = re.compile(r"나타나|나타날|발생|발현|의심|징후|증상|증후")   # '간손상 징후가 나타나는 환자'는 약을 먹고 생긴 경우다
_NO_PREDICATE = re.compile(r"(?:다\.?|으며|하며|하고|지만|므로|면)(?:\s|$)")
_NOTED_PATIENT = re.compile(r"\s*(?:\([^)]*\)\s*)?(?:(?:이|가)\s*있는\s*)?환자|\s*(?:의|또는\s*그)?\s*(?:병력|기왕력)")


@dataclass(frozen=True)
class Found:
    sentence: str      # 원문 그대로
    heading: str       # 문장이 놓인 위 제목들. '2) 수유부'처럼 문장만으로 뜻을 알 수 없을 때 본다
    code: str          # 질환 코드 또는 LACTATION
    word: str          # 걸린 낱말
    kind: str | None   # AVOID, CONSULT. 뽑지 않았으면 None
    reason: str        # 뽑지 않은 이유. 뽑았으면 빈 글자
    is_joined: bool = False


def _clean(sentence: str) -> str:
    sentence = html.unescape(sentence).replace("\xa0", " ")   # 원문에 &nbsp;가 글자로 남은 약이 있다
    if _SEIZURE.search(sentence):
        sentence = sentence.replace("간질환자", "간질 환자")   # 뇌전증 문장의 '간질환자'는 간 질환자가 아니다
    text = _DRUG.sub(" 약 ", _REFERENCE.sub(" ", sentence))
    return _GLOSS.sub(lambda m: m.group(0) if any(t.search(m.group(1)) for t in TERMS.values()) else "", text)


def _without_reasons(text: str) -> str:
    """'환자(심근경색을 일으킬 수 있다)'에서 괄호를 지운다. 그 질환이 있는 사람이 아니라 생길 수 있는 질환이다."""
    text = _PAREN.sub(lambda m: " " if _EXPLAINS.search(m.group(1)) else m.group(0), text)
    # 닫는 괄호 없이 문장이 나뉜 항목: '1) 신부전 환자(용량을 줄인다. ...'
    opened = text.rfind("(")
    return text[:opened] if opened > 0 and ")" not in text[opened:] and _EXPLAINS.search(text[opened:]) else text


def _order_after(text: str, position: int) -> str | None:
    """질환 뒤에 처음 나오는 지시. '중증이면 투여하지 않고 경증이면 주의한다'처럼 질환마다 다를 수 있다."""
    text = _NO_ADJUSTMENT.sub(lambda m: " " * len(m.group()), text)
    avoid, consult = _AVOID_ORDER.search(text, position), _CONSULT_ORDER.search(text, position)
    if avoid and (not consult or avoid.start() <= consult.start() or not _is_order_end(text, consult.end(), avoid.start())):
        return CONSULT if _MAX_DOSE.search(text) else AVOID
    return CONSULT if consult else None


def _is_order_end(text: str, start: int, end: int) -> bool:
    """앞 지시가 끝나고 다른 지시가 시작되면 True."""
    return bool(re.search(r"(?:하고|하며|거나|한다|,)\s", text[start:end]))


def _is_patient(text: str, code: str, end: int) -> bool:
    """질환 이름 뒤에 그 질환이 있는 사람이 나오면 True. '고혈압, 심부전, 뇌혈관질환을 가진 환자'처럼 늘어놓은 것도 찾는다."""
    if code == LACTATION or re.match(r"\s*징후가\s*있는\s*환자", text[end:]):
        return True
    patient = _PATIENT.search(text, end, end + 120)
    return bool(patient) and not (_SYMPTOM.search(text, end, patient.start()) or _NO_PREDICATE.search(text, end, patient.start()))


def _section_kind(heading: str) -> str | None:
    for part in reversed(html.unescape(heading).replace("\xa0", " ").split(" > ")):
        if _AVOID_SECTION.search(part):
            return AVOID
        if _CONSULT_SECTION.search(part):
            return CONSULT
    return None


def classify(sentence: str, heading: str, code: str) -> tuple[str | None, str, str]:
    """(걸린 낱말, 구분, 뽑지 않는 이유). 질환 이야기가 아니면 낱말이 None이다."""
    text = _clean(sentence)
    if not (match := TERMS[code].search(text)):
        return None, "", ""
    word = " ".join(match.group().split())
    is_side_effect = bool(_SIDE_EFFECT_SECTION.search(heading))
    if _SKIP_SECTION.search(heading) or (is_side_effect and is_fragment(sentence)):
        return word, "", SIDE_EFFECT

    section = _section_kind(heading)
    # '1) 녹내장 환자: 이 약은 ~'은 쌍점 앞이 목록 항목이다
    head = re.split(r"\s*[:：]\s*", text, maxsplit=1)[0]
    is_item = is_fragment(sentence) or (head != text and bool(_PATIENT.search(head))) or bool(re.search(r"환자\s*(?:[(\[]|\.\s)", text))
    if section and is_item:
        item = _without_reasons(text if is_fragment(sentence) or head == text else head)
        if TERMS[code].search(item):
            return word, AVOID if section == AVOID or re.search(r"금기이", text) else CONSULT, ""
        return word, "", NOT_PATIENT

    # e약은요는 한 문장에 질환을 늘어놓고 끝에서 한 번 지시한다
    listed = re.search(r"(?:환자|사람|경험자|여성|수유부|소아|고령자\S*)[은는,].{0,80}(?:복용|사용|투여)\s*하지\s*(?:마십시오|말\s*것|마세요)|하기\s*전에.+상의", text)
    if listed and _ENDS_WITH_AVOID.search(text):
        return word, AVOID, ""
    if listed:
        return word, _order_after(text, match.start()) or "", ""
    if is_fragment(sentence) and re.search(r"(?:환자|사람|병력)\s*(?:\([^)]*\))?\s*$", text):
        # 위 제목이 '다음과 같은 환자'인데 다른 말로 적힌 목록
        return word, CONSULT, ""

    text = _without_reasons(text)
    if code == LACTATION and _CHOOSE_ONE.search(text):
        return word, CONSULT, ""
    if code != LACTATION and _NOT_PATIENT.search(text):
        return word, "", NOT_PATIENT
    is_described = False
    for m in TERMS[code].finditer(text):
        if _WITHOUT.match(text, m.end()):
            continue
        if re.search(r"기존의?\s*$", text[:m.start()]) or "상호작용" not in heading and re.match(r"\S{0,3}(?:을|를)\s*악화", text[m.end():]):
            return word, CONSULT, ""
        # '고령자는 신기능이 저하되어 있으므로'는 고령자 이야기다
        if not _is_patient(text, code, m.end()) or (_ELDERLY.search(text) and not _NOTED_PATIENT.match(text, m.end())):
            continue
        is_described = True
        if "지시가 없는 한" in text:
            return word, CONSULT, ""
        kind = _order_after(text, 0 if code == LACTATION else m.start())
        # 부작용 항목에서는 '환자에게 투여할 때 주의한다'고 분명히 적은 문장만 뽑는다
        if kind and not (is_side_effect and not re.search(r"주의|신중|투여하지|금기", text)):
            return word, kind, ""
    return word, "", SIDE_EFFECT if is_side_effect else NO_ORDER if is_described else NOT_PATIENT


def find_cautions(text: str | None) -> list[Found]:
    """글에서 질환·수유 낱말이 든 문장을 (문장, 질환)마다 하나씩 돌려준다. 뽑지 않은 것도 이유와 함께 돌려준다."""
    if not text:
        return []
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    found: dict[tuple[str, str], Found] = {}
    for i, line, is_joined in join_wrapped_lines(text):
        if not any(term.search(line) for term in TERMS.values()) and "(" not in line:
            continue
        heading = None
        for sentence in split_sentences(line):
            for code, term in TERMS.items():
                if not term.search(_clean(sentence)):
                    continue
                if heading is None:
                    heading = find_heading(lines, i)
                word, kind, reason = classify(sentence, heading, code)
                if word:
                    found.setdefault((sentence_id(sentence, heading), code), Found(sentence, heading, code, word, kind or None, reason, is_joined))
    return list(found.values())
