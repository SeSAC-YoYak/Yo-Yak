-- =====================================================================
-- 시연 페르소나 시드 (2026-12-10 확정안, 12/11 수정: 타이레놀을 '필요할 때만' 상비약으로 추가)
--   복약자: 김순자(만 72세) / 보호자: 아들 이정훈(만 45세)
--   기준: DB 설계 v2.2(12/9) 서비스 테이블
--
-- 실행 전 조건
--   1) 서비스 테이블이 만들어져 있어야 함 (JPA)
--   2) drug(5개 품목: 처방약 3 + 베아제정 + 타이레놀정500), dur_ingredient(D000452)가 AI② 적재 스크립트로 먼저 들어가 있어야 함
--      영양제 3개는 seed_supplement_products.sql을 먼저 실행 (medication이 FK로 참조)
--      공공 데이터 적재 전이라면 seed_test_prereq.sql로 의약품 최소 행만 넣고 실행
--   3) PostgreSQL 11 이상 (sha256 함수)
--
-- 날짜는 모두 실행일(CURRENT_DATE) 기준 상대값이라, 시연 전날 다시 실행하면
-- "2주 넘게 쓴 계정" 상태가 그대로 재현됨. 시간대는 Asia/Seoul.
--
-- 시연용 기기 토큰 (브라우저 localStorage에 넣을 원문)
--   어머니: demo-soonja-2026   아들: demo-junghoon-2026
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- 0. 다시 실행할 수 있게 기존 시연 계정 삭제 (하위 데이터는 CASCADE)
-- ---------------------------------------------------------------------
DELETE FROM device_user
 WHERE device_token_hash IN (
   encode(sha256(convert_to('demo-soonja-2026','UTF8')),'hex'),
   encode(sha256(convert_to('demo-junghoon-2026','UTF8')),'hex'));

-- ---------------------------------------------------------------------
-- 1. 공통 코드 (팀 공통 시드에 이미 있으면 건너뜀)
--    ※ 코드값은 공통 시드와 맞춰야 함. 다르면 이 블록과 아래 참조만 고치면 됨
-- ---------------------------------------------------------------------
INSERT INTO disease (code, name, is_common, display_order) VALUES
  ('HYPERTENSION', '고혈압',                 true, 1),
  ('DIABETES',     '당뇨병',                 true, 2),
  ('DYSLIPIDEMIA', '이상지질혈증(고지혈증)', true, 3)
ON CONFLICT (code) DO NOTHING;

-- 식품 알레르기 '굴' 칩은 OYSTER (12/11). 매핑표에 있으면 건너뜀
INSERT INTO allergen_group (code, name) VALUES
  ('OYSTER', '굴')
ON CONFLICT (code) DO NOTHING;

-- 영양제 3종: 식품안전나라 C003 실제 제품 (seed_supplement_products.sql로 supplement에 먼저 넣음)
CREATE TEMP TABLE seed_supplement_pick (
  report_no    VARCHAR(20) PRIMARY KEY,
  display_name VARCHAR(200) NOT NULL,
  dose_amount  NUMERIC(6,2) NOT NULL,
  dose_unit    VARCHAR(20)  NOT NULL
) ON COMMIT DROP;
INSERT INTO seed_supplement_pick VALUES
  -- 칼슘 210mg + 비타민D 10ug / 1일 1회 1정. 원재료에 굴·패각 없음
  ('200400200023967', '스마타민 구연산칼슘D',  1, '정'),
  -- EPA·DHA 합 700mg / 1일 1회 1캡슐. 주의사항에 '혈압강하제 복용 시 상담' 있음
  ('20060020008618',  '알티지 퓨어 오메가-3', 1, '캡슐'),
  -- 비타민D 10ug 등 20종 / 1일 1회 1정. 비타민K 없음
  ('202500049679',    '멀티비타민미네랄',      1, '정');

-- ---------------------------------------------------------------------
-- 2. 계정
-- ---------------------------------------------------------------------
INSERT INTO device_user (device_token_hash, name, birth_date, phone,
                         breakfast_time, lunch_time, dinner_time, bed_time,
                         is_pregnant, is_lactating, onboarding_step,
                         onboarded_at, health_checked_at, created_at)
