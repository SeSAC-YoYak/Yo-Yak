"""품목명의 제형과 DUR 규칙의 제형을 맞춘다 (DRG-02 '제형별 규칙', SAF-01 연령·임부).

drug에 제형 칸이 없어 품목명으로 읽는다. 읽을 수 없으면 None이고, 이때 DRG-02는 최대량을 쓰지 않고
SAF-01은 경고한다.
"""

import re
from enum import StrEnum

from app.services.drug_strength import STRENGTH_PATTERN, strip_brackets


class DosageForm(StrEnum):
    TABLET = "TABLET"
    ER_TABLET = "ER_TABLET"
    CAPSULE = "CAPSULE"
    ER_CAPSULE = "ER_CAPSULE"
    ORAL_LIQUID = "ORAL_LIQUID"
    ORAL_POWDER = "ORAL_POWDER"
    ORAL_FILM = "ORAL_FILM"
    LOZENGE = "LOZENGE"
    GUM = "GUM"
    INJECTION = "INJECTION"
    EYE_DROP = "EYE_DROP"
    INHALER = "INHALER"
    SPRAY = "SPRAY"
    VAGINAL = "VAGINAL"
    TOPICAL = "TOPICAL"
    # DUR 용량주의에 규칙이 없는 제형 (패취·좌제 등)
    OTHER = "OTHER"


F = DosageForm
_EXTENDED = (
    r"서방|지속|오로스|엑스알|엑스엘|에스알(?=서방|정|캡슐|$)|씨알(?=서방|정|캡슐|$)|(?<!아)이알(?=서방|정|캡슐|$)"
    r"|(?<![A-Za-z])(?:XR|XL|SR|CR|ER|OROS)(?![A-Za-z])"
)
# 위에서부터 본다. '질정'·'구강붕해필름'이 '정'보다 먼저여야 한다
_NAME_RULES: tuple[tuple[str, DosageForm], ...] = (
    (r"점안|안약|안연고", F.EYE_DROP),
    (r"질정|질좌제|(?<![연경])질(?:연질|경질)?캡슐", F.VAGINAL),
    (
        r"패취|패치|플라스타|카타플라스마|첩부|좌제|좌약|관장|이식제|임플란트|점이|가글|치약|투석|관류",
        F.OTHER,
    ),
    (
        r"흡입|인헬러|터부헬러|디스커스|엘립타|레스피맷|브리즈헬러|에보할러|핸디헬러|네뷸",
        F.INHALER,
    ),
    # '유나잘탄정'·'나잘렌시럽'·'모아비액티브정'은 이름에만 들어 있다
    (
        r"스프레이|분무|나잘(?![가-힣]*(?:정|시럽|캡슐)$)|비액(?!티브)|에어로솔|에어로졸",
        F.SPRAY,
    ),
    (r"크림|연고|로션|겔$|젤$|젤리$|샴푸|외용|네일라카|도포", F.TOPICAL),
    (r"붕해필름|구강용해필름|필름$", F.ORAL_FILM),
    (r"트로키", F.LOZENGE),
    (r"껌$", F.GUM),
    # 리피오돌울트라액은 조영 주사제다
    (r"주사|프리필드|시린지|바이알|앰플|펜주|주$|주(?=[\d(])|리피오돌", F.INJECTION),
    (rf"(?:{_EXTENDED}).*(?:캡슐|캅셀)", F.ER_CAPSULE),
    (r"캡슐|캅셀|캎셀|캅슐", F.CAPSULE),
    (r"시럽|현탁액|엘릭서|내복액|경구액|내용액|드롭스|액$", F.ORAL_LIQUID),
    (rf"(?:{_EXTENDED}).*정|정.*(?:{_EXTENDED})", F.ER_TABLET),
    (r"정$", F.TABLET),
    (r"과립|세립|산$", F.ORAL_POWDER),
)
_COMPILED = tuple((re.compile(p, re.IGNORECASE), form) for p, form in _NAME_RULES)
# 닫히지 않은 괄호와 괄호 밖 수출명: '스로펜정(이부프로펜) 수출명:Korus Ibuprofen'
_EXTRA = re.compile(r"\s*(?:수출명|[(\[]).*$")
_TRAILING = re.compile(r"(?:/\s*(?:ml|밀리리터)|[\s\d.,/%·+\-])+$", re.IGNORECASE)

# 아세트아미노펜 규칙의 제형. DUR 품목정보는 같은 규칙을 '모든 제형'으로 적고 주사제에도 적용한다
_ALL_FORMS = "고형제/반고형제/액제"
# 규칙에 포괄 이름('정제')만 있으면 서방 제형도 그 안에 든다. '나정'처럼 좁은 이름이면 아니다
_GENERIC = {F.ER_TABLET: "정제", F.ER_CAPSULE: "캡슐"}


def _base_name(item_name: str) -> str:
    """함량과 괄호를 뗀 품목명. '디카맥스정500밀리그램(수출용)' → '디카맥스정'."""
    name = STRENGTH_PATTERN.sub("", _EXTRA.sub("", strip_brackets(item_name)))
    return _TRAILING.sub("", name)


