# 테이블 정의서

> 원본: 노션 '테이블 정의서' 페이지 · 2026-12-29 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

테이블 정의서는 ERD를 기준으로 실제 데이터베이스에 생성할 테이블과 컬럼 정보를 정리한 문서이다.

각 컬럼의 이름, 타입, 필수 여부, 기본값, 제약조건을 명확히 작성하여 백엔드 구현과 DB 생성 기준으로 사용한다.

<aside>
📌

**기준**: ERD v2.2 (2026-12-09 결정 반영, 12/11 매핑표 작업으로 nutrient.name 200자·억CFU 단위 반영). PostgreSQL 16 + pg_trgm + pgvector. 테이블 37개 · 컬럼 300개 · FK 53개 (12/11 user_disease.custom_name 삭제, 12/14 부작용 기록 테이블 2개 삭제, 12/15 dur_rule 연령 칸 2개·제형·임부 등급·상대 복합 조건 추가, 12/29 drug_ingredient 기준 분량 칸 2개 추가, 빠져 있던 drug.permit_status와 바뀐 칸 길이 반영)

- 서비스 테이블 21개는 Spring Boot가 JPA로 생성 (배포는 ddl-auto=validate), 의약품·영양제 테이블 16개는 AI ②가 SQL 스크립트로 생성·적재
- 네이밍은 Git 규칙/코드 컨벤션 7번: 테이블 snake_case 단수형, PK `id`, FK `참조대상_id`, 상태 컬럼 `_status`, 공공 데이터 키는 원본 이름(`item_seq`)
- 상태값(Enum)은 VARCHAR + CHECK로 저장하고 JPA `EnumType.STRING`으로 매핑. 값 목록은 설명 칸에 적음
- NULL 허용: N = NOT NULL, Y = NULL 허용. 시각 컬럼은 모두 TIMESTAMPTZ(서버 기준 KST)
- ERD 그림·DDL 전체: [복약 관리 DB 설계 페이지](https://claude.ai/artifact/451jzAjQs2rjbNPtJZexFE)
</aside>

---

## 사용자·동의

기기 계정, 온보딩 정보, 동의 이력

### 1. device_user (기기 사용자)

기기 토큰으로 만든 계정 (회원가입·로그인 없음). 보호자도 같은 테이블의 일반 사용자(USER). user는 PostgreSQL 예약어라 코드 컨벤션 예시의 device_user_id에 맞춰 device_user로 명명. 탈퇴(내 데이터 모두 삭제)는 행 물리 삭제 → 하위 데이터 CASCADE.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-001, REQ-003, REQ-004, REQ-005, REQ-063, REQ-070, REQ-071

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | 사용자 ID. 대리키 |
| device_token_hash | CHAR(64) | N | UK |  | 기기 토큰 해시. SHA-256. 원문은 브라우저에만 |
| user_status | VARCHAR(10) | N |  | ACTIVE | 회원 상태. ACTIVE (정책: 회원 상태는 ACTIVE로 관리) |
| name | VARCHAR(50) | Y |  |  | 이름. 온보딩 1단계 필수. 토큰 발급 직후엔 NULL |
| birth_date | DATE | Y |  |  | 생년월일. 만 나이 → DUR 연령 금기·나이별 허가 용법 |
| phone | VARCHAR(20) | Y |  |  | 휴대폰 번호. 설정 > 내 정보. 보호자 전화하기·응급 카드 |
| breakfast_time | TIME | Y |  |  | 아침 식사 시간. 온보딩 2단계·설정에서 저장 (ONB-02, 기본 08:00). 바꾸면 첫 알림 전인 오늘 회차와 내일 이후 회차를 다시 만듦 |
| lunch_time | TIME | Y |  |  | 점심 식사 시간. 기본 12:30 |
| dinner_time | TIME | Y |  |  | 저녁 식사 시간. 기본 18:30 |
| bed_time | TIME | Y |  |  | 취침 시간. 기본 22:00 |
| alarm_enabled | BOOLEAN | N |  | true | 알림 켜기. 설정의 알림 켜기·끄기 저장 (REQ-070, SET-01). 끄면 복용 알림과 보호자 알림이 모두 멈추고 복용 체크는 직접 함 (12/11) |
| is_pregnant | BOOLEAN | Y |  |  | 임신 여부. 임부 금기 확인. 보호자 비공개. 미입력 NULL |
| is_lactating | BOOLEAN | Y |  |  | 수유 여부. 수유부 주의 문구. 보호자 비공개. 미입력 NULL |
| onboarding_step | SMALLINT | N |  | 0 | 온보딩 단계. 0~3. 중간에 닫으면 처음부터 (토큰 유지, 값 덮어씀) |
| onboarded_at | TIMESTAMPTZ | Y |  |  | 온보딩 완료 일시. 있으면 시작 화면 건너뜀 |
| health_checked_at | TIMESTAMPTZ | Y |  |  | 건강 정보 최근 확인 일시. 내 건강 정보 '최근 확인 기록' |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |
| updated_at | TIMESTAMPTZ | N |  | now() | 수정 일시 |

### 2. user_consent (동의 이력)

필수 3개(이용약관·개인정보·민감정보) + 선택 1개(보호자 공유). 보호자 연결 시 복약자의 GUARDIAN_SHARE 동의를 확인.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-002, REQ-057

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| consent_type | VARCHAR(20) | N |  |  | 동의 항목. TERMS / PRIVACY / SENSITIVE / GUARDIAN_SHARE |
| terms_version | VARCHAR(20) | N |  | v1 | 약관 버전 |
| is_agreed | BOOLEAN | N |  |  | 동의 여부 |
| agreed_at | TIMESTAMPTZ | N |  | now() | 동의·변경 일시 |

복합·부분 고유 제약: `UNIQUE (device_user_id, consent_type, terms_version)`

## 건강 정보

알레르기·질환·수술 이력, 시술·수술 일정

### 3. disease (질환 코드)

온보딩 질환 칩 16개(12/11)와 질환 주의 관계(drug_caution)가 같은 코드를 씀. 시드는 repo `data/seed/seed_common.sql`.

생성: 공통 (시드) · 범위: Must · 관련 요구사항: REQ-005, REQ-016

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| code | VARCHAR(30) | N | PK |  | 질환 코드. 예: HYPERTENSION |
| name | VARCHAR(50) | N |  |  | 질환명. 예: 고혈압 |
| is_common | BOOLEAN | N |  | false | 온보딩 칩 노출. 온보딩 칩 16개 |
| display_order | SMALLINT | N |  | 0 | 표시 순서 |

### 4. user_disease (사용자 질환)

앓고 있는 질환. 온보딩 칩 16개 중에서만 고름 (직접 입력 없음, 12/11). 연결된 보호자에게 공개.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-005, REQ-065

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| disease_code | VARCHAR(30) | N | FK |  | 질환 코드. 온보딩 칩에서 고른 질환 (→ `disease.code`, 삭제 시 RESTRICT) |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

복합·부분 고유 제약: `UNIQUE (device_user_id, disease_code)`

### 5. allergen_group (식품 알레르기 분류)

식품 알레르기 칩과 영양제 원재료 매핑이 같은 코드를 씀 (22개). 칩 '갑각류(새우·게)'는 CRAB·SHRIMP 두 행으로, '굴'은 OYSTER로 저장 (12/11). 칩별 코드는 repo `data/mapping/tables/allergy_chips.csv`.

생성: 공통 (시드) · 범위: Must · 관련 요구사항: REQ-005, REQ-048

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| code | VARCHAR(30) | N | PK |  | 분류 코드. 예: OYSTER, SOY, CRAB |
| name | VARCHAR(50) | N |  |  | 분류명. 예: 굴 |

### 6. user_allergy (사용자 알레르기)

약 알레르기는 DUR 성분·ATC 계열로, 식품 알레르기는 분류 코드로 매칭. 같은 성분·같은 계열·원재료 경고에 씀.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-005, REQ-016, REQ-048, REQ-065

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| allergy_type | VARCHAR(10) | N |  |  | 종류. DRUG / FOOD |
| input_name | VARCHAR(100) | N |  |  | 입력 이름. 고른 칩 이름 (예: 페니실린계 항생제, 갑각류(새우·게)). 약·식품 알레르기 모두 칩에서만 고름 (직접 입력 없음, 12/11) |
| ingredient_code | VARCHAR(20) | Y | FK |  | DUR 성분 코드. 약 알레르기 매칭 결과 (→ `dur_ingredient.ingredient_code`, 삭제 시 SET NULL) |
| atc_code | VARCHAR(10) | Y |  |  | ATC 계열. 같은 계열 경고용 앞자리. 항생제·조영제 칩만 (예: J01C). 소염진통제는 ATC 없이 DUR 계열명으로 판단 (12/11) |
| allergen_group_code | VARCHAR(30) | Y | FK |  | 식품 알레르기 분류 (→ `allergen_group.code`, 삭제 시 RESTRICT) |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

### 7. user_surgery (수술 이력)

지난 수술 이력. 보호자에게 공개.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-005, REQ-065

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| surgery_name | VARCHAR(100) | N |  |  | 수술명 |
| surgery_date | DATE | Y |  |  | 수술 일자. 모르면 NULL |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

### 8. procedure_schedule (시술·수술 일정)

앞으로 받을 시술·수술. 앱은 약을 멈출지 판단하지 않고 기록만 (알림 자동 중지 없음).

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-066

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| procedure_type | VARCHAR(100) | N |  |  | 종류. 예: 대장 내시경 |
| scheduled_date | DATE | N |  |  | 예정일 |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

### 9. procedure_held_medication (시술 전 멈춤 약)

의료진이 멈추라고 한 약과 기간 (SCR-074 약별 멈춤 토글).

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-066

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| procedure_schedule_id | BIGINT | N | FK |  | 시술 일정 ID (→ `procedure_schedule.id`, 삭제 시 CASCADE) |
| medication_id | BIGINT | N | FK |  | 내 약 ID (→ `medication.id`, 삭제 시 CASCADE) |
| hold_start_date | DATE | N |  |  | 멈춤 시작일 |
| hold_end_date | DATE | N |  |  | 멈춤 종료일 |

복합·부분 고유 제약: `UNIQUE (procedure_schedule_id, medication_id)`

## 보호자

초대 코드와 1:1 보호자 연결

### 10. invite_code (보호자 초대 코드)

복약자 설정에 보이는 코드. 시연은 시드의 고정 코드(is_fixed), 새로 만들기는 Should.

생성: Spring (JPA) · 범위: Must (생성은 Should) · 관련 요구사항: REQ-069, REQ-057

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| owner_id | BIGINT | N | FK |  | 복약자 ID. 코드 주인(복약자) (→ `device_user.id`, 삭제 시 CASCADE) |
| code | VARCHAR(8) | N | UK |  | 초대 코드. 영문 대문자+숫자 |
| is_fixed | BOOLEAN | N |  | false | 고정 코드. 시연용 |
| expires_at | TIMESTAMPTZ | Y |  |  | 만료 일시. 고정 코드는 NULL |
| revoked_at | TIMESTAMPTZ | Y |  |  | 폐기 일시 |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

### 11. guardian_link (보호자 연결)

복약자 1 : 보호자 1. CONNECTED 상태에서 복약자·보호자 각각 한 명만 (부분 유니크). 해제는 양쪽 모두 가능, 이력은 남김. 보호자 요청은 서버에서 CONNECTED 확인.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-057, REQ-077, REQ-058, REQ-061, REQ-062

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| patient_id | BIGINT | N | FK |  | 복약자 ID. 복약자 (→ `device_user.id`, 삭제 시 CASCADE) |
| guardian_id | BIGINT | N | FK |  | 보호자 ID. 보호자 (→ `device_user.id`, 삭제 시 CASCADE) |
| invite_code_id | BIGINT | Y | FK |  | 사용한 초대 코드 (→ `invite_code.id`, 삭제 시 SET NULL) |
| link_status | VARCHAR(15) | N |  | CONNECTED | 연결 상태. CONNECTED / DISCONNECTED (GuardianLinkStatus) |
| connected_at | TIMESTAMPTZ | N |  | now() | 연결 일시 |
| disconnected_at | TIMESTAMPTZ | Y |  |  | 해제 일시 |
| disconnected_by_id | BIGINT | Y | FK |  | 해제한 사용자 (→ `device_user.id`, 삭제 시 SET NULL) |

복합·부분 고유 제약: `부분 UNIQUE guardian_link (patient_id) WHERE link_status = 'CONNECTED'` · `부분 UNIQUE guardian_link (guardian_id) WHERE link_status = 'CONNECTED'`

## 약 등록

작성 중 등록, 처방 묶음, 내 약, 복용 시간 규칙

### 12. registration_draft (작성 중 등록)

등록을 마치기 전에 앱을 닫으면 인식 결과·입력값(텍스트)만 임시 저장. 사진은 저장하지 않음. 작성자 계정에 저장하므로 보호자가 대신 등록하던 중이면 보호자 계정에 남음(확정 12/8). [임시 저장 취소]·[새로 등록]·등록 완료·만료·탈퇴 시 행 삭제. 이 데이터로는 일정·알림을 만들지 않음.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-012, REQ-062

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 작성자 = 임시 저장 소유자 (대신 등록 중이면 보호자) (→ `device_user.id`, 삭제 시 CASCADE) |
| target_user_id | BIGINT | N | FK |  | 등록 대상 계정. 약이 들어갈 계정. 본인 등록이면 device_user_id와 같음 (REG-03 요청의 targetUserId가 null이면 서버가 본인 ID로 채움) (→ `device_user.id`, 삭제 시 CASCADE) |
| draft_source | VARCHAR(10) | N |  |  | 시작 경로. ENVELOPE(약봉투) / SEARCH(이름 검색) |
| current_step | VARCHAR(10) | N |  |  | 재개 화면. SCR-012 / SCR-013 / SCR-014 / SCR-015 / SCR-016 (모든 단계에서 이어서 하기, 12/9). SCR-015 이후에서 이어서 하면 등록 전 확인을 다시 함 |
| draft_json | JSONB | N |  |  | 작성 내용. REG-03 형식 version 1 (envelope / search / schedule). 마스킹된 텍스트만, 사진·확인 토큰 없음, 100KB 이하 |
| expires_at | TIMESTAMPTZ | N |  |  | 보관 만료. 마지막 저장 + 1시간 (저장할 때마다 다시 잡음, 12/9). 10분마다 지난 행 삭제 |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |
| updated_at | TIMESTAMPTZ | N |  | now() | 수정 일시 |

복합·부분 고유 제약: `UNIQUE (device_user_id, target_user_id)`

### 13. prescription (처방 묶음)

약봉투 한 장 = 처방 하나. 처방 이름(감기약·혈압약)으로 체크리스트·약 서랍에서 묶음. 병원명과 약봉투 사진은 저장하지 않음.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-013, REQ-025, REQ-043

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| prescription_name | VARCHAR(50) | N |  |  | 처방 이름. 예: 감기약 |
| dispensed_date | DATE | Y |  |  | 조제일자. 약봉투에서 인식 |
| registered_by_id | BIGINT | Y | FK |  | 등록한 사용자. 본인이 아니면 보호자. 등록자 탈퇴 시 NULL (→ `device_user.id`, 삭제 시 SET NULL) |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

### 14. medication (내 약)

약 서랍의 약 하나. 처방약·일반의약품은 허가정보(item_seq), 영양제는 C003 품목보고번호에 연결. '확인 필요' 약은 item_seq 없이 저장할 수 없음(CHECK). 중단·기간 종료 약은 화면에서 숨기고 기록은 남김.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-012, REQ-015, REQ-017, REQ-018, REQ-035, REQ-043, REQ-049, REQ-062

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | 내 약 ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| prescription_id | BIGINT | Y | FK |  | 처방 묶음 ID. 처방약만 (→ `prescription.id`, 삭제 시 CASCADE) |
| medication_type | VARCHAR(15) | N |  |  | 약 구분. PRESCRIPTION / OTC / SUPPLEMENT (서랍 탭) |
| item_seq | VARCHAR(9) | Y | FK |  | 품목기준코드. 처방약·일반의약품 (→ `drug.item_seq`, 삭제 시 RESTRICT) |
| supplement_report_no | VARCHAR(20) | Y | FK |  | 품목보고번호. 영양제 (시드) (→ `supplement.report_no`, 삭제 시 RESTRICT) |
| display_name | VARCHAR(200) | N |  |  | 표시 이름. 허가 품목명·제품명 |
| recognized_name | VARCHAR(200) | Y |  |  | 약봉투 표기. 인식 원문 (예: 노바스크정5mg) |
| is_name_corrected | BOOLEAN | N |  | false | 이름 고침. DB 대조로 고친 약 |
| dose_amount | NUMERIC(6,2) | N |  |  | 1회 복용량. 일반의약품은 허가 용법 범위 안 |
| dose_unit | VARCHAR(20) | N |  |  | 단위. 정 / 캡슐 / 포 / mL |
| daily_frequency | SMALLINT | Y |  |  | 하루 횟수. 필요할 때만은 NULL |
| total_days | SMALLINT | Y |  |  | 투약 일수. 약봉투 값 (기간 기본값) |
| duration_type | VARCHAR(15) | N |  |  | 복용 기간. TODAY / THREE_DAYS(오늘 포함) / CUSTOM(1~90일) / CONTINUOUS / AS_NEEDED |
| first_dose_slot | VARCHAR(10) | Y |  |  | 첫 복용 시점. 처방약: BREAKFAST / LUNCH / DINNER / BEDTIME |
| start_date | DATE | N |  |  | 시작일 |
| end_date | DATE | Y |  |  | 종료일. CONTINUOUS·AS_NEEDED는 NULL |
| medication_status | VARCHAR(15) | N |  | ACTIVE | 상태. ACTIVE / COMPLETED(기간 종료) / STOPPED(중단) |
| stopped_at | TIMESTAMPTZ | Y |  |  | 중단 일시. 중단 기록 → 남은 알림 중지 |
| registration_channel | VARCHAR(10) | N |  |  | 등록 경로. ENVELOPE / SEARCH / CHAT / SEED |
| registered_by_id | BIGINT | Y | FK |  | 등록한 사용자. device_user_id와 다르면 '보호자 등록' 표시. 등록자 탈퇴 시 NULL (→ `device_user.id`, 삭제 시 SET NULL) |
| restarted_from_id | BIGINT | Y | FK |  | 다시 먹기 원본 약. 지난 약 다시 먹기(DRW-05, Should)로 만든 행이면 원본 약 ID. 원본 행은 그대로 둠 (→ `medication.id`, 삭제 시 SET NULL) |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |
| updated_at | TIMESTAMPTZ | N |  | now() | 수정 일시 |

### 15. medication_schedule (복용 시간 규칙)

약의 복용 시점. 식후·식전·취침 전만 저장 (시간 간격·시각 지정은 화면만). 식사 하나당 한 행. 알림 시각 = 사용자 식사·취침 시간 ± offset. 필요할 때만(AS_NEEDED) 약은 행이 없음.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-017, REQ-023, REQ-035

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| medication_id | BIGINT | N | FK |  | 내 약 ID (→ `medication.id`, 삭제 시 CASCADE) |
| timing_type | VARCHAR(15) | N |  |  | 복용 시점. AFTER_MEAL / BEFORE_MEAL / BEDTIME |
| slot_type | VARCHAR(10) | N |  |  | 시간대. BREAKFAST / LUNCH / DINNER / BEDTIME |
| offset_minutes | SMALLINT | N |  | 0 | 간격(분). 0 / 30 / 60 (식후는 +, 식전·취침 전은 −) |

복합·부분 고유 제약: `UNIQUE (medication_id, slot_type)`

## 복용·알림

복용 회차, 약별 복용 기록, 알림 폴링 큐

### 16. dose_slot (복용 회차)

같은 시각에 먹는 약 묶음 = 알림 하나 = 체크리스트 하나 (/api/slots/{slotId}/take). 재알림 단계와 시각만 관리하고, 복용 상태는 약마다 dose_record가 가짐. 스케줄러는 next_alarm_at만 보고 움직임.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-021, REQ-023, REQ-025, REQ-026, REQ-027

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | 회차 ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| slot_date | DATE | N |  |  | 복용 날짜 |
| slot_type | VARCHAR(10) | N |  |  | 시간대. BREAKFAST / LUNCH / DINNER / BEDTIME |
| scheduled_at | TIMESTAMPTZ | N |  |  | 첫 알림 시각. 예: 점심 12:30 + 식후 30분 = 13:00 |
| alarm_step | SMALLINT | N |  | 0 | 보낸 알림 단계. 0=전, 1=첫 알림, 2=+15분, 3=+30분, 4=+60분(마지막) |
| next_alarm_at | TIMESTAMPTZ | Y |  |  | 다음 처리 시각. 다음 재알림 또는 미복용 처리(+75분). 끝나면 NULL |
| guardian_notified_at | TIMESTAMPTZ | Y |  |  | 보호자 미확인 알림 일시. 첫 알림 + 30분 |
| missed_processed_at | TIMESTAMPTZ | Y |  |  | 미복용 처리 일시. 첫 알림 + 75분 (마지막 + 15분) |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

복합·부분 고유 제약: `UNIQUE (device_user_id, scheduled_at)`

### 17. dose_record (복용 기록)

회차 안의 약 하나. 상태는 정책정의서 DoseStatus 그대로. 식사 여부도 정책대로 기록마다 저장 (화면엔 안 보임). 복용량을 스냅샷으로 남겨 나중에 용량을 바꿔도 과거 기록 유지. 필요할 때만 복용은 회차 없이 TAKEN으로 기록.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-022, REQ-024, REQ-025, REQ-027, REQ-033, REQ-053, REQ-054, REQ-055

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 조회용 중복 저장 (캘린더·복용률) (→ `device_user.id`, 삭제 시 CASCADE) |
| medication_id | BIGINT | N | FK |  | 내 약 ID (→ `medication.id`, 삭제 시 CASCADE) |
| dose_slot_id | BIGINT | Y | FK |  | 회차 ID. 필요할 때만 복용은 NULL (→ `dose_slot.id`, 삭제 시 CASCADE) |
| dose_status | VARCHAR(10) | N |  | SCHEDULED | 복용 상태. SCHEDULED / REMINDING / TAKEN / MISSED / NOT_TAKEN |
| meal_taken | BOOLEAN | Y |  |  | 식사 여부. true=식사함 / false=식사 안 함 / NULL=체크 전 |
| dose_amount | NUMERIC(6,2) | N |  |  | 복용량. 당시 1회 복용량 스냅샷. 추가 복용 계산 |
| dose_unit | VARCHAR(20) | N |  |  | 단위. 스냅샷 |
| taken_at | TIMESTAMPTZ | Y |  |  | 복용 일시 |
| checked_at | TIMESTAMPTZ | Y |  |  | 체크·정정 일시 |
| checked_via | VARCHAR(15) | Y |  |  | 체크 경로. CHECKLIST / PAST_CARD / CHAT / DRAWER / TODAY / SEED |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |
| updated_at | TIMESTAMPTZ | N |  | now() | 수정 일시 |

복합·부분 고유 제약: `UNIQUE (dose_slot_id, medication_id)`

### 18. alarm (알림)

앱이 30초마다 가져가는 알림 큐 (ALM-01 조회, ALM-02 미루기, ALM-04 표시 확인). 복용 알림, 보호자 미확인·미복용 알림, 알림 한 번 더를 한 테이블로. 조회는 응답 안 한 알림 중 회차마다 가장 최근 1개만 돌려줌 (12/9).

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-023, REQ-026, REQ-027, REQ-058, REQ-059, REQ-077

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | 알림 ID. 대리키 |
| receiver_id | BIGINT | N | FK |  | 수신자 ID. 받는 사람 (→ `device_user.id`, 삭제 시 CASCADE) |
| sender_id | BIGINT | Y | FK |  | 보낸 보호자. 알림 한 번 더 (→ `device_user.id`, 삭제 시 SET NULL) |
| dose_slot_id | BIGINT | N | FK |  | 회차 ID (→ `dose_slot.id`, 삭제 시 CASCADE) |
| guardian_link_id | BIGINT | Y | FK |  | 보호자 연결 ID. 보호자 관련 알림(GUARDIAN_UNCHECKED·GUARDIAN_MISSED·NUDGE)이 나온 연결. 이 연결이 CONNECTED일 때만 돌려줌 → 해제 후 다시 연결해도 옛 알림이 되살아나지 않음 (ALM-01) (→ `guardian_link.id`, 삭제 시 CASCADE) |
| alarm_type | VARCHAR(20) | N |  |  | 알림 종류. DOSE / GUARDIAN_UNCHECKED / GUARDIAN_MISSED / NUDGE |
| alarm_step | SMALLINT | Y |  |  | 단계. DOSE의 1~4 (마지막 4는 미루기 없음) |
| deliver_at | TIMESTAMPTZ | N |  |  | 표시 시각 |
| delivered_at | TIMESTAMPTZ | Y |  |  | 전달 일시. 앱이 화면에 처음 띄운 시각. 조회(ALM-01)가 아니라 표시 후 ALM-04로 기록, 첫 기록만 남김 (12/9) |
| response | VARCHAR(10) | Y |  |  | 응답. TAKE(먹었어요) / SNOOZE(미룰게요) |
| responded_at | TIMESTAMPTZ | Y |  |  | 응답 일시 |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

## AI 상담

상담 세션·메시지, 확인 카드

### 19. chat_session (상담 세션)

질문 주제 하나 = 세션 하나. 보호자는 볼 수 없음. 상담 대화는 1년 보관 (마지막 메시지 기준).

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-028

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| device_user_id | BIGINT | N | FK |  | 사용자 ID. 소유 사용자 (→ `device_user.id`, 삭제 시 CASCADE) |
| topic | VARCHAR(20) | N |  |  | 질문 주제. MANAGE_MED / RECORD_DOSE / COMBINATION / EXTRA_DOSE / SYMPTOM / OTHER |
| started_at | TIMESTAMPTZ | N |  | now() | 시작 일시 |
| last_message_at | TIMESTAMPTZ | Y |  |  | 마지막 메시지 일시 |
| expires_at | TIMESTAMPTZ | N |  |  | 보관 만료. 마지막 메시지 + 1년 (확정 12/8). 삭제 배치가 이 값으로 세션·메시지 삭제 |

### 20. chat_message (상담 메시지)

마스킹된 텍스트만 저장. 응답 유형(거절·119 안내·근거 없음)과 출처를 남겨 거절률 실험·Langfuse와 연결.

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-028, REQ-037, REQ-038, NFR-001, NFR-005

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| chat_session_id | BIGINT | N | FK |  | 세션 ID (→ `chat_session.id`, 삭제 시 CASCADE) |
| role | VARCHAR(10) | N |  |  | 발화자. USER / ASSISTANT |
| content | TEXT | N |  |  | 내용. 개인정보 마스킹 후 |
| intent | VARCHAR(40) | Y |  |  | 분류된 의도 |
| response_type | VARCHAR(15) | Y |  |  | 응답 유형. ANSWER / NO_EVIDENCE / REFUSAL / EMERGENCY / OFF_TOPIC / ACTION_CARD |
| sources | JSONB | Y |  |  | 출처. [{itemSeq, sourceType, section}] |
| trace_id | VARCHAR(64) | Y |  |  | Langfuse 추적 ID |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

### 21. chat_action (상담 확인 카드)

AI가 제안한 저장 작업. 사용자가 확인 카드에서 확인해야만 실제 데이터에 반영 (POST /api/chat/actions/{id}/confirm). 등록·복용 체크·정정·약 수정·중단 공통. (12/14: 부작용 기록 없음)

생성: Spring (JPA) · 범위: Must · 관련 요구사항: REQ-032, REQ-033, REQ-035

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | 확인 카드 ID. 대리키 |
| chat_message_id | BIGINT | N | FK |  | 제안한 메시지 (→ `chat_message.id`, 삭제 시 CASCADE) |
| action_type | VARCHAR(20) | N |  |  | 작업 종류. REGISTER_MEDICATION / RECORD_DOSE / CORRECT_DOSE / UPDATE_MEDICATION / STOP_MEDICATION |
| medication_id | BIGINT | Y | FK |  | 대상 약. 등록 전에는 NULL (→ `medication.id`, 삭제 시 CASCADE) |
| payload | JSONB | N |  |  | 바꿀 내용. 종류별 구조로 바뀌기 전(before)·후(after) 값 (12/14). 만료는 칸 없이 created_at + 10분으로 계산 |
| action_status | VARCHAR(10) | N |  | PENDING | 상태. PENDING / CONFIRMED / REJECTED / EXPIRED |
| decided_at | TIMESTAMPTZ | Y |  |  | 확인·거절 일시 |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

## 의약품 데이터

허가정보, e약은요, 낱알식별, DUR 성분, 주의 관계, 문서 조각

### 22. drug (의약품 (허가정보))

식약처 의약품 제품 허가정보 42,690건. 처방약·일반의약품 공통 기준. e약은요·DUR 품목·낱알식별이 모두 item_seq로 연결.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-011, REQ-014, REQ-072, REQ-045

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| item_seq | VARCHAR(9) | N | PK |  | 품목기준코드. ITEM_SEQ |
| item_name | VARCHAR(500) | N |  |  | 품목명. 예: 노바스크정5밀리그램(암로디핀베실산염). 수출명이 붙은 품목이 최대 391자라 300 → 500자 (12/14) |
| item_name_norm | VARCHAR(300) | N |  |  | 정규화 품목명. mg↔밀리그램, 괄호·띄어쓰기 제거 → pg_trgm |
| entp_name | VARCHAR(200) | Y |  |  | 업체명 |
| etc_otc | VARCHAR(5) | N |  |  | 전문/일반. ETC / OTC (증상 문의는 OTC만) |
| atc_code | VARCHAR(10) | Y |  |  | ATC 코드. 알레르기 계열·영양제-약 주의 |
| edi_code | VARCHAR(300) | Y |  |  | 보험 EDI 코드. 심평원 DUR 파일 연결(보조). 코드가 여러 개인 품목이 최대 139자라 100 → 300자 (12/14) |
| material_name | TEXT | Y |  |  | 성분·함량 원문. MATERIAL_NAME |
| efficacy_doc | TEXT | Y |  |  | 효능 문서. EE_DOC_DATA 파싱 (처방약 약 상세) |
| usage_doc | TEXT | Y |  |  | 용법 문서. UD_DOC_DATA 파싱 |
| caution_doc | TEXT | Y |  |  | 주의사항 문서. NB_DOC_DATA 파싱 |
| permit_status | VARCHAR(20) | Y |  |  | 허가 상태. CANCEL_NAME (정상 / 유효기간만료 / 취하 / 폐업 / 취소 등). 검색 문서는 정상만 (12/18) |
| loaded_at | TIMESTAMPTZ | N |  | now() | 적재 일시 |

### 23. drug_easy_info (e약은요)

일반의약품 4,759건 쉬운 설명. 일반의약품 약 상세·RAG 원문·상호작용 문장 검색.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-045, REQ-072, REQ-029, REQ-036

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| item_seq | VARCHAR(9) | N | PK/FK |  | 품목기준코드 (→ `drug.item_seq`, 삭제 시 CASCADE) |
| efcy | TEXT | N |  |  | 효능. efcyQesitm |
| use_method | TEXT | N |  |  | 사용법. useMethodQesitm |
| atpn_warn | TEXT | Y |  |  | 경고. atpnWarnQesitm |
| atpn | TEXT | Y |  |  | 주의사항. atpnQesitm (음주 문구 28%) |
| intrc | TEXT | Y |  |  | 상호작용. intrcQesitm (69%) |
| se | TEXT | Y |  |  | 부작용. seQesitm |
| deposit_method | TEXT | Y |  |  | 보관법 |
| update_de | DATE | Y |  |  | 원본 수정일 |

### 24. drug_pill (낱알식별)

낱알식별 25,530건. 이번 범위에서는 약봉투 이름 대조 보조로만 사용 (낱알 사진 식별은 향후).

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-011, REQ-072

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| item_seq | VARCHAR(9) | N | PK/FK |  | 품목기준코드 (→ `drug.item_seq`, 삭제 시 CASCADE) |
| item_name | VARCHAR(300) | N |  |  | 품목명. 낱알식별 표기 |
| print_front | VARCHAR(100) | Y |  |  | 앞면 표시 |
| print_back | VARCHAR(100) | Y |  |  | 뒷면 표시 |
| drug_shape | VARCHAR(30) | Y |  |  | 모양 |
| color_front | VARCHAR(30) | Y |  |  | 색상 |
| form_name | VARCHAR(50) | Y |  |  | 제형 |

### 25. drug_ingredient (제품 성분)

허가정보 주성분 API. 제품 → 주성분 코드(M코드)·함량. 같은 성분 중복과 오늘 성분 복용량 계산에 씀.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-016, REQ-031, REQ-072

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| item_seq | VARCHAR(9) | N | FK |  | 품목기준코드 (→ `drug.item_seq`, 삭제 시 CASCADE) |
| mtral_code | VARCHAR(20) | N |  |  | 주성분 코드(M코드). MTRAL_CODE |
| ingredient_name | VARCHAR(300) | N |  |  | 성분명. 최대 287자라 200 → 300자 (12/14) |
| amount | NUMERIC(14,4) | Y |  |  | 함량 |
| unit | VARCHAR(20) | Y |  |  | 함량 단위 |
| per_amount | NUMERIC(14,4) | Y |  |  | 함량의 기준 분량. MATERIAL_NAME의 총량에서 읽음 (1정 → 1, 100mL 중 → 100). 하나로 정할 수 없으면 NULL (12/29 추가) |
| per_unit | VARCHAR(20) | Y |  |  | 기준 단위. 정 / 캡슐 / 포 / mL / g / 회 (12/29 추가) |

복합·부분 고유 제약: `UNIQUE (item_seq, mtral_code)`

### 26. drug_dosage_limit (허가 용법 범위)

일반의약품 1회 용량·하루 횟수 선택 범위와 하루 최대 용량. 하루 최대 용량은 DUR 용량주의 → 용법 문서 → 1회·횟수 최대값 곱 순서로 채움 (정책 5번).

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-015, REQ-031, REQ-035

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| item_seq | VARCHAR(9) | N | FK |  | 품목기준코드 (→ `drug.item_seq`, 삭제 시 CASCADE) |
| age_from | SMALLINT | Y |  |  | 적용 만 나이 하한. 성인 기준이면 NULL |
| age_to | SMALLINT | Y |  |  | 적용 만 나이 상한 |
| dose_min | NUMERIC(8,2) | N |  |  | 1회 최소량 |
| dose_max | NUMERIC(8,2) | N |  |  | 1회 최대량 |
| dose_unit | VARCHAR(20) | N |  |  | 단위 |
| freq_min | SMALLINT | N |  |  | 하루 최소 횟수 |
| freq_max | SMALLINT | N |  |  | 하루 최대 횟수 |
| daily_max | NUMERIC(10,2) | Y |  |  | 하루 최대 용량 |
| daily_max_unit | VARCHAR(20) | Y |  |  | 하루 최대 단위 |
| limit_source | VARCHAR(15) | N |  |  | 근거. DUR_CAPACITY / UD_DOC / CALCULATED / EASY_DOC(허가 용법을 읽지 못해 e약은요 사용법에서 읽음. 하루 최대가 글에 적힌 값, 12/24 추가) / EASY_CALCULATED(e약은요에 하루 최대가 없어 1회 최대량 × 하루 최대 횟수로 계산, 12/30 추가) |
| source_text | TEXT | Y |  |  | 근거 원문 |

### 27. dur_ingredient (DUR 성분)

DUR 성분정보 API의 성분(D코드). Neo4j 성분 노드의 원본.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-016, REQ-072, REQ-073

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| ingredient_code | VARCHAR(20) | N | PK |  | DUR 성분 코드(D코드). INGR_CODE |
| name_kr | VARCHAR(200) | N |  |  | 성분명(한글) |
| name_en | VARCHAR(200) | Y |  |  | 성분명(영문) |
| series_name | VARCHAR(100) | Y |  |  | 계열명. SERS_NAME |

### 28. dur_ingredient_map (DUR 성분-주성분 매핑)

D코드 ↔ M코드 (ORI 칸). 제품에서 DUR 규칙으로 가는 다리 — 처방약·일반의약품을 같은 경로로 확인.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-016, REQ-073

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| ingredient_code | VARCHAR(20) | N | PK/FK |  | DUR 성분 코드 (→ `dur_ingredient.ingredient_code`, 삭제 시 CASCADE) |
| mtral_code | VARCHAR(20) | N | PK |  | 주성분 코드(M코드) |

### 29. dur_rule (DUR 성분 규칙)

DUR 성분정보 7종(병용금기 1,836 / 연령 260 / 임부 1,459 / 용량 726 / 투여기간 98 / 노인 148 / 효능군중복 430). DEL_YN='삭제' 행은 적재하지 않음 (정책 5번).

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-016, REQ-029, REQ-031, REQ-073

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| rule_type | VARCHAR(20) | N |  |  | 규칙 종류. CONTRAINDICATION / AGE / PREGNANCY / CAPACITY / PERIOD / ELDERLY / EFFICACY_DUP |
| ingredient_code | VARCHAR(20) | N | FK |  | 성분 코드 (→ `dur_ingredient.ingredient_code`, 삭제 시 CASCADE) |
| partner_ingredient_code | VARCHAR(20) | Y | FK |  | 상대 성분 코드. 병용금기 상대 (→ `dur_ingredient.ingredient_code`, 삭제 시 CASCADE) |
| mix_type | VARCHAR(10) | N |  | SINGLE | 단일/복합. SINGLE / MIX |
| mix_ingredients | VARCHAR(500) | Y |  |  | 함께 있어야 하는 성분. MIX 칸 |
| age_value | SMALLINT | Y |  |  | 기준 나이 숫자. AGE_BASE 파싱 (예: 30개월 이하 → 30) |
| age_unit | VARCHAR(5) | Y |  |  | 기준 나이 단위. DAY / WEEK / MONTH / YEAR (12/15 추가: 개월·주 기준 연령 금기) |
| age_condition | VARCHAR(5) | Y |  |  | 나이 조건. LT(미만) / LTE(이하) / GT(초과) / GTE(이상) (12/15 GT·GTE 추가) |
| age_base_text | VARCHAR(30) | Y |  |  | 연령 기준 원문. AGE_BASE (예: 30개월 이하) (12/15 추가) |
| form_name | TEXT | Y |  |  | 제형. FORM_NAME 원문, / 구분 (예: 정제/서방성필름코팅정). NULL이면 제형 무관. 최대 442자라 TEXT (12/15 추가) |
| pregnancy_grade | SMALLINT | Y |  |  | 임부금기 등급. GRADE (1등급 → 1, 2등급 → 2). PREGNANCY만 (12/15 추가) |
| partner_mix_ingredients | VARCHAR(100) | Y |  |  | 상대 성분과 함께 있어야 하는 성분. MIXTURE_MIX의 D코드, 쉼표 구분 (예: D000673). NULL이면 상대 단일. CONTRAINDICATION만 (12/15 추가) |
| max_daily_qty | VARCHAR(100) | Y |  |  | 하루 최대 용량. MAX_QTY |
| max_dosage_term | VARCHAR(100) | Y |  |  | 최대 투여 기간. MAX_DOSAGE_TERM |
| effect_code | VARCHAR(20) | Y |  |  | 효능군 코드. EFFECT_CODE |
| prohibit_content | TEXT | Y |  |  | 금기·주의 사유. PROHBT_CONTENT |
| remark | TEXT | Y |  |  | 비고. REMARK |

### 30. drug_caution (음주·질환·수유 주의)

정형 데이터에 없는 주의 관계를 주의사항 문장에서 추출. 질환 주의는 문장 검색 vs LLM 추출 비교 실험 결과를 extract_method로 구분.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-016, REQ-036, REQ-044, REQ-073

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| item_seq | VARCHAR(9) | N | FK |  | 품목기준코드 (→ `drug.item_seq`, 삭제 시 CASCADE) |
| caution_type | VARCHAR(10) | N |  |  | 주의 종류. ALCOHOL / DISEASE / LACTATION |
| disease_code | VARCHAR(30) | Y | FK |  | 질환 코드. DISEASE일 때 (→ `disease.code`, 삭제 시 SET NULL) |
| sentence | TEXT | N |  |  | 근거 문장. 답변 출처로 그대로 표시 |
| source_field | VARCHAR(20) | N |  |  | 출처 항목. atpn / intrc / NB_DOC |
| extract_method | VARCHAR(10) | N |  |  | 추출 방법. RULE / SEARCH / LLM |
| is_reviewed | BOOLEAN | N |  | false | 사람 검수 |

### 31. doc_chunk (RAG 문서 조각)

하이브리드 검색 대상: 벡터(pgvector) + 키워드(tsvector). Contextual Retrieval로 약 이름·성분·항목을 앞에 붙여 임베딩.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-074, NFR-005

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| item_seq | VARCHAR(9) | N | FK |  | 품목기준코드 (→ `drug.item_seq`, 삭제 시 CASCADE) |
| source_type | VARCHAR(15) | N |  |  | 원문 종류. EASY / PERMIT_EE / PERMIT_UD / PERMIT_NB |
| section | VARCHAR(20) | N |  |  | 항목. 효능 / 용법 / 주의 / 상호작용 / 부작용 |
| chunk_index | SMALLINT | N |  |  | 조각 순번 |
| context_prefix | TEXT | N |  |  | 맥락 접두어. 예: [타이레놀정500mg · 아세트아미노펜 · 용법] |
| content | TEXT | N |  |  | 본문 |
| content_tsv | TSVECTOR | Y |  |  | 키워드 색인. 형태소 토큰 |
| embedding | VECTOR(1536) | Y |  |  | 임베딩. text-embedding-3-large를 dimensions=1536으로 받음 (12/14 결정) |
| embedding_model | VARCHAR(50) | N |  |  | 임베딩 모델 |
| created_at | TIMESTAMPTZ | N |  | now() | 생성 일시 |

복합·부분 고유 제약: `UNIQUE (item_seq, source_type, section, chunk_index)`

### 32. atc_drug_class (약 계열 매핑표)

'항응고제', '혈압강하제' 같은 계열명을 ATC 앞자리로 (10~20개). `drug.atc_code`와 조인해 영양제-약 주의 판단.

생성: AI② (매핑표) · 범위: Must · 관련 요구사항: REQ-047

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| class_name | VARCHAR(100) | N |  |  | 계열명. 예: 항응고제 |
| atc_prefix | VARCHAR(7) | N |  |  | ATC 앞자리. 예: B01A |

복합·부분 고유 제약: `UNIQUE (class_name, atc_prefix)`

## 영양제 데이터

C003 제품, 영양소 기준, 영양제-약 주의, 원재료 알레르기

### 33. supplement (영양제 (C003))

식품안전나라 건강기능식품 품목제조신고. 영양제 등록은 화면만이라 시연 제품만 넣어도 됨.

생성: AI② (SQL 스크립트) · 범위: Must (시연은 시드 3~4종) · 관련 요구사항: REQ-046, REQ-047, REQ-048

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| report_no | VARCHAR(20) | N | PK |  | 품목보고번호. PRDLST_REPORT_NO |
| product_name | VARCHAR(300) | N |  |  | 제품명 |
| company_name | VARCHAR(200) | Y |  |  | 업체명 |
| intake_method | TEXT | Y |  |  | 섭취 방법 |
| caution | TEXT | Y |  |  | 주의사항 |
| raw_materials | TEXT | Y |  |  | 원재료명. RAWMTRL_NM |
| standard_spec | TEXT | Y |  |  | 기준규격 원문. STDR_STND (함량 파싱 원본) |
| loaded_at | TIMESTAMPTZ | N |  | now() | 적재 일시 |

### 34. nutrient (영양소·원료 기준)

하루 성분 합계 비교 기준. 비타민·무기질은 KDRI 상한섭취량, 기준 없는 원료는 I2710·I-0050 최대치('기준 섭취량'으로 표현).

생성: AI② (매핑표) · 범위: Must · 관련 요구사항: REQ-046

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| name | VARCHAR(200) | N | UK |  | 영양소·원료명. I2710·I-0050 원료명 그대로 (최장 107자라 12/11에 100 → 200자) |
| calc_unit | VARCHAR(20) | N |  |  | 계산 단위. mg / µg / g / 억CFU. 프로바이오틱스는 기준값(최대 3조 CFU)이 NUMERIC(12,4)에 들어가지 않아 억 CFU로 저장 (12/11) |
| limit_type | VARCHAR(15) | N |  |  | 기준 종류. KDRI_UL(상한) / REFERENCE_MAX(기준 섭취량) / NONE |
| limit_value | NUMERIC(12,4) | Y |  |  | 기준값 |
| limit_note | VARCHAR(300) | Y |  |  | 기준 메모. 예: 마그네슘은 보충제 섭취분에만 |
| limit_source | VARCHAR(50) | Y |  |  | 출처. KDRI 2025 / I2710 / I-0050 |

### 35. supplement_nutrient (영양제 함량)

기준규격 문구 파싱 결과. 단위 정규화 후 amount_calc끼리 더함. 파싱 못 한 함량은 0으로 넣지 않음.

생성: AI② (SQL 스크립트) · 범위: Must · 관련 요구사항: REQ-046

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| report_no | VARCHAR(20) | N | FK |  | 품목보고번호 (→ `supplement.report_no`, 삭제 시 CASCADE) |
| nutrient_id | BIGINT | N | FK |  | 영양소 ID (→ `nutrient.id`, 삭제 시 RESTRICT) |
| raw_text | VARCHAR(300) | N |  |  | 파싱 원문. 예: 비타민D : 표시량(10㎍/20g) |
| amount | NUMERIC(14,4) | N |  |  | 표시 함량. 원문 숫자. CFU처럼 10^10 이상이면 NUMERIC(14,4)를 넘으므로 억 CFU로 바꿔 적고 unit_raw에 '억CFU' (12/11) |
| unit_raw | VARCHAR(20) | N |  |  | 표시 단위 |
| amount_calc | NUMERIC(14,4) | N |  |  | 계산 단위 함량. 1일 섭취량 기준. 단위는 nutrient.calc_unit과 같음 (프로바이오틱스는 억 CFU, 12/11) |

복합·부분 고유 제약: `UNIQUE (report_no, nutrient_id)`

### 36. nutrient_drug_caution (영양제-약 주의)

원료 주의사항(127개 원료)의 약 계열 문구 ↔ ATC 계열. 먹는 약 계열과 겹치면 '주의 문구가 있어요'.

생성: AI② (매핑표) · 범위: Must · 관련 요구사항: REQ-047

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| nutrient_id | BIGINT | N | FK |  | 원료 ID (→ `nutrient.id`, 삭제 시 CASCADE) |
| atc_drug_class_id | BIGINT | N | FK |  | 약 계열 ID (→ `atc_drug_class.id`, 삭제 시 CASCADE) |
| caution_text | TEXT | N |  |  | 주의 원문. 출처로 표시 |
| caution_source | VARCHAR(20) | N |  |  | 출처. I2710 / I-0050 |

복합·부분 고유 제약: `UNIQUE (nutrient_id, atc_drug_class_id)`

### 37. raw_material_allergen (원재료-알레르기 매핑표)

원재료명 키워드(패각칼슘, 정제어유, 대두레시틴)를 식품 알레르기 분류로.

생성: AI② (매핑표) · 범위: Must · 관련 요구사항: REQ-048

| 컬럼명 | 데이터 타입 | NULL 허용 | KEY | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | BIGINT | N | PK | IDENTITY | ID. 대리키 |
| keyword | VARCHAR(100) | N |  |  | 원재료 키워드 |
| allergen_group_code | VARCHAR(30) | N | FK |  | 알레르기 분류 (→ `allergen_group.code`, 삭제 시 CASCADE) |

복합·부분 고유 제약: `UNIQUE (keyword, allergen_group_code)`

---

## 테이블 관계

| 관계 | 외래키 | 삭제 시 | 설명 |
| --- | --- | --- | --- |
| device_user 1 : N user_consent | `user_consent.device_user_id` | CASCADE | 기기 사용자 하나에 동의 이력 여러 개. 사용자 ID |
| device_user 1 : N user_disease | `user_disease.device_user_id` | CASCADE | 기기 사용자 하나에 사용자 질환 여러 개. 사용자 ID |
| disease 1 : N user_disease | `user_disease.disease_code` | RESTRICT | 질환 코드 하나에 사용자 질환 여러 개. 질환 코드 |
| device_user 1 : N user_allergy | `user_allergy.device_user_id` | CASCADE | 기기 사용자 하나에 사용자 알레르기 여러 개. 사용자 ID |
| dur_ingredient 1 : N user_allergy | `user_allergy.ingredient_code` | SET NULL | DUR 성분 하나에 사용자 알레르기 여러 개 (연결 없을 수 있음). DUR 성분 코드 |
| allergen_group 1 : N user_allergy | `user_allergy.allergen_group_code` | RESTRICT | 식품 알레르기 분류 하나에 사용자 알레르기 여러 개 (연결 없을 수 있음). 식품 알레르기 분류 |
| device_user 1 : N user_surgery | `user_surgery.device_user_id` | CASCADE | 기기 사용자 하나에 수술 이력 여러 개. 사용자 ID |
| device_user 1 : N procedure_schedule | `procedure_schedule.device_user_id` | CASCADE | 기기 사용자 하나에 시술·수술 일정 여러 개. 사용자 ID |
| procedure_schedule 1 : N procedure_held_medication | `procedure_held_medication.procedure_schedule_id` | CASCADE | 시술·수술 일정 하나에 시술 전 멈춤 약 여러 개. 시술 일정 ID |
| medication 1 : N procedure_held_medication | `procedure_held_medication.medication_id` | CASCADE | 내 약 하나에 시술 전 멈춤 약 여러 개. 내 약 ID |
| device_user 1 : N invite_code | `invite_code.owner_id` | CASCADE | 기기 사용자 하나에 보호자 초대 코드 여러 개. 복약자 ID |
| device_user 1 : N guardian_link | `guardian_link.patient_id` | CASCADE | 기기 사용자 하나에 보호자 연결 여러 개. 복약자 ID |
| device_user 1 : N guardian_link | `guardian_link.guardian_id` | CASCADE | 기기 사용자 하나에 보호자 연결 여러 개. 보호자 ID |
| invite_code 1 : N guardian_link | `guardian_link.invite_code_id` | SET NULL | 보호자 초대 코드 하나에 보호자 연결 여러 개 (연결 없을 수 있음). 사용한 초대 코드 |
| device_user 1 : N guardian_link | `guardian_link.disconnected_by_id` | SET NULL | 기기 사용자 하나에 보호자 연결 여러 개 (연결 없을 수 있음). 해제한 사용자 |
| device_user 1 : N registration_draft | `registration_draft.device_user_id` | CASCADE | 기기 사용자 하나에 작성 중 등록 여러 개. 사용자 ID |
| device_user 1 : N registration_draft | `registration_draft.target_user_id` | CASCADE | 기기 사용자 하나에 작성 중 등록 여러 개. 등록 대상 계정 |
| device_user 1 : N prescription | `prescription.device_user_id` | CASCADE | 기기 사용자 하나에 처방 묶음 여러 개. 사용자 ID |
| device_user 1 : N prescription | `prescription.registered_by_id` | SET NULL | 기기 사용자 하나에 처방 묶음 여러 개 (연결 없을 수 있음). 등록한 사용자 |
| device_user 1 : N medication | `medication.device_user_id` | CASCADE | 기기 사용자 하나에 내 약 여러 개. 사용자 ID |
| prescription 1 : N medication | `medication.prescription_id` | CASCADE | 처방 묶음 하나에 내 약 여러 개 (연결 없을 수 있음). 처방 묶음 ID |
| drug 1 : N medication | `medication.item_seq` | RESTRICT | 의약품 (허가정보) 하나에 내 약 여러 개 (연결 없을 수 있음). 품목기준코드 |
| supplement 1 : N medication | `medication.supplement_report_no` | RESTRICT | 영양제 (C003) 하나에 내 약 여러 개 (연결 없을 수 있음). 품목보고번호 |
| device_user 1 : N medication | `medication.registered_by_id` | SET NULL | 기기 사용자 하나에 내 약 여러 개 (연결 없을 수 있음). 등록한 사용자 |
| medication 1 : N medication | `medication.restarted_from_id` | SET NULL | 내 약 하나에 내 약 여러 개 (연결 없을 수 있음). 다시 먹기 원본 약 |
| medication 1 : N medication_schedule | `medication_schedule.medication_id` | CASCADE | 내 약 하나에 복용 시간 규칙 여러 개. 내 약 ID |
| device_user 1 : N dose_slot | `dose_slot.device_user_id` | CASCADE | 기기 사용자 하나에 복용 회차 여러 개. 사용자 ID |
| device_user 1 : N dose_record | `dose_record.device_user_id` | CASCADE | 기기 사용자 하나에 복용 기록 여러 개. 사용자 ID |
| medication 1 : N dose_record | `dose_record.medication_id` | CASCADE | 내 약 하나에 복용 기록 여러 개. 내 약 ID |
| dose_slot 1 : N dose_record | `dose_record.dose_slot_id` | CASCADE | 복용 회차 하나에 복용 기록 여러 개 (연결 없을 수 있음). 회차 ID |
| device_user 1 : N alarm | `alarm.receiver_id` | CASCADE | 기기 사용자 하나에 알림 여러 개. 수신자 ID |
| device_user 1 : N alarm | `alarm.sender_id` | SET NULL | 기기 사용자 하나에 알림 여러 개 (연결 없을 수 있음). 보낸 보호자 |
| dose_slot 1 : N alarm | `alarm.dose_slot_id` | CASCADE | 복용 회차 하나에 알림 여러 개. 회차 ID |
| guardian_link 1 : N alarm | `alarm.guardian_link_id` | CASCADE | 보호자 연결 하나에 알림 여러 개 (연결 없을 수 있음). 보호자 연결 ID |
| device_user 1 : N chat_session | `chat_session.device_user_id` | CASCADE | 기기 사용자 하나에 상담 세션 여러 개. 사용자 ID |
| chat_session 1 : N chat_message | `chat_message.chat_session_id` | CASCADE | 상담 세션 하나에 상담 메시지 여러 개. 세션 ID |
| chat_message 1 : N chat_action | `chat_action.chat_message_id` | CASCADE | 상담 메시지 하나에 상담 확인 카드 여러 개. 제안한 메시지 |
| medication 1 : N chat_action | `chat_action.medication_id` | CASCADE | 내 약 하나에 상담 확인 카드 여러 개 (연결 없을 수 있음). 대상 약 |
| drug 1 : 1 drug_easy_info | `drug_easy_info.item_seq` | CASCADE | 의약품 (허가정보) 하나에 e약은요 하나. 식별 관계. 품목기준코드 |
| drug 1 : 1 drug_pill | `drug_pill.item_seq` | CASCADE | 의약품 (허가정보) 하나에 낱알식별 하나. 식별 관계. 품목기준코드 |
| drug 1 : N drug_ingredient | `drug_ingredient.item_seq` | CASCADE | 의약품 (허가정보) 하나에 제품 성분 여러 개. 품목기준코드 |
| drug 1 : N drug_dosage_limit | `drug_dosage_limit.item_seq` | CASCADE | 의약품 (허가정보) 하나에 허가 용법 범위 여러 개. 품목기준코드 |
| dur_ingredient 1 : N dur_ingredient_map | `dur_ingredient_map.ingredient_code` | CASCADE | DUR 성분 하나에 DUR 성분-주성분 매핑 여러 개. 식별 관계. DUR 성분 코드 |
| dur_ingredient 1 : N dur_rule | `dur_rule.ingredient_code` | CASCADE | DUR 성분 하나에 DUR 성분 규칙 여러 개. 성분 코드 |
| dur_ingredient 1 : N dur_rule | `dur_rule.partner_ingredient_code` | CASCADE | DUR 성분 하나에 DUR 성분 규칙 여러 개 (연결 없을 수 있음). 상대 성분 코드 |
| drug 1 : N drug_caution | `drug_caution.item_seq` | CASCADE | 의약품 (허가정보) 하나에 음주·질환·수유 주의 여러 개. 품목기준코드 |
| disease 1 : N drug_caution | `drug_caution.disease_code` | SET NULL | 질환 코드 하나에 음주·질환·수유 주의 여러 개 (연결 없을 수 있음). 질환 코드 |
| drug 1 : N doc_chunk | `doc_chunk.item_seq` | CASCADE | 의약품 (허가정보) 하나에 RAG 문서 조각 여러 개. 품목기준코드 |
| supplement 1 : N supplement_nutrient | `supplement_nutrient.report_no` | CASCADE | 영양제 (C003) 하나에 영양제 함량 여러 개. 품목보고번호 |
| nutrient 1 : N supplement_nutrient | `supplement_nutrient.nutrient_id` | RESTRICT | 영양소·원료 기준 하나에 영양제 함량 여러 개. 영양소 ID |
| nutrient 1 : N nutrient_drug_caution | `nutrient_drug_caution.nutrient_id` | CASCADE | 영양소·원료 기준 하나에 영양제-약 주의 여러 개. 원료 ID |
| atc_drug_class 1 : N nutrient_drug_caution | `nutrient_drug_caution.atc_drug_class_id` | CASCADE | 약 계열 매핑표 하나에 영양제-약 주의 여러 개. 약 계열 ID |
| allergen_group 1 : N raw_material_allergen | `raw_material_allergen.allergen_group_code` | CASCADE | 식품 알레르기 분류 하나에 원재료-알레르기 매핑표 여러 개. 알레르기 분류 |

---

## 주요 제약조건

| 제약조건 | 설명 |
| --- | --- |
| device_user 삭제 시 CASCADE | 탈퇴 = 내 데이터 모두 삭제. 사용자 행을 지우면 건강 정보·약·복용 기록·알림·상담·임시 저장이 함께 지워지고 보호자 연결도 사라진다 (정책 1번) |
| prescription·`medication.registered_by_id` SET NULL | 보호자가 대신 등록한 약은 보호자가 탈퇴해도 복약자 쪽에 남고 등록자만 비워진다 |
| `device_user.device_token_hash` UNIQUE | 기기 토큰 하나는 계정 하나에만 쓰인다. 원문 토큰은 저장하지 않는다 |
| guardian_link 부분 UNIQUE (patient_id), (guardian_id) WHERE link_status = 'CONNECTED' | 복약자와 보호자는 1:1로만 연결한다. 이미 연결돼 있으면 해제한 뒤에 새로 연결할 수 있다 (정책 1번) |
| guardian_link CHECK patient_id <> guardian_id | 자기 자신을 보호자로 연결할 수 없다 |
| user_consent UNIQUE (device_user_id, consent_type, terms_version) | 약관 버전별로 동의 항목당 한 행. 보호자 연결 시 복약자의 GUARDIAN_SHARE 동의를 확인한다 |
| registration_draft UNIQUE (device_user_id, target_user_id) | 작성자 한 명이 등록 대상 계정별로 작성 중 등록을 하나만 가진다. 있으면 덮어쓴다. 대신 등록 중이면 작성자(보호자) 계정에 저장하고, [임시 저장 취소]를 누르면 행을 지운다 |
| registration_draft CHECK current_step·draft_json | 이어서 할 화면은 SCR-012~016 중 하나. 작성 내용은 version 키가 있어야 하고 100KB 이하 (REG-03, 12/9) |
| medication CHECK 품목 연결 | 처방약·일반의약품은 item_seq, 영양제는 supplement_report_no가 반드시 있어야 한다. '확인 필요' 약은 저장할 수 없다 (정책 2번) |
| medication CHECK 기간 | 계속 먹어요·필요할 때만은 종료일이 없고, 그 외에는 종료일이 시작일부터 90일 안이어야 한다 (직접 입력 1~90일) |
| medication CHECK prescription_id | 처방 묶음에는 처방약만 들어간다 |
| medication CHECK restarted_from_id | 다시 먹기 원본은 자기 자신일 수 없다. 원본 약이 지워지면 NULL (DRW-05) |
| medication_schedule UNIQUE (medication_id, slot_type) | 약 하나는 시간대마다 복용 규칙 하나만 가진다. 취침 전 복용은 BEDTIME 시간대만 쓴다 |
| dose_slot UNIQUE (device_user_id, scheduled_at) | 같은 시각의 약은 알림 하나(회차 하나)로 묶는다 |
| dose_record UNIQUE (dose_slot_id, medication_id) | 한 회차에서 약 하나는 기록 하나. 이미 기록된 복용을 다시 체크하면 기존 기록을 유지한다 |
| dose_record CHECK 회차 없는 기록 | 필요할 때만 복용처럼 회차가 없는 기록은 TAKEN만 가능하다 |
| alarm CHECK 마지막 알림 | 4단계(마지막) 알림에서는 미루기(SNOOZE)를 할 수 없다 (정책 3번) |
| alarm CHECK NUDGE | 알림 한 번 더(NUDGE)는 보낸 보호자(sender_id)가 있어야 하고, 다른 알림은 없어야 한다 |
| alarm CHECK guardian_link_id | 복용 알림(DOSE)은 연결 ID가 없고, 보호자 관련 알림은 반드시 있다. 연결이 CONNECTED일 때만 조회에 돌려준다 (ALM-01, 12/9) |
| `chat_session.expires_at` NOT NULL | 상담 대화는 마지막 메시지 기준 1년 보관 후 삭제한다 (12/8 확정) |
| chat_action CHECK 확인 상태 | PENDING이 아니면 확인·거절 일시가 있어야 한다. AI 제안은 사용자가 확인한 뒤에만 반영한다 |
| user_allergy CHECK 식품 알레르기 | 식품 알레르기는 알레르기 분류 코드가 있어야 원재료 알레르기 확인에 쓸 수 있다 |
| drug_ingredient CHECK 기준 분량 | per_amount·per_unit은 모두 있거나 모두 없다. per_amount는 0보다 크다 (12/29) |
| dur_rule CHECK 병용금기 | 병용금기 규칙은 상대 성분이 반드시 있다. DUR의 '삭제' 표시 행은 적재하지 않는다 |
| dur_rule CHECK 연령 기준 | age_value·age_unit·age_condition은 모두 있거나 모두 없다. 비교는 생년월일에 단위만큼 더한 날짜로 한다 (일 단위 변환 없음, 12/15) |
| dur_rule CHECK 임부 등급 | pregnancy_grade는 1 또는 2이고, 임부금기(PREGNANCY) 규칙에만 들어간다 (12/15) |
| dur_rule CHECK 상대 복합 조건 | partner_mix_ingredients는 병용금기(CONTRAINDICATION) 규칙에만 들어간다. 값이 있으면 상대 성분이 이 성분들과 함께 든 복합제일 때만 금기 (12/15) |

---

## 작성 시 주의사항

- 테이블명과 컬럼명은 팀에서 정한 네이밍 규칙을 따른다.
- PK, FK, UNIQUE 제약조건을 명확하게 작성한다.
- Java Entity 필드명과 DB 컬럼명이 어떻게 연결되는지 팀원들이 이해할 수 있도록 작성한다.
- Enum으로 관리할 값은 어떤 값이 들어갈 수 있는지 설명에 함께 작성한다.
- 테이블 정의서가 바뀌면 ERD와 Entity 코드도 함께 수정해야 한다.
