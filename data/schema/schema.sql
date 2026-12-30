-- 복약 관리 서비스 DB 스키마 (PostgreSQL 16)
-- 원본: ERD·테이블 정의서와 같은 정의에서 생성
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 기기 사용자
CREATE TABLE device_user (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_token_hash CHAR(64) NOT NULL UNIQUE,
    user_status VARCHAR(10) NOT NULL DEFAULT 'ACTIVE',
    name VARCHAR(50),
    birth_date DATE,
    phone VARCHAR(20),
    breakfast_time TIME,
    lunch_time TIME,
    dinner_time TIME,
    bed_time TIME,
    alarm_enabled BOOLEAN NOT NULL DEFAULT true,
    is_pregnant BOOLEAN,
    is_lactating BOOLEAN,
    onboarding_step SMALLINT NOT NULL DEFAULT 0,
    onboarded_at TIMESTAMPTZ,
    health_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (user_status IN ('ACTIVE')),
    CHECK (onboarding_step BETWEEN 0 AND 3)
);
COMMENT ON TABLE device_user IS '기기 사용자: 기기 토큰으로 만든 계정 (회원가입·로그인 없음). 보호자도 같은 테이블의 일반 사용자(USER). user는 PostgreSQL 예약어라 코드 컨벤션 예시의 device_user_id에 맞춰 device_user로 명명. 탈퇴(내 데이터 모두 삭제)는 행 물리 삭제 → 하위 데이터 CASCADE.';
COMMENT ON COLUMN device_user.id IS '사용자 ID - 대리키';
COMMENT ON COLUMN device_user.device_token_hash IS '기기 토큰 해시 - SHA-256. 원문은 브라우저에만';
COMMENT ON COLUMN device_user.user_status IS '회원 상태 - ACTIVE (정책: 회원 상태는 ACTIVE로 관리)';
COMMENT ON COLUMN device_user.name IS '이름 - 온보딩 1단계 필수. 토큰 발급 직후엔 NULL';
COMMENT ON COLUMN device_user.birth_date IS '생년월일 - 만 나이 → DUR 연령 금기·나이별 허가 용법';
COMMENT ON COLUMN device_user.phone IS '휴대폰 번호 - 설정 > 내 정보. 보호자 전화하기·응급 카드';
COMMENT ON COLUMN device_user.breakfast_time IS '아침 식사 시간 - 온보딩 2단계·설정에서 저장 (ONB-02, 기본 08:00). 바꾸면 첫 알림 전인 오늘 회차와 내일 이후 회차를 다시 만듦';
COMMENT ON COLUMN device_user.lunch_time IS '점심 식사 시간 - 기본 12:30';
COMMENT ON COLUMN device_user.dinner_time IS '저녁 식사 시간 - 기본 18:30';
COMMENT ON COLUMN device_user.bed_time IS '취침 시간 - 기본 22:00';
COMMENT ON COLUMN device_user.alarm_enabled IS '알림 켜기 - 설정의 알림 켜기·끄기 저장 (REQ-070, SET-01). 끄면 복용 알림과 보호자 알림이 모두 멈추고 복용 체크는 직접 함 (12/11)';
COMMENT ON COLUMN device_user.is_pregnant IS '임신 여부 - 임부 금기 확인. 보호자 비공개. 미입력 NULL';
COMMENT ON COLUMN device_user.is_lactating IS '수유 여부 - 수유부 주의 문구. 보호자 비공개. 미입력 NULL';
COMMENT ON COLUMN device_user.onboarding_step IS '온보딩 단계 - 0~3. 중간에 닫으면 처음부터 (토큰 유지, 값 덮어씀)';
COMMENT ON COLUMN device_user.onboarded_at IS '온보딩 완료 일시 - 있으면 시작 화면 건너뜀';
COMMENT ON COLUMN device_user.health_checked_at IS '건강 정보 최근 확인 일시 - 내 건강 정보 ''최근 확인 기록''';
COMMENT ON COLUMN device_user.created_at IS '생성 일시';
COMMENT ON COLUMN device_user.updated_at IS '수정 일시';

-- 동의 이력
CREATE TABLE user_consent (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    consent_type VARCHAR(20) NOT NULL,
    terms_version VARCHAR(20) NOT NULL DEFAULT 'v1',
    is_agreed BOOLEAN NOT NULL,
    agreed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (device_user_id, consent_type, terms_version),
    CHECK (consent_type IN ('TERMS', 'PRIVACY', 'SENSITIVE', 'GUARDIAN_SHARE'))
);
COMMENT ON TABLE user_consent IS '동의 이력: 필수 3개(이용약관·개인정보·민감정보) + 선택 1개(보호자 공유). 보호자 연결 시 복약자의 GUARDIAN_SHARE 동의를 확인.';
COMMENT ON COLUMN user_consent.id IS 'ID - 대리키';
COMMENT ON COLUMN user_consent.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN user_consent.consent_type IS '동의 항목 - TERMS / PRIVACY / SENSITIVE / GUARDIAN_SHARE';
COMMENT ON COLUMN user_consent.terms_version IS '약관 버전';
COMMENT ON COLUMN user_consent.is_agreed IS '동의 여부';
COMMENT ON COLUMN user_consent.agreed_at IS '동의·변경 일시';
CREATE INDEX ix_user_consent_device_user_id ON user_consent (device_user_id);

-- 질환 코드
CREATE TABLE disease (
    code VARCHAR(30) PRIMARY KEY,
    name VARCHAR(50) NOT NULL,
    is_common BOOLEAN NOT NULL DEFAULT false,
    display_order SMALLINT NOT NULL DEFAULT 0
);
COMMENT ON TABLE disease IS '질환 코드: 온보딩 질환 칩 16개(12/11)와 질환 주의 관계(drug_caution)가 같은 코드를 씀. 시드: data/seed/seed_common.sql';
COMMENT ON COLUMN disease.code IS '질환 코드 - 예: HYPERTENSION';
COMMENT ON COLUMN disease.name IS '질환명 - 예: 고혈압';
COMMENT ON COLUMN disease.is_common IS '온보딩 칩 노출 - 온보딩 칩 16개';
COMMENT ON COLUMN disease.display_order IS '표시 순서';

-- 사용자 질환
CREATE TABLE user_disease (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    disease_code VARCHAR(30) NOT NULL REFERENCES disease(code) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (device_user_id, disease_code)
);
COMMENT ON TABLE user_disease IS '사용자 질환: 앓고 있는 질환. 온보딩 칩 16개 중에서만 고름 (직접 입력 없음, 12/11). 연결된 보호자에게 공개.';
COMMENT ON COLUMN user_disease.id IS 'ID - 대리키';
COMMENT ON COLUMN user_disease.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN user_disease.disease_code IS '질환 코드 - 온보딩 칩에서 고른 질환';
COMMENT ON COLUMN user_disease.created_at IS '생성 일시';
CREATE INDEX ix_user_disease_device_user_id ON user_disease (device_user_id);
CREATE INDEX ix_user_disease_disease_code ON user_disease (disease_code);

-- 식품 알레르기 분류
CREATE TABLE allergen_group (
    code VARCHAR(30) PRIMARY KEY,
    name VARCHAR(50) NOT NULL
);
COMMENT ON TABLE allergen_group IS '식품 알레르기 분류: 식품 알레르기 칩과 영양제 원재료 매핑이 같은 코드를 씀 (22개). 칩 갑각류(새우·게)는 CRAB·SHRIMP 두 행, 굴은 OYSTER (12/11)';
COMMENT ON COLUMN allergen_group.code IS '분류 코드 - 예: OYSTER, SOY, CRAB';
COMMENT ON COLUMN allergen_group.name IS '분류명 - 예: 굴';

-- DUR 성분
CREATE TABLE dur_ingredient (
    ingredient_code VARCHAR(20) PRIMARY KEY,
    name_kr VARCHAR(200) NOT NULL,
    name_en VARCHAR(200),
    series_name VARCHAR(100)
);
COMMENT ON TABLE dur_ingredient IS 'DUR 성분: DUR 성분정보 API의 성분(D코드). Neo4j 성분 노드의 원본.';
COMMENT ON COLUMN dur_ingredient.ingredient_code IS 'DUR 성분 코드(D코드) - INGR_CODE';
COMMENT ON COLUMN dur_ingredient.name_kr IS '성분명(한글)';
COMMENT ON COLUMN dur_ingredient.name_en IS '성분명(영문)';
COMMENT ON COLUMN dur_ingredient.series_name IS '계열명 - SERS_NAME';

