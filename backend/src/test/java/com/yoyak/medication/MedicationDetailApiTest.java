package com.yoyak.medication;

import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// DRW-02 약 상세 조회. 약 이름은 시연용 가상 이름이다 (실제 처방 정보 아님)
@SpringBootTest
@Transactional
class MedicationDetailApiTest {

    private static final String TOKEN = "detail-test-token";
    private static final String OTHER_TOKEN = "detail-test-other-token";
    private static final String URL = "/api/v1/medications/{medicationId}";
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
    @DisplayName("처방약 상세: 등록 정보와 처방 이름·조제일, 남은 기간, 복용법 문구")
    void prescriptionDetail() throws Exception {
        long prescriptionId = insertPrescription("감기약", today.minusDays(1));
        long medicationId = insertDrug(user, prescriptionId, "PRESCRIPTION", "CUSTOM", today, today.plusDays(2));
        insertSchedule(medicationId, "AFTER_MEAL", "BREAKFAST", 30);
        insertSchedule(medicationId, "AFTER_MEAL", "DINNER", 30);

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.medicationId").value(medicationId))
            .andExpect(jsonPath("$.data.medicationType").value("PRESCRIPTION"))
            .andExpect(jsonPath("$.data.displayName").value("○○정"))
            .andExpect(jsonPath("$.data.prescriptionName").value("감기약"))
            .andExpect(jsonPath("$.data.registrationChannel").value("ENVELOPE"))
            .andExpect(jsonPath("$.data.isRegisteredByGuardian").value(false))
            .andExpect(jsonPath("$.data.dispensedDate").value(today.minusDays(1).toString()))
            .andExpect(jsonPath("$.data.totalDays").value(3))
            .andExpect(jsonPath("$.data.doseText").value("1회 1정 · 하루 2번 · 아침·저녁 식후 30분"))
            .andExpect(jsonPath("$.data.startDate").value(today.toString()))
            .andExpect(jsonPath("$.data.endDate").value(today.plusDays(2).toString()))
            .andExpect(jsonPath("$.data.remainingDays").value(2));
    }

    @Test
    @DisplayName("DRG-01·SAF-02 연결 전에는 효능·음주 주의·함께 먹는 약을 모두 null로 둔다")
    void aiFieldsAreNullBeforeConnection() throws Exception {
        // 빈 목록이나 hasCaution false를 보내면 화면이 확인한 결과처럼 보여 준다
        long medicationId = insertDrug(user, null, "OTC", "CONTINUOUS", today, null);

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.info").value(nullValue()))
            .andExpect(jsonPath("$.data.alcoholCaution").value(nullValue()))
            .andExpect(jsonPath("$.data.withOtherMedications").value(nullValue()));
    }

