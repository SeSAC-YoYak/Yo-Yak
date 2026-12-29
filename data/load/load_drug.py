"""data/raw의 허가정보·e약은요를 drug → drug_easy_info → drug_ingredient 순서로 적재.
허가정보 문서 XML(효능효과·용법용량·사용상의주의사항)은 글로 풀어 drug의 *_doc 칸에 넣는다 (permit_doc.py).

data/load 폴더에서 실행 (DB가 떠 있어야 함):
    python load_drug.py            # 적재
    python load_drug.py --dry-run  # DB 없이 행 만들기와 건수만 확인
여러 번 실행해도 결과가 같음 (ON CONFLICT DO UPDATE).
"""
import argparse
import json
import logging
import re
from collections import Counter
from collections.abc import Iterator
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

import psycopg

from api_client import extract_items
from config import DATABASE_URL, RAW_DIR
from normalize import normalize_drug_name
from per_amount import read_per_amount
from permit_doc import doc_xml_to_text

log = logging.getLogger(__name__)

BATCH_SIZE = 1000                                      # 한 번에 DB로 보낼 행 수
ETC_OTC_MAP = {"전문의약품": "ETC", "일반의약품": "OTC"}  # drug.etc_otc CHECK 제약 값
MAX_AMOUNT = Decimal("1e10")                           # drug_ingredient.amount NUMERIC(14,4) 한도
# 함량 원본(QNT): 숫자 하나(천 단위 쉼표 허용) + 괄호 설명(선택). 예: '1,000', '250(역가)', '5 (5밀리그램)'
AMOUNT_PATTERN = re.compile(r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)\s*(?:\([^()]*\))?")


def iter_items(folder: str) -> Iterator[dict]:
    """raw 폴더의 페이지 파일을 순서대로 읽어 품목을 하나씩 돌려준다."""
    paths = sorted((RAW_DIR / folder).glob("page_*.json"))
    if not paths:
        raise FileNotFoundError(f"{folder}에 받은 파일이 없습니다. fetch를 먼저 실행하세요")
    for path in paths:
        yield from extract_items(json.loads(path.read_text(encoding="utf-8")))


def clean_text(value: object) -> str | None:
    """nbsp·앞뒤 공백을 정리하고, 빈 값은 None으로."""
    if value is None:
        return None
    text = str(value).replace("\xa0", " ").strip()
    return text or None


def to_decimal(value: object) -> Decimal | None:
    """함량 문자열 → Decimal. 숫자 하나로 정할 수 없거나 너무 크면 None.

    '250(역가)', '20(티몰롤로서 25)'처럼 숫자 하나 뒤에 괄호 설명이 붙은 값은 앞 숫자를 쓴다.
    '20 이상', '740~7400', '250, 500, 1000', '적량'은 숫자 하나로 정할 수 없어 None.
    쉼표는 '1,000'처럼 천 단위일 때만 지운다. '1,2'를 12로 읽지 않는다 (#67).
    """
    text = clean_text(value)
    if text is None:
        return None
    match = AMOUNT_PATTERN.fullmatch(text)
    if match is None:
        return None
    try:
        amount = Decimal(match["number"].replace(",", ""))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and abs(amount) < MAX_AMOUNT else None


def to_date(value: object) -> date | None:
    """e약은요 updateDe('2024-05-09') → date."""
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None
     

# 허가정보 문서 XML 칸 → drug 칸 (효능효과 / 용법용량 / 사용상의주의사항)
DOC_FIELDS = (("EE_DOC_DATA", "efficacy_doc"), ("UD_DOC_DATA", "usage_doc"), ("NB_DOC_DATA", "caution_doc"))


def build_docs(item: dict, broken: Counter) -> list[str | None]:
    """품목 하나의 문서 XML 3개를 글로 바꾼다. XML이 깨진 문서는 None으로 두고 건수를 센다."""
    docs = []
    for xml_field, column in DOC_FIELDS:
        try:
            docs.append(doc_xml_to_text(item.get(xml_field)))
        except ET.ParseError:
            broken[column] += 1
            docs.append(None)
    return docs