VALUES
  (encode(sha256(convert_to('demo-soonja-2026','UTF8')),'hex'),
   '김순자', (CURRENT_DATE - INTERVAL '72 years 3 months')::date, '010-0000-1234',
   '08:00', '12:30', '18:30', '22:00',
   false, false, 3,
   now() - INTERVAL '29 days', now() - INTERVAL '29 days', now() - INTERVAL '29 days'),
  (encode(sha256(convert_to('demo-junghoon-2026','UTF8')),'hex'),
   '이정훈', (CURRENT_DATE - INTERVAL '45 years 6 months')::date, '010-0000-5678',
   '07:30', '12:00', '19:00', '23:30',
   NULL, NULL, 3,
   now() - INTERVAL '21 days', now() - INTERVAL '21 days', now() - INTERVAL '21 days');

CREATE TEMP VIEW seed_u AS
SELECT
  (SELECT id FROM device_user WHERE device_token_hash = encode(sha256(convert_to('demo-soonja-2026','UTF8')),'hex'))   AS mom,
  (SELECT id FROM device_user WHERE device_token_hash = encode(sha256(convert_to('demo-junghoon-2026','UTF8')),'hex')) AS son;

-- ---------------------------------------------------------------------
-- 3. 동의 (어머니는 보호자 공유까지 동의)
-- ---------------------------------------------------------------------
INSERT INTO user_consent (device_user_id, consent_type, is_agreed, agreed_at)
SELECT mom, t, true, now() - INTERVAL '29 days'
  FROM seed_u, unnest(ARRAY['TERMS','PRIVACY','SENSITIVE','GUARDIAN_SHARE']) AS t
UNION ALL
SELECT son, t, true, now() - INTERVAL '21 days'
  FROM seed_u, unnest(ARRAY['TERMS','PRIVACY','SENSITIVE']) AS t;

-- ---------------------------------------------------------------------
-- 4. 건강 정보: 질환 3개, 약 알레르기(소염진통제), 식품 알레르기(굴)
-- ---------------------------------------------------------------------
INSERT INTO user_disease (device_user_id, disease_code)
SELECT mom, c FROM seed_u, unnest(ARRAY['HYPERTENSION','DIABETES','DYSLIPIDEMIA']) AS c;

-- 약 알레르기: 대표 성분은 아스피린(D000452, DUR 계열명 '비스테로이드성 소염제').
-- 같은 계열 판정은 성분 단위 DUR 계열명('비스테로이드성 소염제')으로 하고 ATC는 쓰지 않음 (12/11).
-- 나프록센(탁센)은 같은 계열로 걸리고, 아세트아미노펜('아닐리드계 해열진통제')은 걸리지 않음.
-- ※ 반응 종류(두드러기·발진) 저장 칸이 없음 → 12/14(월) 논의.
INSERT INTO user_allergy (device_user_id, allergy_type, input_name, ingredient_code, atc_code)
SELECT mom, 'DRUG', '아스피린·소염진통제', 'D000452', NULL FROM seed_u;  -- 칩 '아스피린·소염진통제' (12/11: ATC 대신 DUR 계열명으로 판단, data/mapping/tables/allergy_chips.csv)

INSERT INTO user_allergy (device_user_id, allergy_type, input_name, allergen_group_code)
SELECT mom, 'FOOD', '굴', 'OYSTER' FROM seed_u;

-- ---------------------------------------------------------------------
-- 5. 보호자 연결 (고정 초대 코드)
-- ---------------------------------------------------------------------
INSERT INTO invite_code (owner_id, code, is_fixed, created_at)
SELECT mom, 'SOONJA72', true, now() - INTERVAL '29 days' FROM seed_u;

INSERT INTO guardian_link (patient_id, guardian_id, invite_code_id, link_status, connected_at)
SELECT mom, son, (SELECT id FROM invite_code WHERE code = 'SOONJA72'), 'CONNECTED',
       now() - INTERVAL '20 days'
  FROM seed_u;