    @Test
    @DisplayName("일반의약품은 처방 이름·조제일이 없고, 계속 먹는 약은 남은 기간·총 일수가 없다")
    void otcWithoutEnd() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "CONTINUOUS", today, null);

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.medicationType").value("OTC"))
            .andExpect(jsonPath("$.data.prescriptionName").value(nullValue()))
            .andExpect(jsonPath("$.data.dispensedDate").value(nullValue()))
            .andExpect(jsonPath("$.data.endDate").value(nullValue()))
            .andExpect(jsonPath("$.data.remainingDays").value(nullValue()))
            .andExpect(jsonPath("$.data.totalDays").value(nullValue()));
    }

    @Test
    @DisplayName("중단한 본인 약도 상세를 볼 수 있다 (지난 약에서 열 때)")
    void stoppedMedication() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "CONTINUOUS", today, null);
        jdbcClient.sql("UPDATE medication SET medication_status = 'STOPPED', stopped_at = now() WHERE id = :id")
            .param("id", medicationId)
            .update();

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.medicationId").value(medicationId));
    }

    @Test
    @DisplayName("기간이 끝난 약은 남은 기간 없이 끝나는 날·총 일수만 준다 (0을 주면 화면이 '오늘까지'로 보여 준다)")
    void endedMedicationHasNoRemainingDays() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "THREE_DAYS", today.minusDays(4), today.minusDays(2));
        jdbcClient.sql("UPDATE medication SET medication_status = 'COMPLETED' WHERE id = :id")
            .param("id", medicationId)
            .update();

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.endDate").value(today.minusDays(2).toString()))
            .andExpect(jsonPath("$.data.remainingDays").value(nullValue()))
            .andExpect(jsonPath("$.data.totalDays").value(3));
    }

    @Test
    @DisplayName("끝나는 날이 남았어도 중단한 약은 남은 기간이 없다")
    void stoppedMedicationHasNoRemainingDays() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "CUSTOM", today.minusDays(1), today.plusDays(5));
        jdbcClient.sql("UPDATE medication SET medication_status = 'STOPPED', stopped_at = now() WHERE id = :id")
            .param("id", medicationId)
            .update();

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.remainingDays").value(nullValue()));
    }

    @Test
    @DisplayName("보호자가 대신 등록한 약은 isRegisteredByGuardian이 true")
    void registeredByGuardian() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "CONTINUOUS", today, null);
        jdbcClient.sql("UPDATE medication SET registered_by_id = :guardianId WHERE id = :id")
            .param("guardianId", other.getId())
            .param("id", medicationId)
            .update();

        detail(medicationId, TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.isRegisteredByGuardian").value(true));
    }

    @Test
    @DisplayName("다른 사람의 약은 403 FORBIDDEN")
    void otherUsersMedication() throws Exception {
        long medicationId = insertDrug(other, null, "OTC", "CONTINUOUS", today, null);

        detail(medicationId, TOKEN)
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
    }

    @Test
    @DisplayName("없는 약은 404 MEDICATION_NOT_FOUND")
    void notFound() throws Exception {
        detail(Long.MAX_VALUE, TOKEN)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("MEDICATION_NOT_FOUND"))
            .andExpect(jsonPath("$.message").value("약 정보를 찾을 수 없습니다."));
    }

    @Test
    @DisplayName("기기 토큰이 없으면 401")
    void unauthorized() throws Exception {
        long medicationId = insertDrug(user, null, "OTC", "CONTINUOUS", today, null);

        mockMvc.perform(get(URL, medicationId))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    private ResultActions detail(long medicationId, String token) throws Exception {
        return mockMvc.perform(get(URL, medicationId).header("X-Device-Token", token));
    }

    private long insertPrescription(String name, LocalDate dispensedDate) {
        return jdbcClient.sql("""
                INSERT INTO prescription (device_user_id, prescription_name, dispensed_date)
                VALUES (:userId, :name, :dispensedDate)
                RETURNING id
                """)
            .param("userId", user.getId())
            .param("name", name)
            .param("dispensedDate", dispensedDate)
            .query(Long.class)
            .single();
    }

    private long insertDrug(DeviceUser owner, Long prescriptionId, String medicationType, String durationType,
                            LocalDate startDate, LocalDate endDate) {
        return jdbcClient.sql("""
                INSERT INTO medication (device_user_id, prescription_id, medication_type, item_seq,
                    display_name, dose_amount, dose_unit, daily_frequency, duration_type,
                    start_date, end_date, medication_status, registration_channel)
                VALUES (:userId, :prescriptionId, :medicationType, :itemSeq, '○○정', 1, '정',
                    2, :durationType, :startDate, :endDate, 'ACTIVE', 'ENVELOPE')
                RETURNING id
                """)
            .param("userId", owner.getId())
            .param("prescriptionId", prescriptionId)
            .param("medicationType", medicationType)
            .param("itemSeq", ITEM_SEQ)
            .param("durationType", durationType)
            .param("startDate", startDate)
            .param("endDate", endDate)
            .query(Long.class)
            .single();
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