def build_drug_rows() -> list[tuple]:
    rows: dict[str, tuple] = {}
    skipped: Counter = Counter()
    broken_docs: Counter = Counter()
    for item in iter_items("permit_detail"):
        item_seq = clean_text(item.get("ITEM_SEQ"))
        item_name = clean_text(item.get("ITEM_NAME"))
        etc_otc = ETC_OTC_MAP.get(item.get("ETC_OTC_CODE"))
        if not item_seq or not item_name:
            skipped["필수값 없음"] += 1
            continue
        if etc_otc is None:
            skipped[f"전문/일반 값 {item.get('ETC_OTC_CODE')!r}"] += 1
            continue
        rows[item_seq] = (
            item_seq,
            item_name,
            normalize_drug_name(item_name),
            clean_text(item.get("ENTP_NAME")),
            etc_otc,
            clean_text(item.get("ATC_CODE")),
            clean_text(item.get("EDI_CODE")),    # 🚨 최대 139자 > VARCHAR(100) (아래 결정 필요)
            clean_text(item.get("MATERIAL_NAME")),
            *build_docs(item, broken_docs),
            clean_text(item.get("CANCEL_NAME")),
        )
    if skipped:
        log.warning("drug 건너뜀: %s", dict(skipped))
    if broken_docs:
        log.warning("문서 XML 깨짐 (칸은 비워 둠): %s", dict(broken_docs))
    return list(rows.values())


DRUG_SQL = """
INSERT INTO drug (item_seq, item_name, item_name_norm, entp_name, etc_otc, atc_code, edi_code, material_name,
                  efficacy_doc, usage_doc, caution_doc, permit_status)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (item_seq) DO UPDATE SET
    item_name = EXCLUDED.item_name,
    item_name_norm = EXCLUDED.item_name_norm,
    entp_name = EXCLUDED.entp_name,
    etc_otc = EXCLUDED.etc_otc,
    atc_code = EXCLUDED.atc_code,
    edi_code = EXCLUDED.edi_code,
    material_name = EXCLUDED.material_name,
    efficacy_doc = EXCLUDED.efficacy_doc,
    usage_doc = EXCLUDED.usage_doc,
    caution_doc = EXCLUDED.caution_doc,
    permit_status = EXCLUDED.permit_status,
    loaded_at = now()
"""


def upsert(conn: psycopg.Connection, sql: str, rows: list[tuple]) -> None:
    with conn.cursor() as cur:
        for start in range(0, len(rows), BATCH_SIZE):
            cur.executemany(sql, rows[start:start + BATCH_SIZE])
    conn.commit()
    
    
EASY_SQL = """
INSERT INTO drug_easy_info (item_seq, efcy, use_method, atpn_warn, atpn, intrc, se, deposit_method, update_de)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (item_seq) DO UPDATE SET
    efcy = EXCLUDED.efcy, use_method = EXCLUDED.use_method,
    atpn_warn = EXCLUDED.atpn_warn, atpn = EXCLUDED.atpn, intrc = EXCLUDED.intrc,
    se = EXCLUDED.se, deposit_method = EXCLUDED.deposit_method, update_de = EXCLUDED.update_de
"""


def build_easy_rows(drug_seqs: set[str]) -> list[tuple]:
    rows: dict[str, tuple] = {}
    skipped: dict[str, list[str]] = {"drug에 없음": [], "효능·사용법 없음": []}
    for item in iter_items("easy_drug"):
        item_seq = clean_text(item.get("itemSeq"))
        efcy = clean_text(item.get("efcyQesitm"))
        use_method = clean_text(item.get("useMethodQesitm"))
        if item_seq not in drug_seqs:
            skipped["drug에 없음"].append(item_seq)
            continue
        if not efcy or not use_method:
            skipped["효능·사용법 없음"].append(item_seq)
            continue
        rows[item_seq] = (
            item_seq, efcy, use_method,
            clean_text(item.get("atpnWarnQesitm")),
            clean_text(item.get("atpnQesitm")),
            clean_text(item.get("intrcQesitm")),
            clean_text(item.get("seQesitm")),
            clean_text(item.get("depositMethodQesitm")),
            to_date(item.get("updateDe")),
        )
    for reason, seqs in skipped.items():
        if seqs:
            log.warning("drug_easy_info 건너뜀(%s) %d건: %s", reason, len(seqs), seqs[:20])
    return list(rows.values())

INGREDIENT_SQL = """
INSERT INTO drug_ingredient (item_seq, mtral_code, ingredient_name, amount, unit, per_amount, per_unit)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (item_seq, mtral_code) DO UPDATE SET
    ingredient_name = EXCLUDED.ingredient_name,
    amount = EXCLUDED.amount,
    unit = EXCLUDED.unit,
    per_amount = EXCLUDED.per_amount,
    per_unit = EXCLUDED.per_unit
"""


def read_per_amounts(drug_rows: list[tuple]) -> dict[str, tuple[Decimal, str]]:
    """품목기준코드 → 함량의 기준 분량. 읽지 못한 약은 없다."""
    found = {row[0]: read_per_amount(row[7]) for row in drug_rows}   # row[7]은 material_name (DRUG_SQL 순서)
    return {item_seq: per for item_seq, per in found.items() if per is not None}


