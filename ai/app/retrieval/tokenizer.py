"""한국어 키워드 검색용 토큰화 (Kiwi 형태소 분석).

doc_chunk.content_tsv 적재(data/load/load_doc_chunk.py)와 검색어 토큰화가 이 모듈 하나를 같이 쓴다.
두 쪽의 토큰화가 조금이라도 다르면 같은 단어가 서로 다른 토큰이 되어 키워드 검색이 실패한다.
사용자 사전(성분명)도 같은 SQL(USER_WORDS_SQL)로 읽어야 한다.

토큰을 공백으로 이은 글을 PostgreSQL to_tsvector('simple', ...)에 넣는다.
'simple'은 띄어쓰기로만 나누므로, 형태소 분석은 여기서 끝내 둔다.
"""

from collections.abc import Iterable, Iterator

from kiwipiepy import Kiwi, Token

# 남길 품사: 일반·고유명사, 동사·형용사 어간, 어근, 외국어, 한자, 숫자. 조사·어미·부사 등은 버린다.
KEEP_TAGS = ("NNG", "NNP", "VV", "VA", "XR", "SL", "SH", "SN")

# 불용어: 조각 표본 5,368개 중 13~56%에 나오는 단어 (12/16 측정). 검색어에 있어도 구별력이 없다.
# ts_rank_cd는 BM25의 IDF(흔한 단어 감점)가 없어서 직접 빼야 한다.
STOPWORDS = frozenset(
    {
        "약",
        "복용",
        "경우",
        "의사",
        "약사",
        "상의",
        "사용",
        "투여",
        "환자",
        "다음",
        "후",
        "전",
        "사항",
        "동안",
        "기타",
        "포함",
        "보고",
        "사람",
        "가능",
        "있",
        "없",
        "하",
        "되",
        "같",
        "의하",
        "대하",
        "나타나",
        "나",
        # 검색어에 자주 붙는 말
        "먹",
        "괜찮",
        "알리",
        "어떻",
        "궁금",
    }
)

# 사용자 사전: 띄어쓰기 없는 한글 성분명 (2글자 이상). 등록하지 않으면 같은 성분명도
# 앞뒤 글자에 따라 다르게 쪼개진다 (기본 76.6% → 사전 등록 100% 일치, 12/16 시험).
USER_WORDS_SQL = """
SELECT DISTINCT ingredient_name
FROM drug_ingredient
WHERE ingredient_name ~ '^[가-힣]+$' AND length(ingredient_name) >= 2
ORDER BY ingredient_name
"""


class KoreanTokenizer:
    """검색어·문서 토큰화. 만들 때 Kiwi 모델을 읽으므로(약 1초) 한 번 만들어 재사용한다."""

    def __init__(self, user_words: Iterable[str] = ()) -> None:
        self._kiwi = Kiwi()
        self._base = Kiwi()  # 사전 없는 분석기: 사전 단어를 다시 쪼갤 때만 쓴다
        self._user_words = frozenset(user_words)
        for word in self._user_words:
            self._kiwi.add_user_word(word, "NNP", 0)
        self._parts_cache: dict[str, list[str]] = {}

    def is_user_word(self, token: str) -> bool:
        """성분명 사전에 등록한 단어인가 (키워드 검색의 핵심어 판단에 쓴다)."""
        return token in self._user_words

    def tokenize_query(self, text: str) -> list[str]:
        """검색어 토큰. 중복은 한 번만 남긴다 (순서 유지)."""
        return list(dict.fromkeys(self._keep(self._kiwi.tokenize(text))))

    def tokenize_document(self, text: str) -> list[str]:
        return self._with_parts(self._keep(self._kiwi.tokenize(text)))

    def tokenize_documents(self, texts: list[str]) -> Iterator[list[str]]:
        """문서 여러 개를 한 번에 분석한다 (하나씩 부르는 것보다 빠름)."""
        for tokens in self._kiwi.tokenize(texts):
            yield self._with_parts(self._keep(tokens))

    def _keep(self, tokens: Iterable[Token]) -> list[str]:
        kept: list[str] = []
        for token in tokens:
            if not token.tag.startswith(KEEP_TAGS):
                continue
            if token.tag == "SN" and len(token.form) == 1:  # 목록 번호 1. 2. 3.
                continue
            # Kiwi 내장 사전의 복합명사는 '산화 마그네슘'처럼 공백이 든 토큰 하나로 나온다
            kept.extend(word for word in token.form.split() if word not in STOPWORDS)
        return kept

    def _with_parts(self, tokens: list[str]) -> list[str]:
        """문서 쪽에만: 사전 단어 뒤에 쪼갠 조각을 덧붙인다.

        '산화마그네슘'만 색인하면 '마그네슘'으로 검색했을 때 못 찾는다.
        검색어 쪽은 덧붙이지 않는다: 검색어 '산화마그네슘'은 문서의 '산화마그네슘'과 맞으면 된다.
        """
        result: list[str] = []
        for token in tokens:
            result.append(token)
            if token in self._user_words:
                result.extend(self._parts(token))
        return result

    def _parts(self, word: str) -> list[str]:
        if word not in self._parts_cache:
            parts = self._keep(self._base.tokenize(word))
            self._parts_cache[word] = [] if parts == [word] else parts
        return self._parts_cache[word]
