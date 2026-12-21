"""drug·drug_easy_info 문서 → doc_chunk (하이브리드 검색 #15의 검색 대상).

data/load 폴더에서 실행 (load_drug.py를 먼저 실행해 drug 문서 칸이 채워져 있어야 함):
    python load_doc_chunk.py            # 적재
    python load_doc_chunk.py --dry-run  # DB를 읽기만 하고 조각 건수·길이만 확인

적재 범위 (12/15 결정, 이슈 #15):
- e약은요 전체 → EASY
- 일반의약품 허가정보 → PERMIT_EE(효능) / PERMIT_UD(용법) / PERMIT_NB(주의·상호작용·부작용)
- 시드 약(seed_test_prereq.sql)은 전문의약품이어도 허가정보 포함 (시연 시나리오)
- 평가용 약봉투 처방약(mapping/tables/eval_envelope_drugs.csv)도 전문의약품이어도 허가정보 포함 (12/18, 평가 질문에 근거가 있어야 함)
- 허가가 끝난 약(유효기간만료·취하·폐업·취소)은 뺀다: drug.permit_status가 '정상'인 약만 (12/18)

조각·맥락 접두어·키워드 색인(content_tsv)을 넣고, embedding은 비워 둔다:
- 키워드 색인: ai/app/retrieval/tokenizer.py(Kiwi 형태소 분석)로 나눈 토큰을 to_tsvector('simple', ...)로 저장.
  검색어도 같은 모듈로 나눠야 하므로 ai 패키지의 모듈을 그대로 가져다 쓴다 (12/16). 토큰화에 4분 정도 걸린다
- 임베딩: embed_doc_chunk.py가 따로 채운다 (12/18)
한 트랜잭션에서 (품목, 원문 종류, 항목, 순번)을 기준으로 맞춰 넣는다 (12/18):
- 새 조각은 넣고, 이번에 만들어지지 않은 조각(조각 수가 줄어든 문서·빠진 약)은 지운다
- 접두어·본문이 그대로인 조각은 임베딩을 남기고, 바뀐 조각만 임베딩을 비운다
그래서 다시 적재한 뒤 embed_doc_chunk.py는 새로 생기거나 바뀐 조각만 임베딩한다.
"""
import argparse
import csv
import logging
import os
import re
import time
from collections import Counter
from collections.abc import Iterator

import psycopg

# 적재와 검색이 같은 토큰화를 쓰도록 ai 패키지의 모듈을 가져온다 (저장소 루트에서 pip install -e ./ai)
from app.retrieval.query_expansion import brand_token
from app.retrieval.tokenizer import USER_WORDS_SQL, KoreanTokenizer
from chunking import (
    SECTION_CAUTION,
    SECTION_EFFICACY,
    SECTION_INTERACTION,
    SECTION_SIDE_EFFECT,
    SECTION_USAGE,
    Chunk,
    make_chunks,
    make_context_prefix,
    split_nb_by_section,
)
from config import DATABASE_URL, MAPPING_DIR, ROOT_DIR

log = logging.getLogger(__name__)

ACTIVE_STATUS = "정상"   # 허가정보 CANCEL_NAME. 나머지(유효기간만료·취하·폐업·취소·행정(취소))는 뺀다
SEED_SQL = ROOT_DIR / "data" / "seed" / "seed_test_prereq.sql"
EVAL_DRUGS_CSV = MAPPING_DIR / "eval_envelope_drugs.csv"
# doc_chunk.embedding_model은 NOT NULL. 임베딩 전이라도 '이 모델로 임베딩할 조각'임을 적어 둔다 (ai/.env와 같은 값)
EMBEDDING_MODEL = os.environ.get("OPENAI_EMBEDDING_MODEL") or "text-embedding-3-large"

ChunkRow = tuple[str, str, str, int, str, str, str]


PERMIT_STATUS_SQL = "SELECT item_seq, permit_status FROM drug"


def load_permit_status(conn: psycopg.Connection) -> dict[str, str]:
    """품목기준코드 → 허가 상태(drug.permit_status = 허가정보 CANCEL_NAME, load_drug.py가 채움)."""
    return {item_seq: status or "" for item_seq, status in conn.execute(PERMIT_STATUS_SQL)}


def load_seed_item_seqs() -> set[str]:
    """시연 시드 약 품목기준코드. seed_test_prereq.sql의 drug INSERT 행에서 읽는다."""
    return set(re.findall(r"\('(\d{9})','[^']+','[^']+','(?:ETC|OTC)'", SEED_SQL.read_text(encoding="utf-8")))


def load_eval_item_seqs() -> set[str]:
    """평가용 약봉투 처방약 품목기준코드 (평가용 약봉투 처방약 목록 엑셀에서 옮김, 12/18)."""
    with EVAL_DRUGS_CSV.open(encoding="utf-8") as f:
        return {row["item_seq"] for row in csv.DictReader(f)}


