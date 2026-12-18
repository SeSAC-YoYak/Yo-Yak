"""doc_chunk.embedding 채우기 (하이브리드 검색 #15의 벡터 검색 대상).

data/load 폴더에서 실행 (load_doc_chunk.py를 먼저 실행해 조각이 있어야 함).
ai 패키지를 설치해 둬야 한다: 저장소 루트에서 pip install -e ./ai (OpenAI 키·모델은 ai/.env에서 읽는다)
    python embed_doc_chunk.py --dry-run      # 호출하지 않고 대상 조각 수·글자 수·묶음 수만 확인
    python embed_doc_chunk.py --seed-only    # 시연 시드 약 조각만
    python embed_doc_chunk.py                # embedding이 빈 조각 전체

- 임베딩할 글: context_prefix + 줄바꿈 + content (Contextual Retrieval, 12/15)
- 모델·차원은 ai/.env 설정값 (text-embedding-3-large, 1536, 12/14 결정). OpenAI 호출은 ai/app/clients 공통 모듈로만 한다
- 식약처 공공 문서라 개인정보가 없으므로 mask=False로 보낸다 (embed_texts 안내)
- embedding이 비어 있는 조각만 채운다. 묶음마다 커밋하므로 중간에 멈춰도 다시 실행하면 이어서 채운다
"""
import argparse
import asyncio
import logging
import time
from collections.abc import Sequence

import psycopg
from app.clients.openai_client import close_openai_client, embed_texts
from app.core.config import get_settings
from config import DATABASE_URL
from load_doc_chunk import load_seed_item_seqs

log = logging.getLogger(__name__)

# embed_texts 한도: 한 번에 2,048개, 합계 300,000토큰. 한글은 1글자가 1토큰을 넘기도 해서 글자 수로 넉넉히 자른다
MAX_BATCH_TEXTS = 256
MAX_BATCH_CHARS = 100_000
REQUEST_TIMEOUT = 60.0

SELECT_SQL = """
SELECT id, context_prefix || E'\\n' || content
FROM doc_chunk
WHERE embedding IS NULL AND (%(item_seqs)s::text[] IS NULL OR item_seq = ANY(%(item_seqs)s::text[]))
ORDER BY id
"""

UPDATE_SQL = "UPDATE doc_chunk SET embedding = %s::vector, embedding_model = %s WHERE id = %s"

Row = tuple[int, str]


def make_batches(rows: Sequence[Row]) -> list[list[Row]]:
    """글 개수와 글자 수 한도를 넘지 않게 순서대로 묶는다."""
    batches: list[list[Row]] = []
    current: list[Row] = []
    chars = 0
    for row in rows:
        length = len(row[1])
        if current and (len(current) >= MAX_BATCH_TEXTS or chars + length > MAX_BATCH_CHARS):
            batches.append(current)
            current, chars = [], 0
        current.append(row)
        chars += length
    if current:
        batches.append(current)
    return batches


def to_vector_literal(vector: Sequence[float]) -> str:
    """pgvector 입력 형식 '[0.1,0.2,...]'."""
    return "[" + ",".join(repr(value) for value in vector) + "]"


def fetch_rows(conn: psycopg.Connection, seed_only: bool) -> list[Row]:
    item_seqs = sorted(load_seed_item_seqs()) if seed_only else None
    return conn.execute(SELECT_SQL, {"item_seqs": item_seqs}).fetchall()


async def embed_batches(conn: psycopg.Connection, batches: list[list[Row]], model: str) -> None:
    """묶음마다 임베딩하고 바로 커밋한다. OpenAI 클라이언트가 이벤트 루프에 묶이므로 루프 하나에서 모두 처리한다."""
    started = time.monotonic()
    done = 0
    try:
        for number, batch in enumerate(batches, start=1):
            vectors = await embed_texts([text for _, text in batch], timeout=REQUEST_TIMEOUT, mask=False)
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(UPDATE_SQL, [
                    (to_vector_literal(vector), model, chunk_id)
                    for (chunk_id, _), vector in zip(batch, vectors, strict=True)
                ])
            done += len(batch)
            log.info("묶음 %d/%d 완료: 누적 %d개, %.0f초", number, len(batches), done, time.monotonic() - started)
    finally:
        await close_openai_client()


def embed(seed_only: bool, dry_run: bool) -> None:
    settings = get_settings()
    with psycopg.connect(DATABASE_URL) as conn:
        rows = fetch_rows(conn, seed_only)
        batches = make_batches(rows)
        total_chars = sum(len(text) for _, text in rows)
        log.info("임베딩 대상 %d개, %d자, 묶음 %d개 (모델 %s, %d차원)",
                 len(rows), total_chars, len(batches),
                 settings.openai_embedding_model, settings.openai_embedding_dimensions)
        if dry_run or not rows:
            return
        asyncio.run(embed_batches(conn, batches, settings.openai_embedding_model))


def main() -> None:
    parser = argparse.ArgumentParser(description="문서 조각(doc_chunk) 임베딩 채우기")
    parser.add_argument("--dry-run", action="store_true", help="OpenAI를 부르지 않고 대상 건수만 확인")
    parser.add_argument("--seed-only", action="store_true", help="시연 시드 약 조각만 임베딩")
    args = parser.parse_args()
    embed(args.seed_only, args.dry_run)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # HTTP 클라이언트가 요청 줄을 INFO로 남기므로 숨긴다 (openai SDK는 httpx2를 쓴다)
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    main()
