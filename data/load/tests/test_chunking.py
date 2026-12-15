import pytest

from chunking import (
    SECTION_CAUTION,
    SECTION_INTERACTION,
    SECTION_SIDE_EFFECT,
    classify_nb_block,
    make_chunks,
    make_context_prefix,
    split_nb_by_section,
    split_text,
)


@pytest.mark.parametrize(
    "block,expected",
    [
        ("5. 상호작용\n와파린과 병용 시 출혈 위험", SECTION_INTERACTION),
        ("2. 이 약을 복용하는 동안 다음의 약을 복용하지 말 것.\n다른 해열진통제", SECTION_INTERACTION),
        ("3. 이상반응\n발진, 구역", SECTION_SIDE_EFFECT),
        ("부작용\n졸음", SECTION_SIDE_EFFECT),
        ("1. 경고\n매일 세잔 이상 술을 마시는 사람", SECTION_CAUTION),
        ("저장상의 주의사항\n어린이의 손이 닿지 않는 곳에 보관할 것", SECTION_CAUTION),
    ],
)
def test_classify_nb_block(block: str, expected: str) -> None:
    assert classify_nb_block(block) == expected


def test_classify_uses_only_title_line() -> None:
    # 본문에 '상호작용'이라는 말이 있어도 제목이 아니면 주의
    assert classify_nb_block("1. 경고\n다른 약과의 상호작용에 주의") == SECTION_CAUTION


def test_split_nb_by_section_keeps_order() -> None:
    text = "1. 경고\n가\n\n2. 상호작용\n나\n\n3. 일반적 주의\n다"
    assert split_nb_by_section(text) == {
        SECTION_CAUTION: ["1. 경고\n가", "3. 일반적 주의\n다"],
        SECTION_INTERACTION: ["2. 상호작용\n나"],
    }


def test_split_text_packs_blocks_under_limit() -> None:
    text = "가" * 40 + "\n\n" + "나" * 40 + "\n\n" + "다" * 40
    assert split_text(text, max_chars=90) == ["가" * 40 + "\n\n" + "나" * 40, "다" * 40]


def test_split_text_long_block_split_by_lines() -> None:
    block = "\n".join(["가" * 30, "나" * 30, "다" * 30])
    assert split_text(block, max_chars=70) == ["가" * 30 + "\n" + "나" * 30, "다" * 30]


def test_split_text_long_line_split_by_sentence() -> None:
    line = "첫 문장입니다. 둘째 문장입니다. 셋째 문장입니다."
    assert split_text(line, max_chars=20) == ["첫 문장입니다. 둘째 문장입니다.", "셋째 문장입니다."]


def test_split_text_no_piece_over_limit() -> None:
    text = "가" * 250   # 문장 끝이 없는 긴 줄은 글자 수로 자른다
    pieces = split_text(text, max_chars=100)
    assert [len(p) for p in pieces] == [100, 100, 50]
    assert "".join(pieces) == text


def test_make_chunks_index_per_section() -> None:
    chunks = make_chunks({"효능": ["가" * 60, "나" * 60], "용법": ["다"]}, max_chars=100)
    assert [(c.section, c.chunk_index) for c in chunks] == [("효능", 0), ("효능", 1), ("용법", 0)]


def test_make_chunks_packs_short_blocks_together() -> None:
    # 주의사항 블록이 여러 개여도 합쳐서 max_chars까지 한 조각에 담는다
    chunks = make_chunks({"주의": ["1. 경고\n가", "2. 일반적 주의\n나", "저장상의 주의사항\n다"]}, max_chars=100)
    assert [c.content for c in chunks] == ["1. 경고\n가\n\n2. 일반적 주의\n나\n\n저장상의 주의사항\n다"]


def test_make_chunks_skips_empty_text() -> None:
    assert make_chunks({"효능": ["", "   "]}) == []


@pytest.mark.parametrize(
    "ingredients,expected",
    [
        (["아세트아미노펜"], "[타이레놀정500밀리그람 · 아세트아미노펜 · 효능]"),
        ([], "[타이레놀정500밀리그람 · 효능]"),
        (["가", "나", "다", "라", "마"], "[타이레놀정500밀리그람 · 가, 나, 다 외 2개 · 효능]"),
    ],
)
def test_make_context_prefix(ingredients: list[str], expected: str) -> None:
    assert make_context_prefix("타이레놀정500밀리그람", ingredients, "효능") == expected