def load_ingredients(conn: psycopg.Connection) -> dict[str, list[str]]:
    names: dict[str, list[str]] = {}
    for item_seq, name in conn.execute(
        "SELECT item_seq, ingredient_name FROM drug_ingredient ORDER BY item_seq, mtral_code"
    ):
        names.setdefault(item_seq, []).append(name)
    return names


def join_texts(*texts: str | None) -> list[str]:
    return [t for t in texts if t and t.strip()]


def iter_easy_docs(conn: psycopg.Connection) -> Iterator[tuple[str, str, dict[str, list[str]]]]:
    """e약은요 → (item_seq, item_name, 항목별 글). 보관법(deposit_method)은 SRC-01 항목에 없어 뺀다."""
    rows = conn.execute(
        """
        SELECT e.item_seq, d.item_name, e.efcy, e.use_method, e.atpn_warn, e.atpn, e.intrc, e.se
        FROM drug_easy_info e JOIN drug d USING (item_seq)
        ORDER BY e.item_seq
        """
    )
    for item_seq, item_name, efcy, use_method, atpn_warn, atpn, intrc, se in rows:
        yield item_seq, item_name, {
            SECTION_EFFICACY: join_texts(efcy),
            SECTION_USAGE: join_texts(use_method),
            SECTION_CAUTION: join_texts(atpn_warn, atpn),   # 경고 → 일반 주의 순서
            SECTION_INTERACTION: join_texts(intrc),
            SECTION_SIDE_EFFECT: join_texts(se),
        }


def iter_permit_docs(
    conn: psycopg.Connection, seed_seqs: set[str]
) -> Iterator[tuple[str, str, str, dict[str, list[str]]]]:
    """허가정보 → (item_seq, item_name, source_type, 항목별 글). 일반의약품 + 시드·평가용 약만."""
    rows = conn.execute(
        """
        SELECT item_seq, item_name, efficacy_doc, usage_doc, caution_doc
        FROM drug
        WHERE etc_otc = 'OTC' OR item_seq = ANY(%s)
        ORDER BY item_seq
        """,
        (sorted(seed_seqs),),
    )
    for item_seq, item_name, efficacy_doc, usage_doc, caution_doc in rows:
        yield item_seq, item_name, "PERMIT_EE", {SECTION_EFFICACY: join_texts(efficacy_doc)}
        yield item_seq, item_name, "PERMIT_UD", {SECTION_USAGE: join_texts(usage_doc)}
        if caution_doc:
            yield item_seq, item_name, "PERMIT_NB", split_nb_by_section(caution_doc)


def to_rows(
    item_seq: str, item_name: str, source_type: str, chunks: list[Chunk], ingredients: list[str]
) -> list[ChunkRow]:
    return [
        (
            item_seq,
            source_type,
            chunk.section,
            chunk.chunk_index,
            make_context_prefix(item_name, ingredients, chunk.section),
            chunk.content,
            EMBEDDING_MODEL,
        )
        for chunk in chunks
    ]


def build_rows(conn: psycopg.Connection) -> list[ChunkRow]:
    status = load_permit_status(conn)
    seed_seqs = load_seed_item_seqs() | load_eval_item_seqs()
    ingredients = load_ingredients(conn)
    skipped: Counter = Counter()

    def is_active(item_seq: str) -> bool:
        current = status.get(item_seq)
        if current == ACTIVE_STATUS:
            return True
        skipped[current or "허가 상태 없음"] += 1
        return False

    rows: list[ChunkRow] = []
    for item_seq, item_name, sections in iter_easy_docs(conn):
        if is_active(item_seq):
            rows += to_rows(item_seq, item_name, "EASY", make_chunks(sections), ingredients.get(item_seq, []))
    for item_seq, item_name, source_type, sections in iter_permit_docs(conn, seed_seqs):
        if is_active(item_seq):
            rows += to_rows(item_seq, item_name, source_type, make_chunks(sections), ingredients.get(item_seq, []))

    if skipped:
        # 같은 약이 EASY·EE·UD·NB 문서마다 한 번씩 세어진다 (품목 수가 아니라 문서 수)
        log.info("허가가 끝나 뺀 문서 수: %s", dict(skipped))
    return rows


def summarize(rows: list[ChunkRow]) -> None:
    by_source: Counter = Counter((r[1], r[2]) for r in rows)
    for (source_type, section), count in sorted(by_source.items()):
        log.info("%-9s %-4s %6d개", source_type, section, count)
    lengths = sorted(len(r[5]) for r in rows)
    if lengths:
        log.info(
            "조각 %d개, 약 %d개, 본문 평균 %d자 / 중앙 %d자 / 최대 %d자",
            len(rows), len({r[0] for r in rows}),
            sum(lengths) // len(lengths), lengths[len(lengths) // 2], lengths[-1],
        )