-- ---------------------------------------------------------------------
-- 6. 약
--   기존 처방 '혈압·당뇨약' 1건에 3개
--     노바스크정5  1정 1일 1회 아침 식후 30분
--     리피토정10   1정 1일 1회 저녁 식후 30분
--     다이아벡스정500 1정 1일 2회 아침·저녁 식후 30분
--   → 회차: 아침 08:30(노바스크+다이아벡스), 저녁 19:00(리피토+다이아벡스)
--   상비약: 베아제정, 타이레놀정500 '필요할 때만'으로 등록 (알림·회차 없음)
--     12/11 결정: 상담에서는 약을 등록하지 않음. 타이레놀은 시드로 미리 넣고,
--     시연에서는 상담으로 "타이레놀 먹었어" 기록 → 추가 복용 계산만 보여줌.
--     오늘 타이레놀 복용 기록은 넣지 않음 (시연 중에 기록하는 장면이라서)
--     탁센은 등록하지 않고 사진 문의만, 판콜에이는 시연 중 보호자가 대신 등록
--   영양제 3종: 알림 없음 (정책: 영양제는 체크리스트·오늘 화면에서 기록만)
-- ---------------------------------------------------------------------
INSERT INTO prescription (device_user_id, prescription_name, dispensed_date, registered_by_id, created_at)
SELECT mom, '혈압·당뇨약', CURRENT_DATE - 28, mom, now() - INTERVAL '28 days' FROM seed_u;

INSERT INTO medication (device_user_id, prescription_id, medication_type, item_seq, display_name,
                        recognized_name, dose_amount, dose_unit, daily_frequency, total_days,
                        duration_type, first_dose_slot, start_date, registration_channel,
                        registered_by_id, created_at)
SELECT u.mom, p.id, 'PRESCRIPTION', m.item_seq, m.display_name, m.recognized_name,
       1, '정', m.freq, 30, 'CONTINUOUS', 'BREAKFAST', CURRENT_DATE - 28, 'SEED',
       u.mom, now() - INTERVAL '28 days'
  FROM seed_u u
  JOIN prescription p ON p.device_user_id = u.mom AND p.prescription_name = '혈압·당뇨약'
 CROSS JOIN (VALUES
   ('200610660', '노바스크정5밀리그람(암로디핀베실산염)',          '노바스크정5mg',   1),
   ('200410090', '리피토정10밀리그램(아토르바스타틴칼슘삼수화물)', '리피토정10mg',    1),
   ('198500321', '다이아벡스정500밀리그램(메트포르민염산염)',      '다이아벡스정500mg', 2)
 ) AS m(item_seq, display_name, recognized_name, freq);

-- 리피토는 저녁부터 시작
UPDATE medication SET first_dose_slot = 'DINNER'
 WHERE item_seq = '200410090' AND device_user_id = (SELECT mom FROM seed_u);

INSERT INTO medication_schedule (medication_id, timing_type, slot_type, offset_minutes)
SELECT m.id, 'AFTER_MEAL', s.slot, 30
  FROM medication m
  JOIN (VALUES ('200610660','BREAKFAST'),
               ('200410090','DINNER'),
               ('198500321','BREAKFAST'),
               ('198500321','DINNER')) AS s(item_seq, slot) ON s.item_seq = m.item_seq
 WHERE m.device_user_id = (SELECT mom FROM seed_u);

-- 상비약: 베아제정, 타이레놀정500 (필요할 때만)
INSERT INTO medication (device_user_id, medication_type, item_seq, display_name, dose_amount, dose_unit,
                        duration_type, start_date, registration_channel, registered_by_id, created_at)
SELECT u.mom, 'OTC', o.item_seq, o.display_name, 1, '정', 'AS_NEEDED', CURRENT_DATE - o.days_ago, 'SEED', u.mom,
       now() - make_interval(days => o.days_ago)
  FROM seed_u u
 CROSS JOIN (VALUES
   ('198700405', '베아제정',                            25),
   -- 12/11 추가. 하루 최대 8정(4,000mg). 판콜에이(1병 300mg)와 같은 성분이라 대신 등록 시연 때 중복 경고가 나와야 함
   ('202106092', '타이레놀정500밀리그람(아세트아미노펜)', 20)
 ) AS o(item_seq, display_name, days_ago);