def read_form(item_name: str) -> DosageForm | None:
    name = _base_name(item_name)
    return next((form for pattern, form in _COMPILED if pattern.search(name)), None)


def _atom_form(atom: str) -> DosageForm | None:
    """규칙 제형 하나('서방성필름코팅정')가 가리키는 제형."""
    extended = "서방" in atom
    for word, form in (
        ("질정", F.VAGINAL),
        ("질좌제", F.VAGINAL),
        ("점안", F.EYE_DROP),
        ("주사", F.INJECTION),
        ("수액", F.INJECTION),
        ("흡입", F.INHALER),
        ("분무", F.SPRAY),
        ("점비", F.SPRAY),
        ("에어로솔", F.SPRAY),
        ("구강붕해필름", F.ORAL_FILM),
        ("트로키", F.LOZENGE),
        ("로젠지", F.LOZENGE),
        ("껌", F.GUM),
        ("캡슐", F.ER_CAPSULE if extended else F.CAPSULE),
        ("피부", F.TOPICAL),
        ("연고", F.TOPICAL),
        ("크림", F.TOPICAL),
        ("겔", F.TOPICAL),
        ("샴푸", F.TOPICAL),
        ("시럽", F.ORAL_LIQUID),
        ("경구용", F.ORAL_LIQUID),
        ("엘릭서", F.ORAL_LIQUID),
        ("액제", F.ORAL_LIQUID),
        ("현탁액", F.ORAL_LIQUID),
        ("과립", F.ORAL_POWDER),
        ("산제", F.ORAL_POWDER),
        ("세립", F.ORAL_POWDER),
        ("정", F.ER_TABLET if extended else F.TABLET),
    ):
        if word in atom:
            return form
    return None


def covers_all_forms(form_name: str | None) -> bool:
    return not form_name or form_name == _ALL_FORMS


def names_form(form_name: str | None, form: DosageForm) -> bool:
    """규칙 제형 원문('정제/캡슐')에 이 제형이 적혀 있는지."""
    return any(
        _atom_form(atom.strip()) == form for atom in (form_name or "").split("/")
    )


def includes_form(form_name: str | None, form: DosageForm) -> bool:
    """이 제형이 적혀 있지는 않지만 포괄 이름에 드는지. 서방 제형 전용 규칙이 없을 때 쓴다."""
    generic = _GENERIC.get(form)
    return generic is not None and generic in (form_name or "").split("/")


# 품목명만으로 가를 수 없는 제형. DUR 품목정보의 제형과 비교해 정했다 (12/30)
_AMBIGUOUS = {
    # '도네페질정'은 질정이 아니다
    F.VAGINAL: {F.TABLET},
    # '~액'은 바르는 약일 수도 있다
    F.ORAL_LIQUID: {F.TOPICAL},
    # 구강붕해필름은 구강붕해정으로 올라 있다
    F.ORAL_FILM: {F.TABLET},
    # 프로보콜린산은 녹여서 들이마시는 검사약이다
    F.ORAL_POWDER: {F.INHALER},
}
# 이름이 '~액'이어도 먹는 약이나 현탁액인 것이 분명하다
_CLEAR_LIQUID = re.compile(r"시럽|현탁액|엘릭서|내복액|경구액|내용액|드롭스")


def _may_cover_plain_liquid(atoms: list[str]) -> bool:
    """이름이 '~액'뿐인 약은 코 분무제, 흡입 마취제, 관장제일 수도 있다.

    주사제·가글제는 보지 않는다. 귀약이나 바르는 약에 그 규칙의 경고가 붙는다
    """
    forms = [_atom_form(atom) for atom in atoms]
    # 다른 제형과 함께 적힌 분무·흡입은 보지 않는다 (이소바이드액)
    if all(form in (F.SPRAY, F.INHALER) for form in forms):
        return True
    return any(
        form is None and ("관장" in atom or "좌제" in atom)
        for form, atom in zip(forms, atoms, strict=True)
    )


def may_cover(form_name: str | None, item_name: str) -> bool:
    """규칙의 제형이 이 약일 수 있는지. 안전 확인용이라 확실히 다를 때만 False다."""
    if form_name is None or covers_all_forms(form_name):
        return True
    form = read_form(item_name)
    if form is None:
        return True
    atoms = [atom.strip() for atom in form_name.split("/") if atom.strip()]
    if form is F.OTHER:
        # 패취·좌제 등은 하나로 묶여 있어, 규칙에도 그런 제형이 있는지만 본다
        return any(_atom_form(atom) is None for atom in atoms)
    forms = {form} | _AMBIGUOUS.get(form, set())
    name = _base_name(item_name)
    if form is F.INHALER and "네뷸" in name:
        # 탄툼베르데네뷸라이저는 입안에 뿌리는 약이다
        forms.add(F.SPRAY)
    if any(names_form(form_name, f) or includes_form(form_name, f) for f in forms):
        return True
    return (
        form is F.ORAL_LIQUID
        and _CLEAR_LIQUID.search(name) is None
        and _may_cover_plain_liquid(atoms)
    )