def tokenize_rows(conn: psycopg.Connection, rows: list[ChunkRow]) -> list[str]:
    """조각마다 접두어(약 이름·성분·항목) + 본문을 토큰화해 공백으로 이은 글을 만든다.

    접두어도 넣는 이유: '타이레놀 부작용'처럼 약 이름으로 찾는 검색어가 본문에 이름이 없는 조각도 찾게 하려고.
    브랜드 토큰('베아제')도 붙인다: Kiwi가 '베아제정'을 한 덩어리로 두는 제품이 있어서다.
    검색어 쪽은 QueryExpander.find_brands로 같은 브랜드를 찾는다.
    """
    item_names = dict(conn.execute("SELECT item_seq, item_name FROM drug").fetchall())
    user_words = [name for (name,) in conn.execute(USER_WORDS_SQL)]
    tokenizer = KoreanTokenizer(user_words)
    started = time.perf_counter()
    texts = [f"{r[4]}\n{r[5]}" for r in rows]
    tsv_texts = []
    for row, tokens in zip(rows, tokenizer.tokenize_documents(texts), strict=True):
        brand = brand_token(item_names[row[0]])
        tsv_texts.append(" ".join([*tokens, brand] if brand else tokens))
    log.info(
        "토큰화 %d개 (사용자 사전 %d개) %.0f초, 조각당 평균 토큰 %d개",
        len(tsv_texts), len(user_words), time.perf_counter() - started,
        sum(t.count(" ") + 1 for t in tsv_texts if t) // max(len(tsv_texts), 1),
    )
    return tsv_texts


# to_tsvector는 COPY 안에서 부를 수 없어 임시 테이블에 받은 뒤 옮긴다
STAGE_SQL = """
CREATE TEMP TABLE doc_chunk_stage (
    item_seq TEXT, source_type TEXT, section TEXT, chunk_index SMALLINT,
    context_prefix TEXT, content TEXT, embedding_model TEXT, tsv_text TEXT
) ON COMMIT DROP
"""
COPY_SQL = "COPY doc_chunk_stage FROM STDIN"
# 이번에 만들어지지 않은 조각을 지운다
DELETE_SQL = """
DELETE FROM doc_chunk d
WHERE NOT EXISTS (
    SELECT 1 FROM doc_chunk_stage s
    WHERE s.item_seq = d.item_seq AND s.source_type = d.source_type
      AND s.section = d.section AND s.chunk_index = d.chunk_index
)
"""
# 같은 키면 고쳐 쓰되, 임베딩할 글(접두어·본문)이 그대로면 임베딩을 남긴다
UPSERT_SQL = """
INSERT INTO doc_chunk (item_seq, source_type, section, chunk_index, context_prefix, content,
                       embedding_model, content_tsv)
SELECT item_seq, source_type, section, chunk_index, context_prefix, content,
       embedding_model, to_tsvector('simple', tsv_text)
FROM doc_chunk_stage
ON CONFLICT (item_seq, source_type, section, chunk_index) DO UPDATE SET
    context_prefix = EXCLUDED.context_prefix,
    content = EXCLUDED.content,
    content_tsv = EXCLUDED.content_tsv,
    embedding_model = EXCLUDED.embedding_model,
    embedding = CASE
        WHEN doc_chunk.context_prefix = EXCLUDED.context_prefix
         AND doc_chunk.content = EXCLUDED.content
         AND doc_chunk.embedding_model = EXCLUDED.embedding_model
        THEN doc_chunk.embedding
    END
-- 그대로인 행은 쓰지 않는다: 고쳐 쓰면 벡터가 HNSW 색인에 다시 들어가 6만 건에 수 분이 걸린다
WHERE doc_chunk.context_prefix IS DISTINCT FROM EXCLUDED.context_prefix
   OR doc_chunk.content IS DISTINCT FROM EXCLUDED.content
   OR doc_chunk.content_tsv IS DISTINCT FROM EXCLUDED.content_tsv
   OR doc_chunk.embedding_model IS DISTINCT FROM EXCLUDED.embedding_model
"""


def load(dry_run: bool) -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        rows = build_rows(conn)
        summarize(rows)
        if dry_run:
            return
        tsv_texts = tokenize_rows(conn, rows)
        with conn.transaction(), conn.cursor() as cur:
            cur.execute(STAGE_SQL)
            with cur.copy(COPY_SQL) as copy:
                for row, tsv_text in zip(rows, tsv_texts, strict=True):
                    copy.write_row((*row, tsv_text))
            cur.execute(DELETE_SQL)
            deleted = cur.rowcount
            cur.execute(UPSERT_SQL)
            cur.execute("SELECT count(*) FROM doc_chunk WHERE embedding IS NULL")
            (to_embed,) = cur.fetchone()
        log.info("doc_chunk %d개 적재, 옛 조각 %d개 삭제, 임베딩할 조각 %d개", len(rows), deleted, to_embed)


def main() -> None:
    parser = argparse.ArgumentParser(description="문서 조각(doc_chunk) 적재")
    parser.add_argument("--dry-run", action="store_true", help="DB에 쓰지 않고 조각 건수만 확인")
    args = parser.parse_args()
    load(args.dry_run)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
