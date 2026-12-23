import pytest

from app.retrieval.tokenizer import KoreanTokenizer


@pytest.fixture(scope="module")
def tokenizer() -> KoreanTokenizer:
    # Kiwi 모델을 읽는 데 시간이 걸려 파일 안에서 하나만 만든다
    return KoreanTokenizer(
        user_words=["산화마그네슘", "은행엽건조엑스", "아세트아미노펜"]
    )


def test_removes_particles(tokenizer: KoreanTokenizer) -> None:
    # 'simple' 분석기만 쓰면 '아세트아미노펜을' 한 덩어리가 되어 검색되지 않던 문제
    assert "아세트아미노펜" in tokenizer.tokenize_document(
        "아세트아미노펜을 복용하면 간손상이 생길 수 있습니다"
    )


def test_user_word_stays_whole(tokenizer: KoreanTokenizer) -> None:
    assert tokenizer.tokenize_query("산화마그네슘") == ["산화마그네슘"]


def test_document_adds_parts_of_user_word(tokenizer: KoreanTokenizer) -> None:
    tokens = tokenizer.tokenize_document("산화마그네슘을 복용하면")
    assert {"산화마그네슘", "산화", "마그네슘"} <= set(tokens)


def test_query_finds_part_of_user_word(tokenizer: KoreanTokenizer) -> None:
    query = set(tokenizer.tokenize_query("마그네슘"))
    assert query <= set(
        tokenizer.tokenize_document("이 약은 산화마그네슘이 들어 있습니다")
    )


def test_query_and_document_agree_on_user_word(tokenizer: KoreanTokenizer) -> None:
    # 사전 없이는 검색어 '은행엽건조/엑스', 문장 속 '은행엽/건조/엑스'로 다르게 쪼개지던 성분명
    query = set(tokenizer.tokenize_query("은행엽건조엑스"))
    assert query <= set(
        tokenizer.tokenize_document("은행엽건조엑스를 복용하면 출혈이 생길 수 있습니다")
    )


def test_drops_stopwords(tokenizer: KoreanTokenizer) -> None:
    tokens = tokenizer.tokenize_query("타이레놀 먹고 술 마셔도 되나요")
    assert "타이레놀" in tokens and "술" in tokens
    assert "먹" not in tokens and "되" not in tokens


def test_drops_list_numbers_but_keeps_amounts(tokenizer: KoreanTokenizer) -> None:
    tokens = tokenizer.tokenize_document("1. 1회 500 mg")
    assert "1" not in tokens
    assert "500" in tokens


def test_query_has_no_duplicates(tokenizer: KoreanTokenizer) -> None:
    assert tokenizer.tokenize_query("두통 두통") == ["두통"]


def test_batch_matches_single(tokenizer: KoreanTokenizer) -> None:
    texts = ["산화마그네슘을 복용하면", "타이레놀 먹고 술 마셔도 되나요"]
    assert list(tokenizer.tokenize_documents(texts)) == [
        tokenizer.tokenize_document(t) for t in texts
    ]


def test_empty_text(tokenizer: KoreanTokenizer) -> None:
    assert tokenizer.tokenize_query("") == []
    assert tokenizer.tokenize_document("") == []
