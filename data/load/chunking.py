"""문서 글 → 검색용 문서 조각(doc_chunk). DB·OpenAI와 상관없는 순수 함수만 둔다.

- 항목(section)은 SRC-01 filters.sections 값: 효능 / 용법 / 주의 / 상호작용 / 부작용
- 허가정보 주의사항(NB)은 ARTICLE 블록 제목으로 상호작용·부작용을 따로 떼어 낸다
- 조각은 CHUNK_MAX_CHARS 이하로, 블록(빈 줄) → 줄 → 문장 경계 순서로 자른다
"""
import re
from dataclasses import dataclass

# 1차 값. 검색 실험(RAGAS)을 보고 조정한다. 한국어 1,000자 ≈ 임베딩 토큰 1,000개 안팎
CHUNK_MAX_CHARS = 1000
MAX_PREFIX_INGREDIENTS = 3

SECTION_EFFICACY = "효능"
SECTION_USAGE = "용법"
SECTION_CAUTION = "주의"
SECTION_INTERACTION = "상호작용"
SECTION_SIDE_EFFECT = "부작용"

# NB 블록 첫 줄(ARTICLE 제목)로 항목을 고른다. 위에서부터 먼저 맞는 것
# 예: "5. 상호작용", "이 약을 복용하는 동안 다음의 약을 복용하지 말 것.", "3. 이상반응"
NB_TITLE_RULES = (
    (re.compile(r"상호\s*작용|다음의\s*약을\s*복용하지\s*말\s*것"), SECTION_INTERACTION),
    (re.compile(r"이상\s*반응|부작용"), SECTION_SIDE_EFFECT),
)
TITLE_MAX_CHARS = 120   # 이보다 긴 첫 줄은 제목이 아니라 본문으로 본다
SENTENCE_END = re.compile(r"(?<=[.!?。])\s+|(?<=다\.)")


@dataclass(frozen=True)
class Chunk:
    section: str
    chunk_index: int
    content: str


def classify_nb_block(block: str) -> str:
    """주의사항 블록 하나의 항목. 첫 줄이 상호작용·이상반응 제목이면 그 항목, 아니면 주의."""
    title = block.split("\n", 1)[0]
    if len(title) <= TITLE_MAX_CHARS:
        for pattern, section in NB_TITLE_RULES:
            if pattern.search(title):
                return section
    return SECTION_CAUTION


def split_nb_by_section(text: str) -> dict[str, list[str]]:
    """주의사항 글을 블록(빈 줄 구분)으로 나눠 항목별로 모은다. 블록 순서는 유지."""
    sections: dict[str, list[str]] = {}
    for block in text.split("\n\n"):
        if block.strip():
            sections.setdefault(classify_nb_block(block), []).append(block.strip())
    return sections


def _hard_split(text: str, max_chars: int) -> list[str]:
    """줄 하나가 너무 길 때: 문장 끝에서 자르고, 문장도 길면 글자 수로 자른다."""
    pieces: list[str] = []
    current = ""
    for sentence in (s.strip() for s in SENTENCE_END.split(text)):
        if not sentence:
            continue
        while len(sentence) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:max_chars])
            sentence = sentence[max_chars:]
        candidate = f"{current} {sentence}" if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            current = sentence
    if current:
        pieces.append(current)
    return pieces


def _pack(units: list[str], sep: str, max_chars: int) -> list[str]:
    """조각을 max_chars 안에서 sep로 이어 붙인다. 하나가 넘치면 그대로 둔다 (부르는 쪽에서 미리 쪼갬)."""
    packed: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}{sep}{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                packed.append(current)
            current = unit
    if current:
        packed.append(current)
    return packed


def split_text(text: str, max_chars: int = CHUNK_MAX_CHARS) -> list[str]:
    """글 하나를 max_chars 이하 조각으로. 블록(빈 줄) 경계를 가장 먼저 지킨다."""
    units: list[str] = []
    for block in (b.strip() for b in text.split("\n\n")):
        if not block:
            continue
        if len(block) <= max_chars:
            units.append(block)
            continue
        lines: list[str] = []
        for line in (ln.strip() for ln in block.split("\n")):
            if line:
                lines.extend(_hard_split(line, max_chars) if len(line) > max_chars else [line])
        units.extend(_pack(lines, "\n", max_chars))
    return _pack(units, "\n\n", max_chars)


def make_chunks(sections: dict[str, list[str]], max_chars: int = CHUNK_MAX_CHARS) -> list[Chunk]:
    """항목별 글 목록 → 조각. chunk_index는 (약, 원문 종류, 항목) 안에서 0부터."""
    chunks: list[Chunk] = []
    for section, texts in sections.items():
        # 같은 항목의 글·블록은 빈 줄로 이어 붙인 뒤 자른다 → 짧은 블록끼리 한 조각에 모인다
        pieces = split_text("\n\n".join(t.strip() for t in texts if t and t.strip()), max_chars)
        chunks.extend(Chunk(section, index, piece) for index, piece in enumerate(pieces))
    return chunks


def make_context_prefix(item_name: str, ingredients: list[str], section: str) -> str:
    """맥락 접두어: [약 이름 · 성분 · 항목]. LLM 맥락 생성(Contextual Retrieval)은 1/4 작업."""
    parts = [item_name]
    if ingredients:
        shown = ", ".join(ingredients[:MAX_PREFIX_INGREDIENTS])
        rest = len(ingredients) - MAX_PREFIX_INGREDIENTS
        parts.append(f"{shown} 외 {rest}개" if rest > 0 else shown)
    parts.append(section)
    return f"[{' · '.join(parts)}]"