-- 사용자 알레르기
CREATE TABLE user_allergy (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    allergy_type VARCHAR(10) NOT NULL,
    input_name VARCHAR(100) NOT NULL,
    ingredient_code VARCHAR(20) REFERENCES dur_ingredient(ingredient_code) ON DELETE SET NULL,
    atc_code VARCHAR(10),
    allergen_group_code VARCHAR(30) REFERENCES allergen_group(code) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (allergy_type IN ('DRUG', 'FOOD')),
    CHECK (allergy_type <> 'FOOD' OR allergen_group_code IS NOT NULL)
);
COMMENT ON TABLE user_allergy IS '사용자 알레르기: 약 알레르기는 DUR 성분·ATC 계열로, 식품 알레르기는 분류 코드로 매칭. 같은 성분·같은 계열·원재료 경고에 씀.';
COMMENT ON COLUMN user_allergy.id IS 'ID - 대리키';
COMMENT ON COLUMN user_allergy.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN user_allergy.allergy_type IS '종류 - DRUG / FOOD';
COMMENT ON COLUMN user_allergy.input_name IS '입력 이름 - 고른 칩 이름 (예: 페니실린계 항생제, 갑각류(새우·게)). 약·식품 알레르기 모두 칩에서만 고름 (직접 입력 없음, 12/11)';
COMMENT ON COLUMN user_allergy.ingredient_code IS 'DUR 성분 코드 - 약 알레르기 매칭 결과';
COMMENT ON COLUMN user_allergy.atc_code IS 'ATC 계열 - 같은 계열 경고용 앞자리. 항생제·조영제 칩만 (예: J01C). 소염진통제는 ATC 없이 DUR 계열명으로 판단 (12/11)';
COMMENT ON COLUMN user_allergy.allergen_group_code IS '식품 알레르기 분류';
COMMENT ON COLUMN user_allergy.created_at IS '생성 일시';
CREATE INDEX ix_user_allergy_device_user_id ON user_allergy (device_user_id);
CREATE INDEX ix_user_allergy_ingredient_code ON user_allergy (ingredient_code);
CREATE INDEX ix_user_allergy_allergen_group_code ON user_allergy (allergen_group_code);

