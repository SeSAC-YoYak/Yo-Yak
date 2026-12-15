-- 의약품 적재 결과 확인 
-- 실행: psql -d yoyak -f data/load/verify.sql
--       (docker) docker exec -i yoyak-postgres psql -U yoyak -d yoyak < data/load/verify.sql
-- 기대값은 2026-12-14 수집분 dry-run 기준. 공공데이터가 갱신되면 조금씩 달라질 수 있다.
-- 결과의 ok 칸이 모두 true면 통과.

\echo '== 1. 테이블 건수 =='
-- drug: 허가정보 상세 42,670건 전체
-- drug_easy_info: e약은요 4,755행 → itemSeq 중복 16건 제거 4,739 → 효능·사용법 빈 3건 제외 4,736
-- drug_ingredient: 주성분 API 125,189행 중 drug에 없는 품목 31,915행·같은 약·성분 중복 5,239행·코드 없음 66행 제외 → 87,969
SELECT 'drug' AS table_name, count(*) AS cnt, count(*) BETWEEN 42000 AND 43500 AS ok FROM drug
UNION ALL
SELECT 'drug_easy_info', count(*), count(*) BETWEEN 4700 AND 4760 FROM drug_easy_info
UNION ALL
SELECT 'drug_ingredient', count(*), count(*) BETWEEN 85000 AND 91000 FROM drug_ingredient;

\echo '== 2. 전문/일반 비율 (검증 문서 12/2: 전문 31,928 / 일반 10,762) =='
SELECT etc_otc, count(*) AS cnt, round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct
FROM drug
GROUP BY etc_otc
ORDER BY etc_otc;

\echo '== 3. 필수 칸 =='
-- item_name_norm은 정규화 결과라 비어 있으면 안 된다 (pg_trgm 검색 대상)
SELECT 'item_name_norm 빈 값' AS check_name, count(*) AS cnt, count(*) = 0 AS ok
FROM drug WHERE item_name_norm = ''
UNION ALL
-- ATC 없음: 12/14 적재 기준 2,096건(4.9%). 알레르기 계열·영양제-약 주의에서 빠지므로 크게 늘지 않았는지만 확인
SELECT 'atc_code 없음', count(*), count(*) < 2500 FROM drug WHERE atc_code IS NULL
UNION ALL
-- 성분이 하나도 없는 약 (주성분 API에 없는 품목)
SELECT '성분 없는 약', count(*), NULL
FROM drug d WHERE NOT EXISTS (SELECT 1 FROM drug_ingredient i WHERE i.item_seq = d.item_seq)
UNION ALL
-- e약은요는 일반의약품만 있어야 한다 (검증 문서: 표본 60/60 일반)
SELECT 'e약은요 중 전문의약품', count(*), NULL
FROM drug_easy_info e JOIN drug d USING (item_seq) WHERE d.etc_otc = 'ETC'
UNION ALL
-- 함량을 숫자로 못 바꾼 성분 (amount NULL)
SELECT '함량 없는 성분', count(*), NULL FROM drug_ingredient WHERE amount IS NULL;

\echo '== 3-1. 허가정보 문서 칸 (EE·UD·NB XML → 글, 12/15) =='
-- 12/14 수집분: 42,670건 중 문서 XML이 빈 품목 1건씩, 깨진 XML 0건
SELECT 'efficacy_doc 빈 값' AS check_name, count(*) AS cnt, count(*) <= 5 AS ok FROM drug WHERE efficacy_doc IS NULL
UNION ALL
SELECT 'usage_doc 빈 값', count(*), count(*) <= 5 FROM drug WHERE usage_doc IS NULL
UNION ALL
SELECT 'caution_doc 빈 값', count(*), count(*) <= 5 FROM drug WHERE caution_doc IS NULL
UNION ALL
-- 두 번 이스케이프된 HTML 태그(&lt;sup&gt; 등)가 글자로 남으면 안 된다 (permit_doc.ESCAPED_TAG)
SELECT 'HTML 태그가 글자로 남음', count(*), count(*) = 0
FROM drug
WHERE concat_ws(' ', efficacy_doc, usage_doc, caution_doc) ~* '</?(sup|sub|br|strong|span|font)\M[^<>]*>'
UNION ALL
-- 표 칸 안 문단 경계 표시(제어 문자 U+001F)가 남으면 안 된다
SELECT '칸 경계 표시 남음', count(*), count(*) = 0
FROM drug
WHERE strpos(concat_ws(' ', efficacy_doc, usage_doc, caution_doc), chr(31)) > 0;

-- 시드 약 5개는 문서 3개가 모두 있어야 한다 (상담 검색 근거)
SELECT item_seq, item_name,
       length(efficacy_doc) AS efficacy_len,
       length(usage_doc) AS usage_len,
       length(caution_doc) AS caution_len,
       efficacy_doc IS NOT NULL AND usage_doc IS NOT NULL AND caution_doc IS NOT NULL AS ok
FROM drug
WHERE item_seq IN ('200610660', '200410090', '198500321', '198700405', '202106092')
ORDER BY item_seq;

