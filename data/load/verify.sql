-- 의약품(1~6)·DUR 성분정보(7~12)·일반의약품 용법 범위(13) 적재 결과 확인
-- 실행: psql -d yoyak -f data/load/verify.sql
--       (docker) docker exec -i yoyak-postgres psql -U yoyak -d yoyak < data/load/verify.sql
-- 기대값은 의약품 2026-12-14, DUR 2026-12-15 수집분 기준. 공공데이터가 갱신되면 조금씩 달라질 수 있다.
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

\echo '== 3-1b. 허가 상태 permit_status (load_drug.py, 12/18) =='
-- 12/18 결과: 정상 35,179 / 유효기간만료 4,661 / 취하 2,703 / 폐업 80 / 행정(취소) 24 / 취소 23. 빈 칸은 0이어야 한다
SELECT coalesce(permit_status, '(빈 칸)') AS permit_status, count(*) AS cnt FROM drug GROUP BY 1 ORDER BY cnt DESC;
-- 문서 조각에 허가가 끝난 약이 없어야 한다
SELECT '허가가 끝난 약의 조각' AS check_name, count(*) AS cnt, count(*) = 0 AS ok
FROM doc_chunk c JOIN drug d USING (item_seq) WHERE d.permit_status IS DISTINCT FROM '정상';