-- 수술 이력
CREATE TABLE user_surgery (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    surgery_name VARCHAR(100) NOT NULL,
    surgery_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE user_surgery IS '수술 이력: 지난 수술 이력. 보호자에게 공개.';
COMMENT ON COLUMN user_surgery.id IS 'ID - 대리키';
COMMENT ON COLUMN user_surgery.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN user_surgery.surgery_name IS '수술명';
COMMENT ON COLUMN user_surgery.surgery_date IS '수술 일자 - 모르면 NULL';
COMMENT ON COLUMN user_surgery.created_at IS '생성 일시';
CREATE INDEX ix_user_surgery_device_user_id ON user_surgery (device_user_id);

-- 시술·수술 일정
CREATE TABLE procedure_schedule (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    procedure_type VARCHAR(100) NOT NULL,
    scheduled_date DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE procedure_schedule IS '시술·수술 일정: 앞으로 받을 시술·수술. 앱은 약을 멈출지 판단하지 않고 기록만 (알림 자동 중지 없음).';
COMMENT ON COLUMN procedure_schedule.id IS 'ID - 대리키';
COMMENT ON COLUMN procedure_schedule.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN procedure_schedule.procedure_type IS '종류 - 예: 대장 내시경';
COMMENT ON COLUMN procedure_schedule.scheduled_date IS '예정일';
COMMENT ON COLUMN procedure_schedule.created_at IS '생성 일시';
CREATE INDEX ix_procedure_schedule_device_user_id ON procedure_schedule (device_user_id);

-- 의약품 (허가정보)
CREATE TABLE drug (
    item_seq VARCHAR(9) PRIMARY KEY,
    item_name VARCHAR(500) NOT NULL,
    item_name_norm VARCHAR(300) NOT NULL,
    entp_name VARCHAR(200),
    etc_otc VARCHAR(5) NOT NULL,
    atc_code VARCHAR(10),
    edi_code VARCHAR(300),
    material_name TEXT,
    efficacy_doc TEXT,
    usage_doc TEXT,
    caution_doc TEXT,
    permit_status VARCHAR(20),
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (etc_otc IN ('ETC', 'OTC'))
);
COMMENT ON TABLE drug IS '의약품 (허가정보): 식약처 의약품 제품 허가정보 42,690건. 처방약·일반의약품 공통 기준. e약은요·DUR 품목·낱알식별이 모두 item_seq로 연결.';
COMMENT ON COLUMN drug.item_seq IS '품목기준코드 - ITEM_SEQ';
COMMENT ON COLUMN drug.item_name IS '품목명 - 예: 노바스크정5밀리그램(암로디핀베실산염)';
COMMENT ON COLUMN drug.item_name_norm IS '정규화 품목명 - mg↔밀리그램, 괄호·띄어쓰기 제거 → pg_trgm';
COMMENT ON COLUMN drug.entp_name IS '업체명';
COMMENT ON COLUMN drug.etc_otc IS '전문/일반 - ETC / OTC (증상 문의는 OTC만)';
COMMENT ON COLUMN drug.atc_code IS 'ATC 코드 - 알레르기 계열·영양제-약 주의';
COMMENT ON COLUMN drug.edi_code IS '보험 EDI 코드 - 심평원 DUR 파일 연결(보조)';
COMMENT ON COLUMN drug.material_name IS '성분·함량 원문 - MATERIAL_NAME';
COMMENT ON COLUMN drug.efficacy_doc IS '효능 문서 - EE_DOC_DATA 파싱 (처방약 약 상세)';
COMMENT ON COLUMN drug.usage_doc IS '용법 문서 - UD_DOC_DATA 파싱';
COMMENT ON COLUMN drug.caution_doc IS '주의사항 문서 - NB_DOC_DATA 파싱';
COMMENT ON COLUMN drug.permit_status IS '허가 상태 - CANCEL_NAME (정상 / 유효기간만료 / 취하 / 폐업 / 취소 등). 검색 문서는 정상만 (12/18)';
COMMENT ON COLUMN drug.loaded_at IS '적재 일시';
CREATE INDEX ix_drug_name_trgm ON drug USING gin (item_name_norm gin_trgm_ops);
-- 이름 검색(REG-10) 오타 보정용. 자모로 풀어 가까운 순으로 찾는다 (12/21)
CREATE INDEX ix_drug_name_nfd_trgm ON drug USING gist (normalize(item_name_norm, NFD) gist_trgm_ops);
CREATE INDEX ix_drug_atc ON drug (atc_code);

-- 처방 묶음
CREATE TABLE prescription (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    prescription_name VARCHAR(50) NOT NULL,
    dispensed_date DATE,
    registered_by_id BIGINT REFERENCES device_user(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE prescription IS '처방 묶음: 약봉투 한 장 = 처방 하나. 처방 이름(감기약·혈압약)으로 체크리스트·약 서랍에서 묶음. 병원명과 약봉투 사진은 저장하지 않음.';
COMMENT ON COLUMN prescription.id IS 'ID - 대리키';
COMMENT ON COLUMN prescription.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN prescription.prescription_name IS '처방 이름 - 예: 감기약';
COMMENT ON COLUMN prescription.dispensed_date IS '조제일자 - 약봉투에서 인식';
COMMENT ON COLUMN prescription.registered_by_id IS '등록한 사용자 - 본인이 아니면 보호자. 등록자 탈퇴 시 NULL';
COMMENT ON COLUMN prescription.created_at IS '생성 일시';
CREATE INDEX ix_prescription_device_user_id ON prescription (device_user_id);
CREATE INDEX ix_prescription_registered_by_id ON prescription (registered_by_id);

-- 영양제 (C003)
CREATE TABLE supplement (
    report_no VARCHAR(20) PRIMARY KEY,
    product_name VARCHAR(300) NOT NULL,
    company_name VARCHAR(200),
    intake_method TEXT,
    caution TEXT,
    raw_materials TEXT,
    standard_spec TEXT,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE supplement IS '영양제 (C003): 식품안전나라 건강기능식품 품목제조신고. 영양제 등록은 화면만이라 시연 제품만 넣어도 됨.';
COMMENT ON COLUMN supplement.report_no IS '품목보고번호 - PRDLST_REPORT_NO';
COMMENT ON COLUMN supplement.product_name IS '제품명';
COMMENT ON COLUMN supplement.company_name IS '업체명';
COMMENT ON COLUMN supplement.intake_method IS '섭취 방법';
COMMENT ON COLUMN supplement.caution IS '주의사항';
COMMENT ON COLUMN supplement.raw_materials IS '원재료명 - RAWMTRL_NM';
COMMENT ON COLUMN supplement.standard_spec IS '기준규격 원문 - STDR_STND (함량 파싱 원본)';
COMMENT ON COLUMN supplement.loaded_at IS '적재 일시';

-- 내 약
CREATE TABLE medication (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    prescription_id BIGINT REFERENCES prescription(id) ON DELETE CASCADE,
    medication_type VARCHAR(15) NOT NULL,
    item_seq VARCHAR(9) REFERENCES drug(item_seq) ON DELETE RESTRICT,
    supplement_report_no VARCHAR(20) REFERENCES supplement(report_no) ON DELETE RESTRICT,
    display_name VARCHAR(200) NOT NULL,
    recognized_name VARCHAR(200),
    is_name_corrected BOOLEAN NOT NULL DEFAULT false,
    dose_amount NUMERIC(6,2) NOT NULL,
    dose_unit VARCHAR(20) NOT NULL,
    daily_frequency SMALLINT,
    total_days SMALLINT,
    duration_type VARCHAR(15) NOT NULL,
    first_dose_slot VARCHAR(10),
    start_date DATE NOT NULL,
    end_date DATE,
    medication_status VARCHAR(15) NOT NULL DEFAULT 'ACTIVE',
    stopped_at TIMESTAMPTZ,
    registration_channel VARCHAR(10) NOT NULL,
    registered_by_id BIGINT REFERENCES device_user(id) ON DELETE SET NULL,
    restarted_from_id BIGINT REFERENCES medication(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (medication_type IN ('PRESCRIPTION', 'OTC', 'SUPPLEMENT')),
    CHECK (duration_type IN ('TODAY', 'THREE_DAYS', 'CUSTOM', 'CONTINUOUS', 'AS_NEEDED')),
    CHECK (medication_status IN ('ACTIVE', 'COMPLETED', 'STOPPED')),
    CHECK (registration_channel IN ('ENVELOPE', 'SEARCH', 'CHAT', 'SEED')),
    CHECK (first_dose_slot IS NULL OR first_dose_slot IN ('BREAKFAST', 'LUNCH', 'DINNER', 'BEDTIME')),
    CHECK ((medication_type = 'SUPPLEMENT' AND supplement_report_no IS NOT NULL AND item_seq IS NULL) OR (medication_type <> 'SUPPLEMENT' AND item_seq IS NOT NULL AND supplement_report_no IS NULL)),
    CHECK (prescription_id IS NULL OR medication_type = 'PRESCRIPTION'),
    CHECK ((duration_type IN ('CONTINUOUS', 'AS_NEEDED')) = (end_date IS NULL)),
    CHECK (end_date IS NULL OR end_date BETWEEN start_date AND start_date + 89),
    CHECK (dose_amount > 0),
    CHECK ((medication_status = 'STOPPED') = (stopped_at IS NOT NULL)),
    CHECK (restarted_from_id IS NULL OR restarted_from_id <> id)
);
COMMENT ON TABLE medication IS '내 약: 약 서랍의 약 하나. 처방약·일반의약품은 허가정보(item_seq), 영양제는 C003 품목보고번호에 연결. ''확인 필요'' 약은 item_seq 없이 저장할 수 없음(CHECK). 중단·기간 종료 약은 화면에서 숨기고 기록은 남김.';
COMMENT ON COLUMN medication.id IS '내 약 ID - 대리키';
COMMENT ON COLUMN medication.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN medication.prescription_id IS '처방 묶음 ID - 처방약만';
COMMENT ON COLUMN medication.medication_type IS '약 구분 - PRESCRIPTION / OTC / SUPPLEMENT (서랍 탭)';
COMMENT ON COLUMN medication.item_seq IS '품목기준코드 - 처방약·일반의약품';
COMMENT ON COLUMN medication.supplement_report_no IS '품목보고번호 - 영양제 (시드)';
COMMENT ON COLUMN medication.display_name IS '표시 이름 - 허가 품목명·제품명';
COMMENT ON COLUMN medication.recognized_name IS '약봉투 표기 - 인식 원문 (예: 노바스크정5mg)';
COMMENT ON COLUMN medication.is_name_corrected IS '이름 고침 - DB 대조로 고친 약';
COMMENT ON COLUMN medication.dose_amount IS '1회 복용량 - 일반의약품은 허가 용법 범위 안';
COMMENT ON COLUMN medication.dose_unit IS '단위 - 정 / 캡슐 / 포 / mL';
COMMENT ON COLUMN medication.daily_frequency IS '하루 횟수 - 필요할 때만은 NULL';
COMMENT ON COLUMN medication.total_days IS '투약 일수 - 약봉투 값 (기간 기본값)';
COMMENT ON COLUMN medication.duration_type IS '복용 기간 - TODAY / THREE_DAYS(오늘 포함) / CUSTOM(1~90일) / CONTINUOUS / AS_NEEDED';
COMMENT ON COLUMN medication.first_dose_slot IS '첫 복용 시점 - 처방약: BREAKFAST / LUNCH / DINNER / BEDTIME';
COMMENT ON COLUMN medication.start_date IS '시작일';
COMMENT ON COLUMN medication.end_date IS '종료일 - CONTINUOUS·AS_NEEDED는 NULL';
COMMENT ON COLUMN medication.medication_status IS '상태 - ACTIVE / COMPLETED(기간 종료) / STOPPED(중단)';
COMMENT ON COLUMN medication.stopped_at IS '중단 일시 - 중단 기록 → 남은 알림 중지';
COMMENT ON COLUMN medication.registration_channel IS '등록 경로 - ENVELOPE / SEARCH / CHAT / SEED';
COMMENT ON COLUMN medication.registered_by_id IS '등록한 사용자 - device_user_id와 다르면 ''보호자 등록'' 표시. 등록자 탈퇴 시 NULL';
COMMENT ON COLUMN medication.restarted_from_id IS '다시 먹기 원본 약 - 지난 약 다시 먹기(DRW-05, Should)로 만든 행이면 원본 약 ID. 원본 행은 그대로 둠';
COMMENT ON COLUMN medication.created_at IS '생성 일시';
COMMENT ON COLUMN medication.updated_at IS '수정 일시';
CREATE INDEX ix_medication_device_user_id ON medication (device_user_id);
CREATE INDEX ix_medication_prescription_id ON medication (prescription_id);
CREATE INDEX ix_medication_item_seq ON medication (item_seq);
CREATE INDEX ix_medication_supplement_report_no ON medication (supplement_report_no);
CREATE INDEX ix_medication_registered_by_id ON medication (registered_by_id);
CREATE INDEX ix_medication_restarted_from_id ON medication (restarted_from_id);
CREATE INDEX ix_medication_user_status ON medication (device_user_id, medication_status);

-- 시술 전 멈춤 약
CREATE TABLE procedure_held_medication (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    procedure_schedule_id BIGINT NOT NULL REFERENCES procedure_schedule(id) ON DELETE CASCADE,
    medication_id BIGINT NOT NULL REFERENCES medication(id) ON DELETE CASCADE,
    hold_start_date DATE NOT NULL,
    hold_end_date DATE NOT NULL,
    UNIQUE (procedure_schedule_id, medication_id),
    CHECK (hold_end_date >= hold_start_date)
);
COMMENT ON TABLE procedure_held_medication IS '시술 전 멈춤 약: 의료진이 멈추라고 한 약과 기간 (SCR-074 약별 멈춤 토글).';
COMMENT ON COLUMN procedure_held_medication.id IS 'ID - 대리키';
COMMENT ON COLUMN procedure_held_medication.procedure_schedule_id IS '시술 일정 ID';
COMMENT ON COLUMN procedure_held_medication.medication_id IS '내 약 ID';
COMMENT ON COLUMN procedure_held_medication.hold_start_date IS '멈춤 시작일';
COMMENT ON COLUMN procedure_held_medication.hold_end_date IS '멈춤 종료일';
CREATE INDEX ix_procedure_held_medication_procedure_schedule_id ON procedure_held_medication (procedure_schedule_id);
CREATE INDEX ix_procedure_held_medication_medication_id ON procedure_held_medication (medication_id);

-- 보호자 초대 코드
CREATE TABLE invite_code (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    code VARCHAR(8) NOT NULL UNIQUE,
    is_fixed BOOLEAN NOT NULL DEFAULT false,
    expires_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE invite_code IS '보호자 초대 코드: 복약자 설정에 보이는 코드. 시연은 시드의 고정 코드(is_fixed), 새로 만들기는 Should.';
COMMENT ON COLUMN invite_code.id IS 'ID - 대리키';
COMMENT ON COLUMN invite_code.owner_id IS '복약자 ID - 코드 주인(복약자)';
COMMENT ON COLUMN invite_code.code IS '초대 코드 - 영문 대문자+숫자';
COMMENT ON COLUMN invite_code.is_fixed IS '고정 코드 - 시연용';
COMMENT ON COLUMN invite_code.expires_at IS '만료 일시 - 고정 코드는 NULL';
COMMENT ON COLUMN invite_code.revoked_at IS '폐기 일시';
COMMENT ON COLUMN invite_code.created_at IS '생성 일시';
CREATE INDEX ix_invite_code_owner_id ON invite_code (owner_id);

-- 보호자 연결
CREATE TABLE guardian_link (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    guardian_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    invite_code_id BIGINT REFERENCES invite_code(id) ON DELETE SET NULL,
    link_status VARCHAR(15) NOT NULL DEFAULT 'CONNECTED',
    connected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    disconnected_at TIMESTAMPTZ,
    disconnected_by_id BIGINT REFERENCES device_user(id) ON DELETE SET NULL,
    CHECK (link_status IN ('CONNECTED', 'DISCONNECTED')),
    CHECK (patient_id <> guardian_id),
    CHECK ((link_status = 'CONNECTED') = (disconnected_at IS NULL))
);
COMMENT ON TABLE guardian_link IS '보호자 연결: 복약자 1 : 보호자 1. CONNECTED 상태에서 복약자·보호자 각각 한 명만 (부분 유니크). 해제는 양쪽 모두 가능, 이력은 남김. 보호자 요청은 서버에서 CONNECTED 확인.';
COMMENT ON COLUMN guardian_link.id IS 'ID - 대리키';
COMMENT ON COLUMN guardian_link.patient_id IS '복약자 ID - 복약자';
COMMENT ON COLUMN guardian_link.guardian_id IS '보호자 ID - 보호자';
COMMENT ON COLUMN guardian_link.invite_code_id IS '사용한 초대 코드';
COMMENT ON COLUMN guardian_link.link_status IS '연결 상태 - CONNECTED / DISCONNECTED (GuardianLinkStatus)';
COMMENT ON COLUMN guardian_link.connected_at IS '연결 일시';
COMMENT ON COLUMN guardian_link.disconnected_at IS '해제 일시';
COMMENT ON COLUMN guardian_link.disconnected_by_id IS '해제한 사용자';
CREATE INDEX ix_guardian_link_patient_id ON guardian_link (patient_id);
CREATE INDEX ix_guardian_link_guardian_id ON guardian_link (guardian_id);
CREATE INDEX ix_guardian_link_invite_code_id ON guardian_link (invite_code_id);
CREATE INDEX ix_guardian_link_disconnected_by_id ON guardian_link (disconnected_by_id);
CREATE UNIQUE INDEX ux_guardian_link_patient ON guardian_link (patient_id) WHERE link_status = 'CONNECTED';
CREATE UNIQUE INDEX ux_guardian_link_guardian ON guardian_link (guardian_id) WHERE link_status = 'CONNECTED';

-- 작성 중 등록
CREATE TABLE registration_draft (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    target_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    draft_source VARCHAR(10) NOT NULL,
    current_step VARCHAR(10) NOT NULL,
    draft_json JSONB NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (device_user_id, target_user_id),
    CHECK (draft_source IN ('ENVELOPE', 'SEARCH')),
    CHECK (current_step IN ('SCR-012', 'SCR-013', 'SCR-014', 'SCR-015', 'SCR-016')),
    CHECK (draft_json ? 'version'),
    CHECK (octet_length(draft_json::text) <= 102400)
);
COMMENT ON TABLE registration_draft IS '작성 중 등록: 등록을 마치기 전에 앱을 닫으면 인식 결과·입력값(텍스트)만 임시 저장. 사진은 저장하지 않음. 작성자 계정에 저장하므로 보호자가 대신 등록하던 중이면 보호자 계정에 남음(확정 12/8). [임시 저장 취소]·[새로 등록]·등록 완료·만료·탈퇴 시 행 삭제. 이 데이터로는 일정·알림을 만들지 않음.';
COMMENT ON COLUMN registration_draft.id IS 'ID - 대리키';
COMMENT ON COLUMN registration_draft.device_user_id IS '사용자 ID - 작성자 = 임시 저장 소유자 (대신 등록 중이면 보호자)';
COMMENT ON COLUMN registration_draft.target_user_id IS '등록 대상 계정 - 약이 들어갈 계정. 본인 등록이면 device_user_id와 같음 (REG-03 요청의 targetUserId가 null이면 서버가 본인 ID로 채움)';
COMMENT ON COLUMN registration_draft.draft_source IS '시작 경로 - ENVELOPE(약봉투) / SEARCH(이름 검색)';
COMMENT ON COLUMN registration_draft.current_step IS '재개 화면 - SCR-012 / SCR-013 / SCR-014 / SCR-015 / SCR-016 (모든 단계에서 이어서 하기, 12/9). SCR-015 이후에서 이어서 하면 등록 전 확인을 다시 함';
COMMENT ON COLUMN registration_draft.draft_json IS '작성 내용 - REG-03 형식 version 1 (envelope / search / schedule). 마스킹된 텍스트만, 사진·확인 토큰 없음, 100KB 이하';
COMMENT ON COLUMN registration_draft.expires_at IS '보관 만료 - 마지막 저장 + 1시간 (저장할 때마다 다시 잡음, 12/9). 10분마다 지난 행 삭제';
COMMENT ON COLUMN registration_draft.created_at IS '생성 일시';
COMMENT ON COLUMN registration_draft.updated_at IS '수정 일시';
CREATE INDEX ix_registration_draft_device_user_id ON registration_draft (device_user_id);
CREATE INDEX ix_registration_draft_target_user_id ON registration_draft (target_user_id);
CREATE INDEX ix_registration_draft_expires ON registration_draft (expires_at);

-- 복용 시간 규칙
CREATE TABLE medication_schedule (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    medication_id BIGINT NOT NULL REFERENCES medication(id) ON DELETE CASCADE,
    timing_type VARCHAR(15) NOT NULL,
    slot_type VARCHAR(10) NOT NULL,
    offset_minutes SMALLINT NOT NULL DEFAULT 0,
    UNIQUE (medication_id, slot_type),
    CHECK (timing_type IN ('AFTER_MEAL', 'BEFORE_MEAL', 'BEDTIME')),
    CHECK (slot_type IN ('BREAKFAST', 'LUNCH', 'DINNER', 'BEDTIME')),
    CHECK (offset_minutes IN (0, 30, 60)),
    CHECK ((timing_type = 'BEDTIME') = (slot_type = 'BEDTIME'))
);
COMMENT ON TABLE medication_schedule IS '복용 시간 규칙: 약의 복용 시점. 식후·식전·취침 전만 저장 (시간 간격·시각 지정은 화면만). 식사 하나당 한 행. 알림 시각 = 사용자 식사·취침 시간 ± offset. 필요할 때만(AS_NEEDED) 약은 행이 없음.';
COMMENT ON COLUMN medication_schedule.id IS 'ID - 대리키';
COMMENT ON COLUMN medication_schedule.medication_id IS '내 약 ID';
COMMENT ON COLUMN medication_schedule.timing_type IS '복용 시점 - AFTER_MEAL / BEFORE_MEAL / BEDTIME';
COMMENT ON COLUMN medication_schedule.slot_type IS '시간대 - BREAKFAST / LUNCH / DINNER / BEDTIME';
COMMENT ON COLUMN medication_schedule.offset_minutes IS '간격(분) - 0 / 30 / 60 (식후는 +, 식전·취침 전은 −)';
CREATE INDEX ix_medication_schedule_medication_id ON medication_schedule (medication_id);

-- 복용 회차
CREATE TABLE dose_slot (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    slot_date DATE NOT NULL,
    slot_type VARCHAR(10) NOT NULL,
    scheduled_at TIMESTAMPTZ NOT NULL,
    alarm_step SMALLINT NOT NULL DEFAULT 0,
    next_alarm_at TIMESTAMPTZ,
    guardian_notified_at TIMESTAMPTZ,
    missed_processed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (device_user_id, scheduled_at),
    CHECK (slot_type IN ('BREAKFAST', 'LUNCH', 'DINNER', 'BEDTIME')),
    CHECK (alarm_step BETWEEN 0 AND 4)
);
COMMENT ON TABLE dose_slot IS '복용 회차: 같은 시각에 먹는 약 묶음 = 알림 하나 = 체크리스트 하나 (/api/slots/{slotId}/take). 재알림 단계와 시각만 관리하고, 복용 상태는 약마다 dose_record가 가짐. 스케줄러는 next_alarm_at만 보고 움직임.';
COMMENT ON COLUMN dose_slot.id IS '회차 ID - 대리키';
COMMENT ON COLUMN dose_slot.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN dose_slot.slot_date IS '복용 날짜';
COMMENT ON COLUMN dose_slot.slot_type IS '시간대 - BREAKFAST / LUNCH / DINNER / BEDTIME';
COMMENT ON COLUMN dose_slot.scheduled_at IS '첫 알림 시각 - 예: 점심 12:30 + 식후 30분 = 13:00';
COMMENT ON COLUMN dose_slot.alarm_step IS '보낸 알림 단계 - 0=전, 1=첫 알림, 2=+15분, 3=+30분, 4=+60분(마지막)';
COMMENT ON COLUMN dose_slot.next_alarm_at IS '다음 처리 시각 - 다음 재알림 또는 미복용 처리(+75분). 끝나면 NULL';
COMMENT ON COLUMN dose_slot.guardian_notified_at IS '보호자 미확인 알림 일시 - 첫 알림 + 30분';
COMMENT ON COLUMN dose_slot.missed_processed_at IS '미복용 처리 일시 - 첫 알림 + 75분 (마지막 + 15분)';
COMMENT ON COLUMN dose_slot.created_at IS '생성 일시';
CREATE INDEX ix_dose_slot_device_user_id ON dose_slot (device_user_id);
CREATE INDEX ix_dose_slot_due ON dose_slot (next_alarm_at) WHERE next_alarm_at IS NOT NULL;
CREATE INDEX ix_dose_slot_user_date ON dose_slot (device_user_id, slot_date);

-- 복용 기록
CREATE TABLE dose_record (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    medication_id BIGINT NOT NULL REFERENCES medication(id) ON DELETE CASCADE,
    dose_slot_id BIGINT REFERENCES dose_slot(id) ON DELETE CASCADE,
    dose_status VARCHAR(10) NOT NULL DEFAULT 'SCHEDULED',
    meal_taken BOOLEAN,
    dose_amount NUMERIC(6,2) NOT NULL,
    dose_unit VARCHAR(20) NOT NULL,
    taken_at TIMESTAMPTZ,
    checked_at TIMESTAMPTZ,
    checked_via VARCHAR(15),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (dose_slot_id, medication_id),
    CHECK (dose_status IN ('SCHEDULED', 'REMINDING', 'TAKEN', 'MISSED', 'NOT_TAKEN')),
    CHECK (checked_via IS NULL OR checked_via IN ('CHECKLIST', 'PAST_CARD', 'CHAT', 'DRAWER', 'TODAY', 'SEED')),
    CHECK (dose_slot_id IS NOT NULL OR dose_status = 'TAKEN'),
    CHECK (dose_status <> 'TAKEN' OR taken_at IS NOT NULL)
);
COMMENT ON TABLE dose_record IS '복용 기록: 회차 안의 약 하나. 상태는 정책정의서 DoseStatus 그대로. 식사 여부도 정책대로 기록마다 저장 (화면엔 안 보임). 복용량을 스냅샷으로 남겨 나중에 용량을 바꿔도 과거 기록 유지. 필요할 때만 복용은 회차 없이 TAKEN으로 기록.';
COMMENT ON COLUMN dose_record.id IS 'ID - 대리키';
COMMENT ON COLUMN dose_record.device_user_id IS '사용자 ID - 조회용 중복 저장 (캘린더·복용률)';
COMMENT ON COLUMN dose_record.medication_id IS '내 약 ID';
COMMENT ON COLUMN dose_record.dose_slot_id IS '회차 ID - 필요할 때만 복용은 NULL';
COMMENT ON COLUMN dose_record.dose_status IS '복용 상태 - SCHEDULED / REMINDING / TAKEN / MISSED / NOT_TAKEN';
COMMENT ON COLUMN dose_record.meal_taken IS '식사 여부 - true=식사함 / false=식사 안 함 / NULL=체크 전';
COMMENT ON COLUMN dose_record.dose_amount IS '복용량 - 당시 1회 복용량 스냅샷. 추가 복용 계산';
COMMENT ON COLUMN dose_record.dose_unit IS '단위 - 스냅샷';
COMMENT ON COLUMN dose_record.taken_at IS '복용 일시';
COMMENT ON COLUMN dose_record.checked_at IS '체크·정정 일시';
COMMENT ON COLUMN dose_record.checked_via IS '체크 경로 - CHECKLIST / PAST_CARD / CHAT / DRAWER / TODAY / SEED';
COMMENT ON COLUMN dose_record.created_at IS '생성 일시';
COMMENT ON COLUMN dose_record.updated_at IS '수정 일시';
CREATE INDEX ix_dose_record_device_user_id ON dose_record (device_user_id);
CREATE INDEX ix_dose_record_medication_id ON dose_record (medication_id);
CREATE INDEX ix_dose_record_dose_slot_id ON dose_record (dose_slot_id);
CREATE INDEX ix_dose_record_user_taken ON dose_record (device_user_id, taken_at);
CREATE INDEX ix_dose_record_medication ON dose_record (medication_id, dose_status);

-- 알림
CREATE TABLE alarm (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    receiver_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    sender_id BIGINT REFERENCES device_user(id) ON DELETE SET NULL,
    dose_slot_id BIGINT NOT NULL REFERENCES dose_slot(id) ON DELETE CASCADE,
    guardian_link_id BIGINT REFERENCES guardian_link(id) ON DELETE CASCADE,
    alarm_type VARCHAR(20) NOT NULL,
    alarm_step SMALLINT,
    deliver_at TIMESTAMPTZ NOT NULL,
    delivered_at TIMESTAMPTZ,
    response VARCHAR(10),
    responded_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (alarm_type IN ('DOSE', 'GUARDIAN_UNCHECKED', 'GUARDIAN_MISSED', 'NUDGE')),
    CHECK (response IS NULL OR response IN ('TAKE', 'SNOOZE')),
    CHECK (alarm_type <> 'DOSE' OR alarm_step BETWEEN 1 AND 4),
    CHECK (NOT (alarm_step = 4 AND response = 'SNOOZE')),
    CHECK ((alarm_type = 'NUDGE') = (sender_id IS NOT NULL)),
    CHECK ((alarm_type = 'DOSE') = (guardian_link_id IS NULL))
);
COMMENT ON TABLE alarm IS '알림: 앱이 30초마다 가져가는 알림 큐 (ALM-01 조회, ALM-02 미루기, ALM-04 표시 확인). 복용 알림, 보호자 미확인·미복용 알림, 알림 한 번 더를 한 테이블로. 조회는 응답 안 한 알림 중 회차마다 가장 최근 1개만 돌려줌 (12/9).';
COMMENT ON COLUMN alarm.id IS '알림 ID - 대리키';
COMMENT ON COLUMN alarm.receiver_id IS '수신자 ID - 받는 사람';
COMMENT ON COLUMN alarm.sender_id IS '보낸 보호자 - 알림 한 번 더';
COMMENT ON COLUMN alarm.dose_slot_id IS '회차 ID';
COMMENT ON COLUMN alarm.guardian_link_id IS '보호자 연결 ID - 보호자 관련 알림(GUARDIAN_UNCHECKED·GUARDIAN_MISSED·NUDGE)이 나온 연결. 이 연결이 CONNECTED일 때만 돌려줌 → 해제 후 다시 연결해도 옛 알림이 되살아나지 않음 (ALM-01)';
COMMENT ON COLUMN alarm.alarm_type IS '알림 종류 - DOSE / GUARDIAN_UNCHECKED / GUARDIAN_MISSED / NUDGE';
COMMENT ON COLUMN alarm.alarm_step IS '단계 - DOSE의 1~4 (마지막 4는 미루기 없음)';
COMMENT ON COLUMN alarm.deliver_at IS '표시 시각';
COMMENT ON COLUMN alarm.delivered_at IS '전달 일시 - 앱이 화면에 처음 띄운 시각. 조회(ALM-01)가 아니라 표시 후 ALM-04로 기록, 첫 기록만 남김 (12/9)';
COMMENT ON COLUMN alarm.response IS '응답 - TAKE(먹었어요) / SNOOZE(미룰게요)';
COMMENT ON COLUMN alarm.responded_at IS '응답 일시';
COMMENT ON COLUMN alarm.created_at IS '생성 일시';
CREATE INDEX ix_alarm_receiver_id ON alarm (receiver_id);
CREATE INDEX ix_alarm_sender_id ON alarm (sender_id);
CREATE INDEX ix_alarm_dose_slot_id ON alarm (dose_slot_id);
CREATE INDEX ix_alarm_guardian_link_id ON alarm (guardian_link_id);
CREATE INDEX ix_alarm_pending ON alarm (receiver_id, dose_slot_id, deliver_at DESC) WHERE responded_at IS NULL;

-- 상담 세션
CREATE TABLE chat_session (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_user_id BIGINT NOT NULL REFERENCES device_user(id) ON DELETE CASCADE,
    topic VARCHAR(20) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_message_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL,
    CHECK (topic IN ('MANAGE_MED', 'RECORD_DOSE', 'COMBINATION', 'EXTRA_DOSE', 'SYMPTOM', 'OTHER'))
);
COMMENT ON TABLE chat_session IS '상담 세션: 질문 주제 하나 = 세션 하나. 보호자는 볼 수 없음. 상담 대화는 1년 보관 (마지막 메시지 기준).';
COMMENT ON COLUMN chat_session.id IS 'ID - 대리키';
COMMENT ON COLUMN chat_session.device_user_id IS '사용자 ID - 소유 사용자';
COMMENT ON COLUMN chat_session.topic IS '질문 주제 - MANAGE_MED / RECORD_DOSE / COMBINATION / EXTRA_DOSE / SYMPTOM / OTHER';
COMMENT ON COLUMN chat_session.started_at IS '시작 일시';
COMMENT ON COLUMN chat_session.last_message_at IS '마지막 메시지 일시';
COMMENT ON COLUMN chat_session.expires_at IS '보관 만료 - 마지막 메시지 + 1년 (확정 12/8). 삭제 배치가 이 값으로 세션·메시지 삭제';
CREATE INDEX ix_chat_session_device_user_id ON chat_session (device_user_id);
CREATE INDEX ix_chat_session_expires ON chat_session (expires_at);

-- 상담 메시지
CREATE TABLE chat_message (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_session_id BIGINT NOT NULL REFERENCES chat_session(id) ON DELETE CASCADE,
    role VARCHAR(10) NOT NULL,
    content TEXT NOT NULL,
    intent VARCHAR(40),
    response_type VARCHAR(15),
    sources JSONB,
    trace_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (role IN ('USER', 'ASSISTANT')),
    CHECK (response_type IS NULL OR response_type IN ('ANSWER', 'NO_EVIDENCE', 'REFUSAL', 'EMERGENCY', 'OFF_TOPIC', 'ACTION_CARD'))
);
COMMENT ON TABLE chat_message IS '상담 메시지: 마스킹된 텍스트만 저장. 응답 유형(거절·119 안내·근거 없음)과 출처를 남겨 거절률 실험·Langfuse와 연결.';
COMMENT ON COLUMN chat_message.id IS 'ID - 대리키';
COMMENT ON COLUMN chat_message.chat_session_id IS '세션 ID';
COMMENT ON COLUMN chat_message.role IS '발화자 - USER / ASSISTANT';
COMMENT ON COLUMN chat_message.content IS '내용 - 개인정보 마스킹 후';
COMMENT ON COLUMN chat_message.intent IS '분류된 의도';
COMMENT ON COLUMN chat_message.response_type IS '응답 유형 - ANSWER / NO_EVIDENCE / REFUSAL / EMERGENCY / OFF_TOPIC / ACTION_CARD';
COMMENT ON COLUMN chat_message.sources IS '출처 - [{itemSeq, sourceType, section}]';
COMMENT ON COLUMN chat_message.trace_id IS 'Langfuse 추적 ID';
COMMENT ON COLUMN chat_message.created_at IS '생성 일시';
CREATE INDEX ix_chat_message_chat_session_id ON chat_message (chat_session_id);
CREATE INDEX ix_chat_message_session ON chat_message (chat_session_id, created_at);

-- 상담 확인 카드
CREATE TABLE chat_action (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_message_id BIGINT NOT NULL REFERENCES chat_message(id) ON DELETE CASCADE,
    action_type VARCHAR(20) NOT NULL,
    medication_id BIGINT REFERENCES medication(id) ON DELETE CASCADE,
    payload JSONB NOT NULL,
    action_status VARCHAR(10) NOT NULL DEFAULT 'PENDING',
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (action_type IN ('REGISTER_MEDICATION', 'RECORD_DOSE', 'CORRECT_DOSE', 'UPDATE_MEDICATION', 'STOP_MEDICATION')),
    CHECK (action_status IN ('PENDING', 'CONFIRMED', 'REJECTED', 'EXPIRED')),
    CHECK ((action_status = 'PENDING') = (decided_at IS NULL))
);
COMMENT ON TABLE chat_action IS '상담 확인 카드: AI가 제안한 저장 작업. 사용자가 확인 카드에서 확인해야만 실제 데이터에 반영 (POST /api/chat/actions/{id}/confirm). 등록·복용 체크·정정·약 수정·중단 공통. (12/14: 부작용 기록 없음)';
COMMENT ON COLUMN chat_action.id IS '확인 카드 ID - 대리키';
COMMENT ON COLUMN chat_action.chat_message_id IS '제안한 메시지';
COMMENT ON COLUMN chat_action.action_type IS '작업 종류 - REGISTER_MEDICATION / RECORD_DOSE / CORRECT_DOSE / UPDATE_MEDICATION / STOP_MEDICATION';
COMMENT ON COLUMN chat_action.medication_id IS '대상 약 - 등록 전에는 NULL';
COMMENT ON COLUMN chat_action.payload IS '바꿀 내용 - 종류별 구조로 바뀌기 전(before)·후(after) 값 (12/14). 만료는 칸 없이 created_at + 10분으로 계산';
COMMENT ON COLUMN chat_action.action_status IS '상태 - PENDING / CONFIRMED / REJECTED / EXPIRED';
COMMENT ON COLUMN chat_action.decided_at IS '확인·거절 일시';
COMMENT ON COLUMN chat_action.created_at IS '생성 일시';
CREATE INDEX ix_chat_action_chat_message_id ON chat_action (chat_message_id);
CREATE INDEX ix_chat_action_medication_id ON chat_action (medication_id);

-- e약은요
CREATE TABLE drug_easy_info (
    item_seq VARCHAR(9) PRIMARY KEY REFERENCES drug(item_seq) ON DELETE CASCADE,
    efcy TEXT NOT NULL,
    use_method TEXT NOT NULL,
    atpn_warn TEXT,
    atpn TEXT,
    intrc TEXT,
    se TEXT,
    deposit_method TEXT,
    update_de DATE
);
COMMENT ON TABLE drug_easy_info IS 'e약은요: 일반의약품 4,759건 쉬운 설명. 일반의약품 약 상세·RAG 원문·상호작용 문장 검색.';
COMMENT ON COLUMN drug_easy_info.item_seq IS '품목기준코드';
COMMENT ON COLUMN drug_easy_info.efcy IS '효능 - efcyQesitm';
COMMENT ON COLUMN drug_easy_info.use_method IS '사용법 - useMethodQesitm';
COMMENT ON COLUMN drug_easy_info.atpn_warn IS '경고 - atpnWarnQesitm';
COMMENT ON COLUMN drug_easy_info.atpn IS '주의사항 - atpnQesitm (음주 문구 28%)';
COMMENT ON COLUMN drug_easy_info.intrc IS '상호작용 - intrcQesitm (69%)';
COMMENT ON COLUMN drug_easy_info.se IS '부작용 - seQesitm';
COMMENT ON COLUMN drug_easy_info.deposit_method IS '보관법';
COMMENT ON COLUMN drug_easy_info.update_de IS '원본 수정일';

-- 낱알식별
CREATE TABLE drug_pill (
    item_seq VARCHAR(9) PRIMARY KEY REFERENCES drug(item_seq) ON DELETE CASCADE,
    item_name VARCHAR(300) NOT NULL,
    print_front VARCHAR(100),
    print_back VARCHAR(100),
    drug_shape VARCHAR(30),
    color_front VARCHAR(30),
    form_name VARCHAR(50)
);
COMMENT ON TABLE drug_pill IS '낱알식별: 낱알식별 25,530건. 이번 범위에서는 약봉투 이름 대조 보조로만 사용 (낱알 사진 식별은 향후).';
COMMENT ON COLUMN drug_pill.item_seq IS '품목기준코드';
COMMENT ON COLUMN drug_pill.item_name IS '품목명 - 낱알식별 표기';
COMMENT ON COLUMN drug_pill.print_front IS '앞면 표시';
COMMENT ON COLUMN drug_pill.print_back IS '뒷면 표시';
COMMENT ON COLUMN drug_pill.drug_shape IS '모양';
COMMENT ON COLUMN drug_pill.color_front IS '색상';
COMMENT ON COLUMN drug_pill.form_name IS '제형';

-- 제품 성분
CREATE TABLE drug_ingredient (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_seq VARCHAR(9) NOT NULL REFERENCES drug(item_seq) ON DELETE CASCADE,
    mtral_code VARCHAR(20) NOT NULL,
    ingredient_name VARCHAR(300) NOT NULL,
    amount NUMERIC(14,4),
    unit VARCHAR(20),
    per_amount NUMERIC(14,4),
    per_unit VARCHAR(20),
    UNIQUE (item_seq, mtral_code),
    CONSTRAINT drug_ingredient_per_amount_check CHECK ((per_amount IS NULL) = (per_unit IS NULL) AND per_amount > 0)
);
COMMENT ON TABLE drug_ingredient IS '제품 성분: 허가정보 주성분 API. 제품 → 주성분 코드(M코드)·함량. 같은 성분 중복과 오늘 성분 복용량 계산에 씀.';
COMMENT ON COLUMN drug_ingredient.id IS 'ID - 대리키';
COMMENT ON COLUMN drug_ingredient.item_seq IS '품목기준코드';
COMMENT ON COLUMN drug_ingredient.mtral_code IS '주성분 코드(M코드) - MTRAL_CODE';
COMMENT ON COLUMN drug_ingredient.ingredient_name IS '성분명';
COMMENT ON COLUMN drug_ingredient.amount IS '함량';
COMMENT ON COLUMN drug_ingredient.unit IS '함량 단위';
COMMENT ON COLUMN drug_ingredient.per_amount IS '함량의 기준 분량 - MATERIAL_NAME 총량에서 읽음 (1정 → 1, 100mL 중 → 100). 하나로 정할 수 없으면 NULL';
COMMENT ON COLUMN drug_ingredient.per_unit IS '기준 단위 - 정 / 캡슐 / 포 / mL / g / 회';
CREATE INDEX ix_drug_ingredient_item_seq ON drug_ingredient (item_seq);
CREATE INDEX ix_drug_ingredient_mtral ON drug_ingredient (mtral_code);

-- 허가 용법 범위
CREATE TABLE drug_dosage_limit (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_seq VARCHAR(9) NOT NULL REFERENCES drug(item_seq) ON DELETE CASCADE,
    age_from SMALLINT,
    age_to SMALLINT,
    dose_min NUMERIC(8,2) NOT NULL,
    dose_max NUMERIC(8,2) NOT NULL,
    dose_unit VARCHAR(20) NOT NULL,
    freq_min SMALLINT NOT NULL,
    freq_max SMALLINT NOT NULL,
    daily_max NUMERIC(10,2),
    daily_max_unit VARCHAR(20),
    limit_source VARCHAR(15) NOT NULL,
    source_text TEXT,
    CHECK (limit_source IN ('DUR_CAPACITY', 'UD_DOC', 'CALCULATED', 'EASY_DOC', 'EASY_CALCULATED')),
    CHECK (dose_max >= dose_min),
    CHECK (freq_max >= freq_min)
);
COMMENT ON TABLE drug_dosage_limit IS '허가 용법 범위: 일반의약품 1회 용량·하루 횟수 선택 범위와 하루 최대 용량. 하루 최대 용량은 DUR 용량주의 → 용법 문서 → 1회·횟수 최대값 곱 순서로 채움 (정책 5번).';
COMMENT ON COLUMN drug_dosage_limit.id IS 'ID - 대리키';
COMMENT ON COLUMN drug_dosage_limit.item_seq IS '품목기준코드';
COMMENT ON COLUMN drug_dosage_limit.age_from IS '적용 만 나이 하한 - 성인 기준이면 NULL';
COMMENT ON COLUMN drug_dosage_limit.age_to IS '적용 만 나이 상한';
COMMENT ON COLUMN drug_dosage_limit.dose_min IS '1회 최소량';
COMMENT ON COLUMN drug_dosage_limit.dose_max IS '1회 최대량';
COMMENT ON COLUMN drug_dosage_limit.dose_unit IS '단위';
COMMENT ON COLUMN drug_dosage_limit.freq_min IS '하루 최소 횟수';
COMMENT ON COLUMN drug_dosage_limit.freq_max IS '하루 최대 횟수';
COMMENT ON COLUMN drug_dosage_limit.daily_max IS '하루 최대 용량';
COMMENT ON COLUMN drug_dosage_limit.daily_max_unit IS '하루 최대 단위';
COMMENT ON COLUMN drug_dosage_limit.limit_source IS '근거 - DUR_CAPACITY / UD_DOC / CALCULATED / EASY_DOC(허가 용법을 읽지 못해 e약은요 사용법에서 읽음. 하루 최대가 글에 적힌 값) / EASY_CALCULATED(e약은요에 하루 최대가 없어 1회 최대량 × 하루 최대 횟수로 계산)';
COMMENT ON COLUMN drug_dosage_limit.source_text IS '근거 원문';
CREATE INDEX ix_drug_dosage_limit_item_seq ON drug_dosage_limit (item_seq);
CREATE INDEX ix_drug_dosage_limit_item ON drug_dosage_limit (item_seq);

-- DUR 성분-주성분 매핑
CREATE TABLE dur_ingredient_map (
    ingredient_code VARCHAR(20) NOT NULL REFERENCES dur_ingredient(ingredient_code) ON DELETE CASCADE,
    mtral_code VARCHAR(20) NOT NULL,
    PRIMARY KEY (ingredient_code, mtral_code)
);
COMMENT ON TABLE dur_ingredient_map IS 'DUR 성분-주성분 매핑: D코드 ↔ M코드 (ORI 칸). 제품에서 DUR 규칙으로 가는 다리 — 처방약·일반의약품을 같은 경로로 확인.';
COMMENT ON COLUMN dur_ingredient_map.ingredient_code IS 'DUR 성분 코드';
COMMENT ON COLUMN dur_ingredient_map.mtral_code IS '주성분 코드(M코드)';
CREATE INDEX ix_dur_ingredient_map_mtral ON dur_ingredient_map (mtral_code);

-- DUR 성분 규칙
CREATE TABLE dur_rule (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rule_type VARCHAR(20) NOT NULL,
    ingredient_code VARCHAR(20) NOT NULL REFERENCES dur_ingredient(ingredient_code) ON DELETE CASCADE,
    partner_ingredient_code VARCHAR(20) REFERENCES dur_ingredient(ingredient_code) ON DELETE CASCADE,
    mix_type VARCHAR(10) NOT NULL DEFAULT 'SINGLE',
    mix_ingredients VARCHAR(500),
    age_value SMALLINT,
    age_unit VARCHAR(5),
    age_condition VARCHAR(5),
    age_base_text VARCHAR(30),
    form_name TEXT,
    pregnancy_grade SMALLINT,
    partner_mix_ingredients VARCHAR(100),
    max_daily_qty VARCHAR(100),
    max_dosage_term VARCHAR(100),
    effect_code VARCHAR(20),
    prohibit_content TEXT,
    remark TEXT,
    CHECK (rule_type IN ('CONTRAINDICATION', 'AGE', 'PREGNANCY', 'CAPACITY', 'PERIOD', 'ELDERLY', 'EFFICACY_DUP')),
    CHECK (mix_type IN ('SINGLE', 'MIX')),
    CHECK (age_unit IS NULL OR age_unit IN ('DAY', 'WEEK', 'MONTH', 'YEAR')),
    CHECK (age_condition IS NULL OR age_condition IN ('LT', 'LTE', 'GT', 'GTE')),
    CHECK ((age_value IS NULL) = (age_unit IS NULL) AND (age_value IS NULL) = (age_condition IS NULL)),
    CHECK (pregnancy_grade IS NULL OR pregnancy_grade IN (1, 2)),
    CHECK (rule_type = 'PREGNANCY' OR pregnancy_grade IS NULL),
    CHECK (rule_type = 'CONTRAINDICATION' OR partner_mix_ingredients IS NULL),
    CHECK (rule_type <> 'CONTRAINDICATION' OR partner_ingredient_code IS NOT NULL)
);
COMMENT ON TABLE dur_rule IS 'DUR 성분 규칙: DUR 성분정보 7종(병용금기 1,836 / 연령 260 / 임부 1,459 / 용량 726 / 투여기간 98 / 노인 148 / 효능군중복 430). DEL_YN=''삭제'' 행은 적재하지 않음 (정책 5번).';
COMMENT ON COLUMN dur_rule.id IS 'ID - 대리키';
COMMENT ON COLUMN dur_rule.rule_type IS '규칙 종류 - CONTRAINDICATION / AGE / PREGNANCY / CAPACITY / PERIOD / ELDERLY / EFFICACY_DUP';
COMMENT ON COLUMN dur_rule.ingredient_code IS '성분 코드';
COMMENT ON COLUMN dur_rule.partner_ingredient_code IS '상대 성분 코드 - 병용금기 상대';
COMMENT ON COLUMN dur_rule.mix_type IS '단일/복합 - SINGLE / MIX';
COMMENT ON COLUMN dur_rule.mix_ingredients IS '함께 있어야 하는 성분 - MIX 칸';
COMMENT ON COLUMN dur_rule.age_value IS '기준 나이 숫자 - AGE_BASE 파싱 (예: 30개월 이하 → 30)';
COMMENT ON COLUMN dur_rule.age_unit IS '기준 나이 단위 - DAY / WEEK / MONTH / YEAR';
COMMENT ON COLUMN dur_rule.age_condition IS '나이 조건 - LT(미만) / LTE(이하) / GT(초과) / GTE(이상)';
COMMENT ON COLUMN dur_rule.age_base_text IS '연령 기준 원문 - AGE_BASE (예: 30개월 이하)';
COMMENT ON COLUMN dur_rule.form_name IS '제형 - FORM_NAME 원문, / 구분 (예: 정제/서방성필름코팅정). NULL이면 제형 무관';
COMMENT ON COLUMN dur_rule.pregnancy_grade IS '임부금기 등급 - GRADE (1등급 → 1, 2등급 → 2). PREGNANCY만';
COMMENT ON COLUMN dur_rule.partner_mix_ingredients IS '상대 성분과 함께 있어야 하는 성분 - MIXTURE_MIX의 D코드, 쉼표 구분 (예: D000673). NULL이면 상대 단일';
COMMENT ON COLUMN dur_rule.max_daily_qty IS '하루 최대 용량 - MAX_QTY';
COMMENT ON COLUMN dur_rule.max_dosage_term IS '최대 투여 기간 - MAX_DOSAGE_TERM';
COMMENT ON COLUMN dur_rule.effect_code IS '효능군 코드 - EFFECT_CODE';
COMMENT ON COLUMN dur_rule.prohibit_content IS '금기·주의 사유 - PROHBT_CONTENT';
COMMENT ON COLUMN dur_rule.remark IS '비고 - REMARK';
CREATE INDEX ix_dur_rule_ingredient_code ON dur_rule (ingredient_code);
CREATE INDEX ix_dur_rule_partner_ingredient_code ON dur_rule (partner_ingredient_code);
CREATE INDEX ix_dur_rule_ingredient ON dur_rule (ingredient_code, rule_type);

-- 음주·질환·수유 주의
CREATE TABLE drug_caution (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_seq VARCHAR(9) NOT NULL REFERENCES drug(item_seq) ON DELETE CASCADE,
    caution_type VARCHAR(10) NOT NULL,
    disease_code VARCHAR(30) REFERENCES disease(code) ON DELETE SET NULL,
    sentence TEXT NOT NULL,
    source_field VARCHAR(20) NOT NULL,
    extract_method VARCHAR(10) NOT NULL,
    is_reviewed BOOLEAN NOT NULL DEFAULT false,
    CHECK (caution_type IN ('ALCOHOL', 'DISEASE', 'LACTATION')),
    CHECK (extract_method IN ('RULE', 'SEARCH', 'LLM'))
);
COMMENT ON TABLE drug_caution IS '음주·질환·수유 주의: 정형 데이터에 없는 주의 관계를 주의사항 문장에서 추출. 질환 주의는 문장 검색 vs LLM 추출 비교 실험 결과를 extract_method로 구분.';
COMMENT ON COLUMN drug_caution.id IS 'ID - 대리키';
COMMENT ON COLUMN drug_caution.item_seq IS '품목기준코드';
COMMENT ON COLUMN drug_caution.caution_type IS '주의 종류 - ALCOHOL / DISEASE / LACTATION';
COMMENT ON COLUMN drug_caution.disease_code IS '질환 코드 - DISEASE일 때';
COMMENT ON COLUMN drug_caution.sentence IS '근거 문장 - 답변 출처로 그대로 표시';
COMMENT ON COLUMN drug_caution.source_field IS '출처 항목 - atpn / intrc / NB_DOC';
COMMENT ON COLUMN drug_caution.extract_method IS '추출 방법 - RULE / SEARCH / LLM';
COMMENT ON COLUMN drug_caution.is_reviewed IS '사람 검수';
CREATE INDEX ix_drug_caution_item_seq ON drug_caution (item_seq);
CREATE INDEX ix_drug_caution_disease_code ON drug_caution (disease_code);
CREATE INDEX ix_drug_caution_item ON drug_caution (item_seq, caution_type);

-- RAG 문서 조각
CREATE TABLE doc_chunk (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_seq VARCHAR(9) NOT NULL REFERENCES drug(item_seq) ON DELETE CASCADE,
    source_type VARCHAR(15) NOT NULL,
    section VARCHAR(20) NOT NULL,
    chunk_index SMALLINT NOT NULL,
    context_prefix TEXT NOT NULL,
    content TEXT NOT NULL,
    content_tsv TSVECTOR,
    embedding VECTOR(1536),
    embedding_model VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (item_seq, source_type, section, chunk_index),
    CHECK (source_type IN ('EASY', 'PERMIT_EE', 'PERMIT_UD', 'PERMIT_NB'))
);
COMMENT ON TABLE doc_chunk IS 'RAG 문서 조각: 하이브리드 검색 대상: 벡터(pgvector) + 키워드(tsvector). Contextual Retrieval로 약 이름·성분·항목을 앞에 붙여 임베딩.';
COMMENT ON COLUMN doc_chunk.id IS 'ID - 대리키';
COMMENT ON COLUMN doc_chunk.item_seq IS '품목기준코드';
COMMENT ON COLUMN doc_chunk.source_type IS '원문 종류 - EASY / PERMIT_EE / PERMIT_UD / PERMIT_NB';
COMMENT ON COLUMN doc_chunk.section IS '항목 - 효능 / 용법 / 주의 / 상호작용 / 부작용';
COMMENT ON COLUMN doc_chunk.chunk_index IS '조각 순번';
COMMENT ON COLUMN doc_chunk.context_prefix IS '맥락 접두어 - 예: [타이레놀정500mg · 아세트아미노펜 · 용법]';
COMMENT ON COLUMN doc_chunk.content IS '본문';
COMMENT ON COLUMN doc_chunk.content_tsv IS '키워드 색인 - 형태소 토큰';
COMMENT ON COLUMN doc_chunk.embedding IS '임베딩 - text-embedding-3-large, dimensions=1536 (12/14 결정)';
COMMENT ON COLUMN doc_chunk.embedding_model IS '임베딩 모델';
COMMENT ON COLUMN doc_chunk.created_at IS '생성 일시';
CREATE INDEX ix_doc_chunk_item_seq ON doc_chunk (item_seq);
CREATE INDEX ix_doc_chunk_embedding ON doc_chunk USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ix_doc_chunk_tsv ON doc_chunk USING gin (content_tsv);

-- 약 계열 매핑표
CREATE TABLE atc_drug_class (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_name VARCHAR(100) NOT NULL,
    atc_prefix VARCHAR(7) NOT NULL,
    UNIQUE (class_name, atc_prefix)
);
COMMENT ON TABLE atc_drug_class IS '약 계열 매핑표: ''항응고제'', ''혈압강하제'' 같은 계열명을 ATC 앞자리로 (10~20개). drug.atc_code와 조인해 영양제-약 주의 판단.';
COMMENT ON COLUMN atc_drug_class.id IS 'ID - 대리키';
COMMENT ON COLUMN atc_drug_class.class_name IS '계열명 - 예: 항응고제';
COMMENT ON COLUMN atc_drug_class.atc_prefix IS 'ATC 앞자리 - 예: B01A';

-- 영양소·원료 기준
CREATE TABLE nutrient (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(200) NOT NULL UNIQUE,
    calc_unit VARCHAR(20) NOT NULL,
    limit_type VARCHAR(15) NOT NULL,
    limit_value NUMERIC(12,4),
    limit_note VARCHAR(300),
    limit_source VARCHAR(50),
    CHECK (limit_type IN ('KDRI_UL', 'REFERENCE_MAX', 'NONE')),
    CHECK (limit_type = 'NONE' OR limit_value IS NOT NULL)
);
COMMENT ON TABLE nutrient IS '영양소·원료 기준: 하루 성분 합계 비교 기준. 비타민·무기질은 KDRI 상한섭취량, 기준 없는 원료는 I2710·I-0050 최대치(''기준 섭취량''으로 표현).';
COMMENT ON COLUMN nutrient.id IS 'ID - 대리키';
COMMENT ON COLUMN nutrient.name IS '영양소·원료명 - I2710·I-0050 원료명 그대로 (최장 107자라 12/11에 100 → 200자)';
COMMENT ON COLUMN nutrient.calc_unit IS '계산 단위 - mg / µg / g / 억CFU. 프로바이오틱스는 기준값(최대 3조 CFU)이 NUMERIC(12,4)에 들어가지 않아 억 CFU로 저장 (12/11)';
COMMENT ON COLUMN nutrient.limit_type IS '기준 종류 - KDRI_UL(상한) / REFERENCE_MAX(기준 섭취량) / NONE';
COMMENT ON COLUMN nutrient.limit_value IS '기준값';
COMMENT ON COLUMN nutrient.limit_note IS '기준 메모 - 예: 마그네슘은 보충제 섭취분에만';
COMMENT ON COLUMN nutrient.limit_source IS '출처 - KDRI 2025 / I2710 / I-0050';

-- 영양제 함량
CREATE TABLE supplement_nutrient (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_no VARCHAR(20) NOT NULL REFERENCES supplement(report_no) ON DELETE CASCADE,
    nutrient_id BIGINT NOT NULL REFERENCES nutrient(id) ON DELETE RESTRICT,
    raw_text VARCHAR(300) NOT NULL,
    amount NUMERIC(14,4) NOT NULL,
    unit_raw VARCHAR(20) NOT NULL,
    amount_calc NUMERIC(14,4) NOT NULL,
    UNIQUE (report_no, nutrient_id)
);
COMMENT ON TABLE supplement_nutrient IS '영양제 함량: 기준규격 문구 파싱 결과. 단위 정규화 후 amount_calc끼리 더함. 파싱 못 한 함량은 0으로 넣지 않음.';
COMMENT ON COLUMN supplement_nutrient.id IS 'ID - 대리키';
COMMENT ON COLUMN supplement_nutrient.report_no IS '품목보고번호';
COMMENT ON COLUMN supplement_nutrient.nutrient_id IS '영양소 ID';
COMMENT ON COLUMN supplement_nutrient.raw_text IS '파싱 원문 - 예: 비타민D : 표시량(10㎍/20g)';
COMMENT ON COLUMN supplement_nutrient.amount IS '표시 함량 - 원문 숫자. CFU처럼 10^10 이상이면 NUMERIC(14,4)를 넘으므로 억 CFU로 바꿔 적고 unit_raw에 ''억CFU'' (12/11)';
COMMENT ON COLUMN supplement_nutrient.unit_raw IS '표시 단위';
COMMENT ON COLUMN supplement_nutrient.amount_calc IS '계산 단위 함량 - 1일 섭취량 기준. 단위는 nutrient.calc_unit과 같음 (프로바이오틱스는 억 CFU, 12/11)';
CREATE INDEX ix_supplement_nutrient_report_no ON supplement_nutrient (report_no);
CREATE INDEX ix_supplement_nutrient_nutrient_id ON supplement_nutrient (nutrient_id);

-- 영양제-약 주의
CREATE TABLE nutrient_drug_caution (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nutrient_id BIGINT NOT NULL REFERENCES nutrient(id) ON DELETE CASCADE,
    atc_drug_class_id BIGINT NOT NULL REFERENCES atc_drug_class(id) ON DELETE CASCADE,
    caution_text TEXT NOT NULL,
    caution_source VARCHAR(20) NOT NULL,
    UNIQUE (nutrient_id, atc_drug_class_id)
);
COMMENT ON TABLE nutrient_drug_caution IS '영양제-약 주의: 원료 주의사항(127개 원료)의 약 계열 문구 ↔ ATC 계열. 먹는 약 계열과 겹치면 ''주의 문구가 있어요''.';
COMMENT ON COLUMN nutrient_drug_caution.id IS 'ID - 대리키';
COMMENT ON COLUMN nutrient_drug_caution.nutrient_id IS '원료 ID';
COMMENT ON COLUMN nutrient_drug_caution.atc_drug_class_id IS '약 계열 ID';
COMMENT ON COLUMN nutrient_drug_caution.caution_text IS '주의 원문 - 출처로 표시';
COMMENT ON COLUMN nutrient_drug_caution.caution_source IS '출처 - I2710 / I-0050';
CREATE INDEX ix_nutrient_drug_caution_nutrient_id ON nutrient_drug_caution (nutrient_id);
CREATE INDEX ix_nutrient_drug_caution_atc_drug_class_id ON nutrient_drug_caution (atc_drug_class_id);

-- 원재료-알레르기 매핑표
CREATE TABLE raw_material_allergen (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    keyword VARCHAR(100) NOT NULL,
    allergen_group_code VARCHAR(30) NOT NULL REFERENCES allergen_group(code) ON DELETE CASCADE,
    UNIQUE (keyword, allergen_group_code)
);
COMMENT ON TABLE raw_material_allergen IS '원재료-알레르기 매핑표: 원재료명 키워드(패각칼슘, 정제어유, 대두레시틴)를 식품 알레르기 분류로.';
COMMENT ON COLUMN raw_material_allergen.id IS 'ID - 대리키';
COMMENT ON COLUMN raw_material_allergen.keyword IS '원재료 키워드';
COMMENT ON COLUMN raw_material_allergen.allergen_group_code IS '알레르기 분류';
CREATE INDEX ix_raw_material_allergen_allergen_group_code ON raw_material_allergen (allergen_group_code);