-- 영양제 3종 (supplement 테이블에 있는 것만 들어감)
INSERT INTO medication (device_user_id, medication_type, supplement_report_no, display_name,
                        dose_amount, dose_unit, daily_frequency, duration_type, start_date,
                        registration_channel, registered_by_id, created_at)
SELECT u.mom, 'SUPPLEMENT', s.report_no, k.display_name, k.dose_amount, k.dose_unit, 1,
       'CONTINUOUS', CURRENT_DATE - 28, 'SEED', u.mom, now() - INTERVAL '28 days'
  FROM seed_u u
  JOIN seed_supplement_pick k ON true
  JOIN supplement s ON s.report_no = k.report_no;

-- ---------------------------------------------------------------------
-- 7. 지난 28일 복용 회차·기록
--   기본: 첫 알림에 체크(식사함, 0~14분 사이 복용)
--   예외 (보호자 화면·캘린더 색을 보여주기 위함)
--     9일 전 아침: 30분 보호자 알림 뒤 40분에 복용 (늦게 복용)
--     5일 전 저녁: 둘 다 미복용 (MISSED, 보호자 미복용 알림 대상)
--     2일 전 저녁: 리피토만 먹고 다이아벡스는 미복용 (일부 놓침)
-- ---------------------------------------------------------------------
CREATE TEMP TABLE seed_slot_plan ON COMMIT DROP AS
SELECT d::date AS slot_date, s.slot_type, s.t,
       ((d::date + s.t) AT TIME ZONE 'Asia/Seoul') AS scheduled_at,
       CASE
         WHEN d::date = CURRENT_DATE - 9 AND s.slot_type = 'BREAKFAST' THEN 'LATE'
         WHEN d::date = CURRENT_DATE - 5 AND s.slot_type = 'DINNER'    THEN 'MISSED'
         WHEN d::date = CURRENT_DATE - 2 AND s.slot_type = 'DINNER'    THEN 'PARTIAL'
         ELSE 'NORMAL'
       END AS pattern
  FROM generate_series(CURRENT_DATE - 28, CURRENT_DATE - 1, INTERVAL '1 day') AS d
 CROSS JOIN (VALUES ('BREAKFAST', TIME '08:30'), ('DINNER', TIME '19:00')) AS s(slot_type, t);

INSERT INTO dose_slot (device_user_id, slot_date, slot_type, scheduled_at, alarm_step,
                       next_alarm_at, guardian_notified_at, missed_processed_at, created_at)
SELECT u.mom, p.slot_date, p.slot_type, p.scheduled_at,
       CASE p.pattern WHEN 'NORMAL' THEN 1 WHEN 'LATE' THEN 3 ELSE 4 END,
       NULL,
       CASE WHEN p.pattern <> 'NORMAL' THEN p.scheduled_at + INTERVAL '30 minutes' END,
       CASE WHEN p.pattern IN ('MISSED','PARTIAL') THEN p.scheduled_at + INTERVAL '75 minutes' END,
       (p.slot_date::timestamp AT TIME ZONE 'Asia/Seoul')
  FROM seed_u u, seed_slot_plan p;

INSERT INTO dose_record (device_user_id, medication_id, dose_slot_id, dose_status, meal_taken,
                         dose_amount, dose_unit, taken_at, checked_at, checked_via, created_at)
