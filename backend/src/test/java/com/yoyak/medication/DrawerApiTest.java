package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import jakarta.persistence.EntityManagerFactory;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import org.hibernate.SessionFactory;
import org.hibernate.stat.Statistics;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// DRW-01 약 서랍 조회. 약 이름은 시연용 가상 이름이다 (실제 처방 정보 아님)
// SQL 실행 횟수(N+1)를 세려고 Hibernate 통계를 켠다. 세션마다 찍히는 통계 로그는 끈다
@SpringBootTest(properties = {
    "spring.jpa.properties.hibernate.generate_statistics=true",
    "logging.level.org.hibernate.engine.internal.StatisticalLoggingSessionEventListener=WARN"
})
@Transactional
class DrawerApiTest {

    private static final String TOKEN = "drawer-test-token";
    private static final String OTHER_TOKEN = "drawer-test-other-token";
    private static final String URL = "/api/v1/medications";
    private static final String ITEM_SEQ = "202106092";

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private JdbcClient jdbcClient;

    @Autowired
    private DrawerService drawerService;

    @Autowired
    private EntityManagerFactory entityManagerFactory;

    private MockMvc mockMvc;
    private DeviceUser user;
    private DeviceUser other;
    private LocalDate today;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        user = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
        other = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(OTHER_TOKEN)));
        deviceUserRepository.flush();
        today = LocalDate.now(ClockConfig.KST);
    }

    @Test
    @DisplayName("약이 없으면 개수 0과 빈 목록")
    void empty() throws Exception {
        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.counts.prescription").value(0))
            .andExpect(jsonPath("$.data.counts.otc").value(0))
            .andExpect(jsonPath("$.data.counts.supplement").value(0))
            .andExpect(jsonPath("$.data.prescriptions", hasSize(0)))
            .andExpect(jsonPath("$.data.otc", hasSize(0)))
            .andExpect(jsonPath("$.data.supplements", hasSize(0)));
    }

    @Test
    @DisplayName("처방약은 처방 이름으로 묶고, 일반의약품·영양제는 따로 나눈다")
    void groupsByType() throws Exception {
        long prescriptionId = insertPrescription(user, "감기약", today.minusDays(1));
        long first = insertDrug(user, prescriptionId, "PRESCRIPTION", "○○정", "CUSTOM", today, today.plusDays(2));
        insertSchedule(first, "AFTER_MEAL", "BREAKFAST", 30);
        insertSchedule(first, "AFTER_MEAL", "LUNCH", 30);
        insertSchedule(first, "AFTER_MEAL", "DINNER", 30);
        insertDrug(user, prescriptionId, "PRESCRIPTION", "△△정", "CUSTOM", today, today.plusDays(2));
        insertDrug(user, null, "OTC", "□□정", "AS_NEEDED", today, null);
        insertSupplement(user, "○○ 멀티비타민");

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.counts.prescription").value(2))
            .andExpect(jsonPath("$.data.counts.otc").value(1))
            .andExpect(jsonPath("$.data.counts.supplement").value(1))
            .andExpect(jsonPath("$.data.prescriptions", hasSize(1)))
            .andExpect(jsonPath("$.data.prescriptions[0].prescriptionId").value(prescriptionId))
            .andExpect(jsonPath("$.data.prescriptions[0].prescriptionName").value("감기약"))
            .andExpect(jsonPath("$.data.prescriptions[0].dispensedDate").value(today.minusDays(1).toString()))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[*].displayName", contains("○○정", "△△정")))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].doseText")
                .value("1회 1정 · 하루 3번 · 아침·점심·저녁 식후 30분"))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].durationType").value("CUSTOM"))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].endDate").value(today.plusDays(2).toString()))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].remainingDays").value(2))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].totalDays").value(3))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].isAsNeeded").value(false))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].isRegisteredByGuardian").value(false))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[0].warningTypes", hasSize(0)))
            .andExpect(jsonPath("$.data.otc[0].displayName").value("□□정"))
            .andExpect(jsonPath("$.data.otc[0].doseText").value("1회 1정 · 필요할 때"))
            .andExpect(jsonPath("$.data.otc[0].isAsNeeded").value(true))
            .andExpect(jsonPath("$.data.otc[0].remainingDays").value(nullValue()))
            .andExpect(jsonPath("$.data.otc[0].totalDays").value(nullValue()))
            .andExpect(jsonPath("$.data.supplements[0].displayName").value("○○ 멀티비타민"))
            .andExpect(jsonPath("$.data.supplements[0].doseText").value("1회 1정 · 하루 1번"));
    }

    @Test
    @DisplayName("SAF-02 연결 전에는 경고 요약을 0건으로 채우지 않고 null로 둔다")
    void warningSummaryIsNullBeforeSaf02() throws Exception {
        // 0건으로 보내면 화면이 확인하지 않은 상태에서 "겹치는 약이 없어요"를 보여 준다
        insertDrug(user, null, "OTC", "□□정", "CONTINUOUS", today, null);

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.warningSummary").value(nullValue()))
            .andExpect(jsonPath("$.data.warningUnavailable").value(false));
    }

    @Test
    @DisplayName("중단한 약, 기간이 끝난 약, 다른 사람의 약은 뺀다")
    void onlyActiveOwnMedications() throws Exception {
        insertDrug(user, null, "OTC", "먹는 중", "CONTINUOUS", today, null);
        long stopped = insertDrug(user, null, "OTC", "중단함", "CONTINUOUS", today, null);
        jdbcClient.sql("UPDATE medication SET medication_status = 'STOPPED', stopped_at = now() WHERE id = :id")
            .param("id", stopped)
            .update();
        long completed = insertDrug(user, null, "OTC", "끝남", "TODAY", today, today);
        jdbcClient.sql("UPDATE medication SET medication_status = 'COMPLETED' WHERE id = :id")
            .param("id", completed)
            .update();
        // 어제 끝났는데 아직 COMPLETED로 바뀌지 않은 약 (매일 상태를 바꾸는 작업 전)
        insertDrug(user, null, "OTC", "어제 끝남", "CUSTOM", today.minusDays(3), today.minusDays(1));
        insertDrug(other, null, "OTC", "다른 사람 약", "CONTINUOUS", today, null);

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.counts.otc").value(1))
            .andExpect(jsonPath("$.data.otc[*].displayName", contains("먹는 중")));
    }

    @Test
    @DisplayName("오늘 끝나는 약은 D-0으로 보여 주고, 계속 먹는 약은 남은 기간이 없다")
    void remainingDays() throws Exception {
        insertDrug(user, null, "OTC", "오늘 끝", "TODAY", today, today);
        insertDrug(user, null, "OTC", "계속", "CONTINUOUS", today, null);

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.otc[0].remainingDays").value(0))
            .andExpect(jsonPath("$.data.otc[0].totalDays").value(1))
            .andExpect(jsonPath("$.data.otc[1].remainingDays").value(nullValue()))
            .andExpect(jsonPath("$.data.otc[1].totalDays").value(nullValue()));
    }

    @Test
    @DisplayName("복용법 문구: 소수 투약량, 시점별 묶기, 취침 전")
    void doseText() throws Exception {
        long medicationId = jdbcClient.sql("""
                INSERT INTO medication (device_user_id, medication_type, item_seq, display_name,
                    dose_amount, dose_unit, daily_frequency, duration_type, start_date, end_date,
                    medication_status, registration_channel)
                VALUES (:userId, 'OTC', :itemSeq, '반 알', 0.5, '정', 2, 'CONTINUOUS',
                    :today, null, 'ACTIVE', 'SEARCH')
                RETURNING id
                """)
            .param("userId", user.getId())
            .param("itemSeq", ITEM_SEQ)
            .param("today", today)
            .query(Long.class)
            .single();
        insertSchedule(medicationId, "BEDTIME", "BEDTIME", 30);
        insertSchedule(medicationId, "AFTER_MEAL", "DINNER", 30);

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.otc[0].doseText").value("1회 0.5정 · 하루 2번 · 저녁 식후 30분 · 취침 30분 전"));
    }

    @Test
    @DisplayName("보호자가 대신 등록한 약은 isRegisteredByGuardian이 true")
    void registeredByGuardian() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "보호자 등록", "CONTINUOUS", today, null);
        jdbcClient.sql("UPDATE medication SET registered_by_id = :guardianId WHERE id = :id")
            .param("guardianId", other.getId())
            .param("id", medicationId)
            .update();
        long self = insertDrug(user, null, "OTC", "본인 등록", "CONTINUOUS", today, null);
        jdbcClient.sql("UPDATE medication SET registered_by_id = :userId WHERE id = :id")
            .param("userId", user.getId())
            .param("id", self)
            .update();

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.otc[0].isRegisteredByGuardian").value(true))
            .andExpect(jsonPath("$.data.otc[1].isRegisteredByGuardian").value(false));
    }

    @Test
    @DisplayName("처방 이름이 같아도 다른 처방이면 따로 묶는다 (처방 ID 기준)")
    void groupsByPrescriptionIdNotName() throws Exception {
        long older = insertPrescription(user, "감기약", today.minusDays(10));
        insertDrug(user, older, "PRESCRIPTION", "○○정", "CONTINUOUS", today.minusDays(10), null);
        long newer = insertPrescription(user, "감기약", today);
        insertDrug(user, newer, "PRESCRIPTION", "△△정", "CUSTOM", today, today.plusDays(2));

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.prescriptions", hasSize(2)))
            .andExpect(jsonPath("$.data.prescriptions[*].prescriptionId", contains((int) older, (int) newer)))
            .andExpect(jsonPath("$.data.prescriptions[0].medications[*].displayName", contains("○○정")))
            .andExpect(jsonPath("$.data.prescriptions[1].medications[*].displayName", contains("△△정")));
    }

    @Test
    @DisplayName("내일부터 먹는 약도 보여 주고, 남은 기간은 오늘 기준·총 일수는 시작일 기준으로 센다")
    void futureStartDate() throws Exception {
        // 밤늦게 등록하면 시작일이 내일이 된다. 내일부터 3일: 끝나는 날은 오늘+3
        insertDrug(user, null, "OTC", "내일부터", "THREE_DAYS", today.plusDays(1), today.plusDays(3));

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.otc[0].displayName").value("내일부터"))
            .andExpect(jsonPath("$.data.otc[0].remainingDays").value(3))
            .andExpect(jsonPath("$.data.otc[0].totalDays").value(3));
    }

    @Test
    @DisplayName("하루 횟수·복용 시점이 없으면 채우지 않고 1회 투약량만 보여 준다")
    void doseTextDoesNotFillMissingValues() throws Exception {
        jdbcClient.sql("""
                INSERT INTO medication (device_user_id, medication_type, item_seq, display_name,
                    dose_amount, dose_unit, daily_frequency, duration_type, start_date, end_date,
                    medication_status, registration_channel)
                VALUES (:userId, 'OTC', :itemSeq, '횟수 없음', 2, '캡슐', null, 'CONTINUOUS',
                    :today, null, 'ACTIVE', 'SEARCH')
                """)
            .param("userId", user.getId())
            .param("itemSeq", ITEM_SEQ)
            .param("today", today)
            .update();

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.otc[0].doseText").value("1회 2캡슐"));
    }

    @Test
    @DisplayName("약이 많아도 SQL은 약 목록 1번, 복용 시점 1번만 실행한다 (N+1 없음)")
    void noNPlusOneQueries() {
        long prescriptionA = insertPrescription(user, "감기약", today);
        long prescriptionB = insertPrescription(user, "위장약", today);
        for (int i = 0; i < 3; i++) {
            long a = insertDrug(user, prescriptionA, "PRESCRIPTION", "A" + i, "CONTINUOUS", today, null);
            insertSchedule(a, "AFTER_MEAL", "BREAKFAST", 30);
            insertDrug(user, prescriptionB, "PRESCRIPTION", "B" + i, "CONTINUOUS", today, null);
        }
        long guardianRegistered = insertDrug(user, null, "OTC", "보호자 등록", "CONTINUOUS", today, null);
        jdbcClient.sql("UPDATE medication SET registered_by_id = :guardianId WHERE id = :id")
            .param("guardianId", other.getId())
            .param("id", guardianRegistered)
            .update();
        insertSupplement(user, "○○ 멀티비타민");
        Statistics statistics = entityManagerFactory.unwrap(SessionFactory.class).getStatistics();
        statistics.clear();

        DrawerResponse drawer = drawerService.getDrawer(user.getId());

        assertThat(drawer.counts().prescription()).isEqualTo(6);
        assertThat(drawer.prescriptions()).hasSize(2);
        assertThat(statistics.getPrepareStatementCount()).isEqualTo(2);
    }

    @Test
    @DisplayName("기기 토큰이 없으면 401")
    void unauthorized() throws Exception {
        mockMvc.perform(get(URL))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    private long insertPrescription(DeviceUser owner, String name, LocalDate dispensedDate) {
        return jdbcClient.sql("""
                INSERT INTO prescription (device_user_id, prescription_name, dispensed_date)
                VALUES (:userId, :name, :dispensedDate)
                RETURNING id
                """)
            .param("userId", owner.getId())
            .param("name", name)
            .param("dispensedDate", dispensedDate)
            .query(Long.class)
            .single();
    }

    private long insertDrug(DeviceUser owner, Long prescriptionId, String medicationType, String displayName,
                            String durationType, LocalDate startDate, LocalDate endDate) {
        return jdbcClient.sql("""
                INSERT INTO medication (device_user_id, prescription_id, medication_type, item_seq,
                    display_name, dose_amount, dose_unit, daily_frequency, duration_type,
                    start_date, end_date, medication_status, registration_channel)
                VALUES (:userId, :prescriptionId, :medicationType, :itemSeq, :displayName, 1, '정',
                    :dailyFrequency, :durationType, :startDate, :endDate, 'ACTIVE', 'ENVELOPE')
                RETURNING id
                """)
            .param("userId", owner.getId())
            .param("prescriptionId", prescriptionId)
            .param("medicationType", medicationType)
            .param("itemSeq", ITEM_SEQ)
            .param("displayName", displayName)
            .param("dailyFrequency", "AS_NEEDED".equals(durationType) ? null : 3)
            .param("durationType", durationType)
            .param("startDate", startDate)
            .param("endDate", endDate)
            .query(Long.class)
            .single();
    }

    // 로컬 DB에 적재된 영양제 하나를 쓴다 (supplement_report_no는 supplement를 참조한다)
    private void insertSupplement(DeviceUser owner, String displayName) {
        String reportNo = jdbcClient.sql("SELECT report_no FROM supplement ORDER BY report_no LIMIT 1")
            .query(String.class)
            .single();
        jdbcClient.sql("""
                INSERT INTO medication (device_user_id, medication_type, supplement_report_no, display_name,
                    dose_amount, dose_unit, daily_frequency, duration_type, start_date, end_date,
                    medication_status, registration_channel)
                VALUES (:userId, 'SUPPLEMENT', :reportNo, :displayName, 1, '정', 1, 'CONTINUOUS',
                    :today, null, 'ACTIVE', 'SEARCH')
                """)
            .param("userId", owner.getId())
            .param("reportNo", reportNo)
            .param("displayName", displayName)
            .param("today", today)
            .update();
    }

    private void insertSchedule(long medicationId, String timingType, String slotType, int offsetMinutes) {
        jdbcClient.sql("""
                INSERT INTO medication_schedule (medication_id, timing_type, slot_type, offset_minutes)
                VALUES (:medicationId, :timingType, :slotType, :offsetMinutes)
                """)
            .param("medicationId", medicationId)
            .param("timingType", timingType)
            .param("slotType", slotType)
            .param("offsetMinutes", offsetMinutes)
            .update();
    }
}
