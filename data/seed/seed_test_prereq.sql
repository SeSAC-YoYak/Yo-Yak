-- 시드 확인용 최소 의약품 행 (테스트 전용)
-- 공공 데이터(drug·dur_ingredient) 적재 전에 시연 시드를 돌려 보려면 seed_supplement_products.sql 앞에 실행한다.
-- 적재 후 DB에서는 필요 없다 (이미 있으면 건너뜀). atc_code는 허가정보 상세 원본 값 (영양제-약 주의 확인용).
-- 영양제 3종은 seed_supplement_products.sql이 원본 그대로 넣는다.
INSERT INTO drug (item_seq, item_name, item_name_norm, etc_otc, atc_code) VALUES
('200610660','노바스크정5밀리그람(암로디핀베실산염)','노바스크정5mg','ETC','C08CA01'),
('200410090','리피토정10밀리그램(아토르바스타틴칼슘삼수화물)','리피토정10mg','ETC','C10AA05'),
('198500321','다이아벡스정500밀리그램(메트포르민염산염)','다이아벡스정500mg','ETC','A10BA02'),
('198700405','베아제정','베아제정','OTC',NULL),
('202106092','타이레놀정500밀리그람(아세트아미노펜)','타이레놀정500mg','OTC','N02BE01')
ON CONFLICT (item_seq) DO NOTHING;
INSERT INTO dur_ingredient (ingredient_code, name_kr, name_en, series_name) VALUES
('D000452','아스피린','aspirin','비스테로이드성 소염제')
ON CONFLICT (ingredient_code) DO NOTHING;