SELECT u.mom, m.id, ds.id,
       CASE
         WHEN p.pattern = 'MISSED' THEN 'MISSED'
         WHEN p.pattern = 'PARTIAL' AND m.item_seq = '198500321' THEN 'MISSED'
         ELSE 'TAKEN'
       END,
       CASE
         WHEN p.pattern = 'MISSED' THEN NULL
         WHEN p.pattern = 'PARTIAL' AND m.item_seq = '198500321' THEN NULL
         ELSE true
       END,
       m.dose_amount, m.dose_unit,
       CASE
         WHEN p.pattern = 'MISSED' THEN NULL
         WHEN p.pattern = 'PARTIAL' AND m.item_seq = '198500321' THEN NULL
         WHEN p.pattern = 'LATE' THEN p.scheduled_at + INTERVAL '40 minutes'
         ELSE p.scheduled_at + make_interval(mins => (extract(doy FROM p.slot_date)::int * 7) % 15)
       END,
       CASE
         WHEN p.pattern = 'MISSED' THEN p.scheduled_at + INTERVAL '75 minutes'
         WHEN p.pattern = 'PARTIAL' AND m.item_seq = '198500321' THEN p.scheduled_at + INTERVAL '75 minutes'
         WHEN p.pattern = 'LATE' THEN p.scheduled_at + INTERVAL '40 minutes'
         ELSE p.scheduled_at + make_interval(mins => (extract(doy FROM p.slot_date)::int * 7) % 15)
       END,
       CASE
         WHEN p.pattern = 'MISSED' THEN NULL
         WHEN p.pattern = 'PARTIAL' AND m.item_seq = '198500321' THEN NULL
         ELSE 'CHECKLIST'
       END,
       (p.slot_date::timestamp AT TIME ZONE 'Asia/Seoul')
  FROM seed_u u
  JOIN seed_slot_plan p ON true
  JOIN dose_slot ds ON ds.device_user_id = u.mom AND ds.scheduled_at = p.scheduled_at
  JOIN medication_schedule ms ON ms.slot_type = p.slot_type
  JOIN medication m ON m.id = ms.medication_id AND m.device_user_id = u.mom;

-- 영양제 복용 기록 (회차 없이 TAKEN, 아침 08:40쯤). 미복용 날(5일 전)에는 빠짐
INSERT INTO dose_record (device_user_id, medication_id, dose_slot_id, dose_status, dose_amount,
                         dose_unit, taken_at, checked_at, checked_via, created_at)
SELECT u.mom, m.id, NULL, 'TAKEN', m.dose_amount, m.dose_unit,
       ((d::date + TIME '08:40') AT TIME ZONE 'Asia/Seoul'),
       ((d::date + TIME '08:40') AT TIME ZONE 'Asia/Seoul'),
       'TODAY', (d::date::timestamp AT TIME ZONE 'Asia/Seoul')
  FROM seed_u u
  JOIN medication m ON m.device_user_id = u.mom AND m.medication_type = 'SUPPLEMENT'
 CROSS JOIN generate_series(CURRENT_DATE - 28, CURRENT_DATE - 1, INTERVAL '1 day') AS d
 WHERE d::date <> CURRENT_DATE - 5;

-- ---------------------------------------------------------------------
-- 8. 오늘 회차: 아직 첫 알림 전인 회차만 만듦
--    (이미 지난 시각의 회차를 넣으면 스케줄러가 곧바로 지난 알림을 쏘므로 제외.
--     스케줄러가 00:00에 오늘 회차를 만든다면 이 블록은 빼도 됨)
-- ---------------------------------------------------------------------
INSERT INTO dose_slot (device_user_id, slot_date, slot_type, scheduled_at, alarm_step, next_alarm_at)
SELECT u.mom, CURRENT_DATE, s.slot_type,
       ((CURRENT_DATE + s.t) AT TIME ZONE 'Asia/Seoul'), 0,
       ((CURRENT_DATE + s.t) AT TIME ZONE 'Asia/Seoul')
  FROM seed_u u
 CROSS JOIN (VALUES ('BREAKFAST', TIME '08:30'), ('DINNER', TIME '19:00')) AS s(slot_type, t)
 WHERE ((CURRENT_DATE + s.t) AT TIME ZONE 'Asia/Seoul') > now();

INSERT INTO dose_record (device_user_id, medication_id, dose_slot_id, dose_status, dose_amount, dose_unit)
SELECT u.mom, m.id, ds.id, 'SCHEDULED', m.dose_amount, m.dose_unit
  FROM seed_u u
  JOIN dose_slot ds ON ds.device_user_id = u.mom AND ds.slot_date = CURRENT_DATE
  JOIN medication_schedule ms ON ms.slot_type = ds.slot_type
  JOIN medication m ON m.id = ms.medication_id AND m.device_user_id = u.mom;

DROP VIEW seed_u;
COMMIT;
