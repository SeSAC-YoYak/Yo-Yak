-- 매핑표 적재 (psql로 data/mapping/db 폴더에서 실행: psql -d <db> -f load_mappings.sql)
-- 전제: DB 설계 v2.2 스키마. 다시 실행해도 같은 결과가 되도록 매핑 테이블을 비우고 다시 넣음.
-- nutrient.name은 VARCHAR(200) (I-0050 원료명 최장 107자, DB 설계 12/11 반영)

BEGIN;
CREATE TEMP TABLE s_atc (class_name text, atc_prefix text, note text);
CREATE TEMP TABLE s_nut (name text, calc_unit text, limit_type text, limit_value text, limit_note text, limit_source text);
CREATE TEMP TABLE s_caution (nutrient_name text, class_name text, caution_text text, caution_source text);
CREATE TEMP TABLE s_group (code text, name text, note text);
CREATE TEMP TABLE s_rma (keyword text, allergen_group_code text);
\copy s_atc FROM 'atc_drug_class.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy s_nut FROM 'nutrient.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy s_caution FROM 'nutrient_drug_caution.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy s_group FROM 'allergen_group.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy s_rma FROM 'raw_material_allergen.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

DELETE FROM nutrient_drug_caution; DELETE FROM atc_drug_class; DELETE FROM raw_material_allergen;
-- nutrient는 supplement_nutrient가 참조하므로 지우지 않고 이름 기준으로 갱신
INSERT INTO nutrient (name, calc_unit, limit_type, limit_value, limit_note, limit_source)
SELECT replace(name, chr(65279), ''), calc_unit, limit_type, NULLIF(limit_value,'')::numeric, NULLIF(limit_note,''), limit_source FROM s_nut
ON CONFLICT (name) DO UPDATE SET calc_unit = EXCLUDED.calc_unit, limit_type = EXCLUDED.limit_type,
  limit_value = EXCLUDED.limit_value, limit_note = EXCLUDED.limit_note, limit_source = EXCLUDED.limit_source;
INSERT INTO atc_drug_class (class_name, atc_prefix) SELECT class_name, atc_prefix FROM s_atc;
INSERT INTO nutrient_drug_caution (nutrient_id, atc_drug_class_id, caution_text, caution_source)
SELECT DISTINCT ON (n.id, a.id) n.id, a.id, c.caution_text, c.caution_source
  FROM s_caution c JOIN nutrient n ON n.name = c.nutrient_name JOIN atc_drug_class a ON a.class_name = c.class_name;
-- 식품 알레르기 분류: 공통 시드와 같은 코드 (MOLLUSK 등). 이름은 덮어씀
INSERT INTO allergen_group (code, name) SELECT code, name FROM s_group
ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name;
-- 표에서 빠진 분류는 지움 (12/11 CRUSTACEAN 삭제). 사용자 알레르기가 참조 중이면 FK 오류로 멈춤
DELETE FROM allergen_group WHERE code NOT IN (SELECT code FROM s_group);
INSERT INTO raw_material_allergen (keyword, allergen_group_code) SELECT keyword, allergen_group_code FROM s_rma;
COMMIT;