\echo '== 3-2. 문서 조각 doc_chunk (load_doc_chunk.py, 12/15) =='
-- 범위: e약은요 전체 + 일반의약품 허가정보 + 시드 약 허가정보, 허가가 끝난 약 제외
-- 12/15 적재 기준 66,949개 · 약 8,590개. embedding·content_tsv는 아직 비어 있음 (#15 다음 단계)
SELECT '조각 수' AS check_name, count(*) AS cnt, count(*) BETWEEN 60000 AND 75000 AS ok FROM doc_chunk
UNION ALL
SELECT '조각이 있는 약', count(DISTINCT item_seq), count(DISTINCT item_seq) BETWEEN 8000 AND 9500 FROM doc_chunk
UNION ALL
-- chunking.CHUNK_MAX_CHARS
SELECT '1,000자 넘는 조각', count(*), count(*) = 0 FROM doc_chunk WHERE length(content) > 1000
UNION ALL
SELECT '빈 조각', count(*), count(*) = 0 FROM doc_chunk WHERE btrim(content) = ''
UNION ALL
-- SRC-01 filters.sections 값만 있어야 한다
SELECT '정해진 항목 밖', count(*), count(*) = 0
FROM doc_chunk WHERE section NOT IN ('효능', '용법', '주의', '상호작용', '부작용')
UNION ALL
-- 전문의약품은 시드 약만 들어간다 (e약은요에 있는 지금은 전문의약품인 약 포함)
SELECT '시드·e약은요 밖 전문의약품', count(DISTINCT c.item_seq), count(DISTINCT c.item_seq) = 0
FROM doc_chunk c JOIN drug d USING (item_seq)
WHERE d.etc_otc = 'ETC'
  AND c.item_seq NOT IN ('200610660', '200410090', '198500321')
  AND NOT EXISTS (SELECT 1 FROM drug_easy_info e WHERE e.item_seq = c.item_seq);

SELECT source_type, section, count(*) AS cnt, round(avg(length(content))) AS avg_len
FROM doc_chunk
GROUP BY source_type, section
ORDER BY source_type, section;

-- 시드 약 5개는 모두 조각이 있어야 한다 (전문의약품 3개는 허가정보만, 일반의약품 2개는 e약은요도)
SELECT item_seq, count(*) AS chunks, string_agg(DISTINCT source_type, ', ' ORDER BY source_type) AS sources
FROM doc_chunk
WHERE item_seq IN ('200610660', '200410090', '198500321', '198700405', '202106092')
GROUP BY item_seq
ORDER BY item_seq;

\echo '== 4. 시드 약 5개 (seed_test_prereq.sql · seed_persona.sql이 쓰는 품목) =='
-- 시드와 같은 값이어야 시연 데이터 대조가 맞는다. atc_match가 false면 원본 ATC가 시드와 다른 것이므로 알린다.
SELECT s.item_seq,
       d.item_name,
       d.item_name_norm,
       d.item_name_norm = s.norm AS norm_match,
       d.etc_otc = s.etc_otc AS etc_otc_match,
       d.atc_code,
       d.atc_code IS NOT DISTINCT FROM s.atc AS atc_match,
       (SELECT count(*) FROM drug_ingredient i WHERE i.item_seq = s.item_seq) AS ingredient_cnt,
       EXISTS (SELECT 1 FROM drug_easy_info e WHERE e.item_seq = s.item_seq) AS has_easy_info,
       d.entp_name IS NOT NULL AS loaded_from_api   -- 시드 행만 있으면 업체명이 비어 있음
FROM (VALUES
    ('200610660', '노바스크정5mg', 'ETC', 'C08CA01'),
    ('200410090', '리피토정10mg', 'ETC', 'C10AA05'),
    ('198500321', '다이아벡스정500mg', 'ETC', 'A10BA02'),
    ('198700405', '베아제정', 'OTC', 'A09A'),   -- 시드는 NULL이지만 허가정보 원본은 A09A (소화효소제)
    ('202106092', '타이레놀정500mg', 'OTC', 'N02BE01')
) AS s(item_seq, norm, etc_otc, atc)
LEFT JOIN drug d USING (item_seq)
ORDER BY s.item_seq;

\echo '== 5. 이름 검색 (pg_trgm, 약봉투 대조 방식) =='
-- 1위가 노바스크정5밀리그람(암로디핀베실산염)이어야 한다
SELECT item_seq, item_name, round(similarity(item_name_norm, '노바스크정5mg')::numeric, 2) AS sim
FROM drug
WHERE item_name_norm % '노바스크정5mg'
ORDER BY similarity(item_name_norm, '노바스크정5mg') DESC
LIMIT 3;

\echo '== 6. 성분 확인 예시: 타이레놀정500mg =='
-- 아세트아미노펜 500mg 한 행이 나와야 한다
SELECT d.item_name, i.mtral_code, i.ingredient_name, i.amount, i.unit
FROM drug_ingredient i JOIN drug d USING (item_seq)
WHERE i.item_seq = '202106092';
