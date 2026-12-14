-- =====================================================================
-- 팀 공통 시드: 온보딩 질환 칩 16개 (disease)
--   12/11 결정: 대표 질환을 버튼으로만 고름 (직접 입력 없음). 임신·수유는 질환이 아니라 따로 묻는다
--   12개(목업) + 4개 추가: e약은요 4,755건 주의사항에 '○○ 환자는 상의/복용 금지'로 많이 나오는 질환
--     (통풍 709, 혈액이상·출혈경향 ~500, 뇌혈관질환 ~300, 뇌전증 ~240건. 우울·파킨슨은 대부분 '항우울제 복용 중' 같은
--      약 상호작용 문구라 질환 칩으로 넣지 않음. 골다공증은 주의 문구가 거의 없지만 대상층에 흔해 유지)
--   코드는 drug_caution.disease_code(질환 주의)와 같은 값을 쓴다 (테이블 정의서 3번)
--   식품 알레르기 분류(allergen_group)는 data/mapping/db/load_mappings.sql이 넣는다
--   다시 실행해도 같은 결과 (이름·순서는 덮어씀)
-- =====================================================================
INSERT INTO disease (code, name, is_common, display_order) VALUES
  ('HYPERTENSION',    '고혈압',                  true,  1),
  ('DIABETES',        '당뇨병',                  true,  2),
  ('DYSLIPIDEMIA',    '이상지질혈증(고지혈증)',  true,  3),
  ('HEART_DISEASE',   '심장 질환',               true,  4),
  ('CEREBROVASCULAR', '뇌혈관 질환(뇌졸중)',     true,  5),
  ('KIDNEY_DISEASE',  '신장 질환',               true,  6),
  ('LIVER_DISEASE',   '간 질환',                 true,  7),
  ('GASTRITIS_ULCER', '위염·위궤양',             true,  8),
  ('ASTHMA',          '천식',                    true,  9),
  ('THYROID_DISEASE', '갑상선 질환',             true, 10),
  ('GLAUCOMA',        '녹내장',                  true, 11),
  ('BPH',             '전립선비대증',            true, 12),
  ('GOUT',            '통풍',                    true, 13),
  ('BLOOD_DISORDER',  '혈액 질환·출혈 경향',     true, 14),
  ('EPILEPSY',        '뇌전증',                  true, 15),
  ('OSTEOPOROSIS',    '골다공증',                true, 16)
ON CONFLICT (code) DO UPDATE
   SET name = EXCLUDED.name, is_common = EXCLUDED.is_common, display_order = EXCLUDED.display_order;