\echo '== 3-2. 문서 조각 doc_chunk (load_doc_chunk.py, 12/15) =='
-- 범위: e약은요 전체 + 일반의약품 허가정보 + 시드 약 허가정보, 허가가 끝난 약 제외
-- 12/15 적재 기준 66,949개 · 약 8,590개. embedding은 아직 비어 있음 (#15 다음 단계)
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

\echo '== 3-3. 키워드 색인 content_tsv (Kiwi 토큰화, 12/16) =='
-- ai/app/retrieval/tokenizer.py로 조사를 떼고 성분명은 사용자 사전으로 한 덩어리로 둔다
SELECT 'content_tsv 빈 칸' AS check_name, count(*) AS cnt, count(*) = 0 AS ok FROM doc_chunk WHERE content_tsv IS NULL
UNION ALL
SELECT '토큰 0개 조각', count(*), count(*) = 0 FROM doc_chunk WHERE length(content_tsv) = 0
UNION ALL
-- 'simple'만 쓰면 '아세트아미노펜을'이 한 덩어리라 0건이던 검색
SELECT '아세트아미노펜 검색', count(*), count(*) > 0
FROM doc_chunk WHERE content_tsv @@ to_tsquery('simple', '아세트아미노펜')
UNION ALL
-- 사전 단어 '산화마그네슘'을 쪼갠 조각도 색인해 '마그네슘'만으로 찾는다
SELECT '마그네슘으로 산화마그네슘 조각 검색', count(*), count(*) > 0
FROM doc_chunk WHERE content_tsv @@ to_tsquery('simple', '마그네슘') AND content LIKE '%산화마그네슘%'
UNION ALL
-- 조사가 남은 토큰이 없어야 한다 (대표 예)
SELECT '조사가 붙은 토큰', count(*), count(*) = 0
FROM doc_chunk WHERE content_tsv @@ to_tsquery('simple', '아세트아미노펜을 | 복용하면');

-- 시드 약 타이레놀: 본문에 이름이 없어도 접두어 토큰으로 찾는다 (상위 3개)
SELECT item_seq, section, left(content, 40) AS content_head,
       round(ts_rank_cd(content_tsv, q)::numeric, 3) AS rank
FROM doc_chunk, to_tsquery('simple', '타이레놀 & 부작용') AS q
WHERE content_tsv @@ q AND item_seq = '202106092'
ORDER BY rank DESC
LIMIT 3;

\echo '== 3-4. 임베딩 embedding (embed_doc_chunk.py, 12/18) =='
-- text-embedding-3-large, 1536차원 (12/14 결정). 빈 칸이 있으면 embed_doc_chunk.py를 다시 실행하면 이어서 채운다
SELECT 'embedding 빈 칸' AS check_name, count(*) AS cnt, count(*) = 0 AS ok FROM doc_chunk WHERE embedding IS NULL
UNION ALL
SELECT '1536차원이 아닌 벡터', count(*), count(*) = 0 FROM doc_chunk WHERE vector_dims(embedding) <> 1536
UNION ALL
-- OpenAI 임베딩은 길이 1로 정규화되어 나온다. 크게 벗어나면 저장 형식이 잘못된 것
SELECT '길이가 1이 아닌 벡터', count(*), count(*) = 0 FROM doc_chunk WHERE abs(vector_norm(embedding) - 1) > 0.01
UNION ALL
SELECT '임베딩 모델 종류', count(DISTINCT embedding_model), count(DISTINCT embedding_model) = 1 FROM doc_chunk;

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

\echo '== 7. DUR 테이블 건수 =='
-- 원본 7종 4,962행 → 삭제 표시 249행 제외(R1) → 같은 규칙 10행 합침(R2) → dur_rule 4,703
-- dur_ingredient: 규칙 양쪽(병용금기 상대 포함)에 나온 D코드 전부(R8)
-- dur_ingredient_map: 단일제 행의 M코드(R6·R7) 2,227 + 보완 연결 CSV의 AUTO·APPROVED 행(#102, 12/24 398)
SELECT 'dur_ingredient' AS table_name, count(*) AS cnt, count(*) BETWEEN 1450 AND 1500 AS ok FROM dur_ingredient
UNION ALL
SELECT 'dur_ingredient_map', count(*), count(*) BETWEEN 2300 AND 2700 FROM dur_ingredient_map
UNION ALL
SELECT 'dur_rule', count(*), count(*) BETWEEN 4600 AND 4800 FROM dur_rule;

\echo '== 8. DUR 규칙 종류별 건수 (원본 삭제 제외 건수 → 같은 규칙 합침 후) =='
-- LEFT JOIN이라 한 종류가 통째로 빠져도 cnt 0으로 보인다
SELECT e.rule_type, count(d.rule_type) AS cnt, e.expected, count(d.rule_type) BETWEEN e.expected * 0.95 AND e.expected * 1.05 AS ok
FROM (VALUES
    ('CONTRAINDICATION', 1766),   -- 1,770 → 같은 규칙 4쌍 합침
    ('PREGNANCY', 1425),          -- 1,429 → 4건 합침
    ('CAPACITY', 632),            -- 633 → 1건 합침
    ('EFFICACY_DUP', 398),        -- 399 → 1건 합침
    ('AGE', 250),
    ('ELDERLY', 140),
    ('PERIOD', 92)
) AS e(rule_type, expected)
LEFT JOIN dur_rule d USING (rule_type)
GROUP BY e.rule_type, e.expected
ORDER BY e.expected DESC;

\echo '== 9. DUR 정제 결과 =='
-- 정제 규칙 번호는 data/README.md의 DUR 정제 규칙 표 참고
SELECT '연령금기인데 나이 숫자 없음 (R10-a)' AS check_name, count(*) AS cnt, count(*) = 0 AS ok
FROM dur_rule WHERE rule_type = 'AGE' AND age_value IS NULL
UNION ALL
SELECT '임부금기인데 등급 없음 (R12)', count(*), count(*) = 0
FROM dur_rule WHERE rule_type = 'PREGNANCY' AND pregnancy_grade IS NULL
UNION ALL
-- MIX인데 함께 있어야 하는 성분이 비면 R5가 안 된 것
SELECT 'MIX인데 복합 조건 없음 (R5)', count(*), count(*) = 0
FROM dur_rule WHERE mix_type = 'MIX' AND mix_ingredients IS NULL
UNION ALL
SELECT '복합 조건이 D코드 목록이 아님 (R10-b)', count(*), count(*) = 0
FROM dur_rule
WHERE mix_ingredients !~ '^D\d+(,D\d+)*$' OR partner_mix_ingredients !~ '^D\d+(,D\d+)*$'
UNION ALL
-- 빈 문자열은 NULL로 바꿔 넣는다
SELECT '빈 문자열 칸 (R4)', count(*), count(*) = 0
FROM dur_rule
WHERE '' IN (prohibit_content, remark, form_name, max_daily_qty, max_dosage_term, effect_code)
UNION ALL
-- 매핑이 M코드로만 되어 있어야 drug_ingredient.mtral_code와 이어진다
SELECT 'M코드가 아닌 매핑 (R7)', count(*), count(*) = 0
FROM dur_ingredient_map WHERE mtral_code !~ '^M\d+$'
UNION ALL
-- 계열명은 효능군중복에서만 채운다. 효능군중복 성분 수와 같아야 한다
SELECT '계열명 있는 성분 (R9)', count(*),
       count(*) = (SELECT count(DISTINCT ingredient_code) FROM dur_rule WHERE rule_type = 'EFFICACY_DUP')
FROM dur_ingredient WHERE series_name IS NOT NULL
UNION ALL
SELECT '규칙 없는 성분', count(*), count(*) = 0
FROM dur_ingredient i
WHERE NOT EXISTS (SELECT 1 FROM dur_rule r WHERE i.ingredient_code IN (r.ingredient_code, r.partner_ingredient_code))
UNION ALL
-- 매핑 없는 D코드 320 = 단일제 행이 없음 70 (R6) + 단일제 행에 A·C·I 코드만 있음 250 (R7).
-- 그중 190개는 보완 연결 CSV로 이어져 130 (#102, 12/24). 검수하면 더 줄어든다. 320으로 돌아가면 CSV가 적재되지 않은 것
SELECT '제품 매핑 없는 D코드', count(*), count(*) < 250
FROM dur_ingredient i
WHERE NOT EXISTS (SELECT 1 FROM dur_ingredient_map m WHERE m.ingredient_code = i.ingredient_code)
UNION ALL
-- 원본에 A↔B, B↔A가 둘 다 있는 쌍. 백엔드는 병용금기를 양방향으로 찾아야 한다
SELECT '양방향으로 모두 있는 병용금기 쌍', count(DISTINCT (least(a.ingredient_code, a.partner_ingredient_code),
                                                    greatest(a.ingredient_code, a.partner_ingredient_code))), NULL
FROM dur_rule a
JOIN dur_rule b ON b.rule_type = 'CONTRAINDICATION'
               AND b.ingredient_code = a.partner_ingredient_code
               AND b.partner_ingredient_code = a.ingredient_code
WHERE a.rule_type = 'CONTRAINDICATION';

\echo '== 10. DUR ↔ 의약품 연결 (12/24: D코드 1,098개 → 의약품 29,778개, 70%) =='
SELECT count(DISTINCT m.ingredient_code) AS linked_dur_ingredients,
       count(DISTINCT di.item_seq) AS linked_drugs,
       round(100.0 * count(DISTINCT di.item_seq) / (SELECT count(*) FROM drug), 1) AS pct,
       count(DISTINCT di.item_seq) BETWEEN 26900 AND 30000 AS ok
FROM dur_ingredient_map m
JOIN drug_ingredient di USING (mtral_code);

\echo '== 11. 시드 약 5개 → DUR 성분 =='
-- 단일제 행으로만 매핑하므로(R6) 약마다 자기 성분 하나만 나와야 한다.
-- 복합제 행까지 쓰면 타이레놀에 D코드 13개가 붙는다
SELECT s.item_seq, s.norm,
       string_agg(DISTINCT m.ingredient_code || ' ' || i.name_kr, ', ') AS dur_ingredients,
       string_agg(DISTINCT m.ingredient_code, ',') = s.expected AS ok
FROM (VALUES
    ('200610660', '노바스크정5mg', 'D000152'),     -- 암로디핀
    ('200410090', '리피토정10mg', 'D000455'),      -- 아토르바스타틴
    ('198500321', '다이아벡스정500mg', 'D000718'), -- 메트포르민
    ('198700405', '베아제정', 'D000814'),          -- 시메티콘
    ('202106092', '타이레놀정500mg', 'D000147')    -- 아세트아미노펜
) AS s(item_seq, norm, expected)
LEFT JOIN drug_ingredient di USING (item_seq)
LEFT JOIN dur_ingredient_map m USING (mtral_code)
LEFT JOIN dur_ingredient i USING (ingredient_code)
GROUP BY s.item_seq, s.norm, s.expected
ORDER BY s.item_seq;

\echo '== 12. 시드 약 5개가 닿는 DUR 규칙 종류 =='
-- 병용금기는 상대 쪽(partner_ingredient_code)으로도 찾는다.
-- 용량주의(CAPACITY)는 복합제 조합마다 행이 따로 있어 수가 많다 (아세트아미노펜 257건 중 256건이 복합제 조합).
-- 실제 경고는 mix_ingredients까지 맞춰 골라야 한다
SELECT s.norm, r.rule_type, count(*) AS cnt,
       count(*) FILTER (WHERE r.mix_type = 'SINGLE') AS single_cnt
FROM (VALUES
    ('200610660', '노바스크정5mg'),
    ('200410090', '리피토정10mg'),
    ('198500321', '다이아벡스정500mg'),
    ('198700405', '베아제정'),
    ('202106092', '타이레놀정500mg')
) AS s(item_seq, norm)
JOIN drug_ingredient di USING (item_seq)
JOIN dur_ingredient_map m USING (mtral_code)
JOIN dur_rule r ON m.ingredient_code IN (r.ingredient_code, r.partner_ingredient_code)
GROUP BY s.norm, r.rule_type
ORDER BY s.norm, r.rule_type;

\echo '== 13. 일반의약품 용법 범위 drug_dosage_limit (load_dosage_limit.py, 12/24) =='
-- 12/30 적재 기준: 약 4,035개, 행 5,318 (CALCULATED 4,659 / EASY_CALCULATED 410 / UD_DOC 189 / EASY_DOC 60)
SELECT limit_source, count(*) AS cnt, count(DISTINCT item_seq) AS drugs
FROM drug_dosage_limit GROUP BY limit_source ORDER BY limit_source;

-- 정상 일반의약품에만 있고, 1회 최대량이 하루 최대를 넘지 않고, 근거 원문이 있어야 한다
SELECT count(*) > 0 AND count(*) FILTER (
           WHERE d.etc_otc <> 'OTC' OR d.permit_status IS DISTINCT FROM '정상'
              OR l.dose_min <= 0 OR l.freq_min < 1 OR l.dose_max > l.daily_max
              OR l.daily_max_unit IS DISTINCT FROM l.dose_unit OR l.source_text IS NULL
       ) = 0 AS ok
FROM drug_dosage_limit l JOIN drug d USING (item_seq);

-- 한 약 안에서 나이가 겹치면 안 된다. age_from·age_to가 둘 다 NULL이면 성인 기준
SELECT count(*) AS overlap_cnt, count(*) = 0 AS ok
FROM drug_dosage_limit a JOIN drug_dosage_limit b ON a.item_seq = b.item_seq AND a.id < b.id
WHERE int4range(coalesce(a.age_from, 19), a.age_to, '[]') && int4range(coalesce(b.age_from, 19), b.age_to, '[]');

-- 시드 일반의약품 2개: 베아제정 1정·3회·하루 3정, 타이레놀정 1~2정·3~4회·하루 8정(용법 글에 적힌 값)
SELECT s.norm, l.dose_min, l.dose_max, l.dose_unit, l.freq_min, l.freq_max, l.daily_max, l.limit_source,
       (l.dose_max, l.freq_max, l.daily_max) IS NOT DISTINCT FROM (s.dose_max, s.freq_max, s.daily_max) AS ok
FROM (VALUES
    ('198700405', '베아제정', 1::numeric, 3::smallint, 3::numeric),
    ('202106092', '타이레놀정500mg', 2::numeric, 4::smallint, 8::numeric)
) AS s(item_seq, norm, dose_max, freq_max, daily_max)
LEFT JOIN drug_dosage_limit l USING (item_seq)
ORDER BY s.item_seq;