def build_ingredient_rows(drug_seqs: set[str], per_amounts: dict[str, tuple[Decimal, str]] | None = None) -> list[tuple]:
    """기준 분량은 함량 하나가 총량 하나에 짝지어질 때만 넣는다. 아니면 NULL.

    총량 묶음(TAMT_SEQ)이 여러 개인 약, 같은 성분이 여러 행이라 첫 행 함량만 쓴 성분(이층정 등)은
    함량이 전체 양이 아닐 수 있다.
    """
    per_amounts = per_amounts or {}
    rows: dict[tuple[str, str], tuple] = {}
    total_groups: dict[str, set[str | None]] = {}
    repeated: set[tuple[str, str]] = set()
    skipped: Counter = Counter()
    for item in iter_items("permit_ingredient"):
        item_seq = clean_text(item.get("ITEM_SEQ"))
        mtral_code = clean_text(item.get("MTRAL_CODE"))
        name = clean_text(item.get("MTRAL_NM"))
        if item_seq not in drug_seqs:
            skipped["drug에 없음"] += 1
            continue
        if not mtral_code or not name:
            skipped["성분 코드·이름 없음"] += 1
            continue
        total_groups.setdefault(item_seq, set()).add(clean_text(item.get("TAMT_SEQ")))
        key = (item_seq, mtral_code)
        amount = to_decimal(item.get("QNT"))
        if key in rows:   # 같은 약에 같은 성분이 또 나옴 (이층정·키트 등)
            skipped["같은 약·성분 중복"] += 1
            repeated.add(key)
            # 첫 행을 쓰되, 첫 행에 함량이 없고 이 행에 있으면 이 행으로 바꾼다 (#67)
            if rows[key][3] is not None or amount is None:
                continue
        rows[key] = (
            item_seq, mtral_code, name, amount,
            (clean_text(item.get("INGD_UNIT_CD")) or "")[:20] or None,
        )
    if skipped:
        log.warning("drug_ingredient 건너뜀: %s", dict(skipped))
    result = []
    for key, row in rows.items():
        is_clear = len(total_groups[key[0]]) == 1 and key not in repeated
        result.append((*row, *(per_amounts.get(key[0], (None, None)) if is_clear else (None, None))))
    log.info("drug_ingredient 기준 분량 있음 %d / %d행", sum(row[5] is not None for row in result), len(result))
    return result


def dry_run() -> None:
    """DB 없이 행 만들기만 해서 건수와 건너뛴 이유를 확인한다."""
    drug_rows = build_drug_rows()
    log.info("drug %d건", len(drug_rows))
    long_edi = [r[0] for r in drug_rows if r[6] and len(r[6]) > 100]
    log.info("EDI_CODE 100자 초과 %d건", len(long_edi))
    for offset, (_, column) in enumerate(DOC_FIELDS, start=8):   # 문서 칸은 행의 9~11번째
        texts = [r[offset] for r in drug_rows if r[offset]]
        log.info("%s %d건, 평균 %d자", column, len(texts), sum(map(len, texts)) // max(1, len(texts)))
    drug_seqs = {r[0] for r in drug_rows}
    log.info("drug_easy_info %d건", len(build_easy_rows(drug_seqs)))
    if any((RAW_DIR / "permit_ingredient").glob("page_*.json")):
        log.info("drug_ingredient %d건", len(build_ingredient_rows(drug_seqs, read_per_amounts(drug_rows))))


def load() -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        drug_rows = build_drug_rows()
        upsert(conn, DRUG_SQL, drug_rows)
        log.info("drug %d건 적재", len(drug_rows))

        # 이전 실행·시드 행까지 포함해 FK 판단
        drug_seqs = {row[0] for row in conn.execute("SELECT item_seq FROM drug")}

        easy_rows = build_easy_rows(drug_seqs)
        upsert(conn, EASY_SQL, easy_rows)
        log.info("drug_easy_info %d건 적재", len(easy_rows))

        ingredient_rows = build_ingredient_rows(drug_seqs, read_per_amounts(drug_rows))
        upsert(conn, INGREDIENT_SQL, ingredient_rows)
        log.info("drug_ingredient %d건 적재", len(ingredient_rows))


def main() -> None:
    parser = argparse.ArgumentParser(description="의약품 데이터 적재")
    parser.add_argument("--dry-run", action="store_true", help="DB 없이 건수만 확인")
    args = parser.parse_args()
    dry_run() if args.dry_run else load()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()