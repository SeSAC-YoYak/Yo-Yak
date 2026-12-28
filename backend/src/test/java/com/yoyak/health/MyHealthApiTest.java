package com.yoyak.health;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.hasSize;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class MyHealthApiTest {

    private static final String PATIENT_TOKEN = "my-health-patient-token";
    private static final String GUARDIAN_TOKEN = "my-health-guardian-token";
    private static final String OTC_ITEM_SEQ = "202106092";

    private static final String HEALTH_BODY = """
        {
          "drugAllergies": [
            {"inputName": "페니실린계 항생제", "ingredientCode": null, "atcCode": "J01C"}
          ],
          "foodAllergenCodes": ["OYSTER"],
          "diseaseCodes": [%s],
          "surgeries": [{"surgeryName": "백내장 수술", "surgeryDate": "%s"}],
          "isPregnant": false,
          "isLactating": null
        }
        """;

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
    private GuardianLinkRepository guardianLinkRepository;

    @Autowired
    private HealthInfoService healthInfoService;

    @Autowired
    private JdbcClient jdbcClient;

    @Autowired
    private EntityManager entityManager;

    private MockMvc mockMvc;
    private DeviceUser patient;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(PATIENT_TOKEN)));
        patient.saveBasicInfo("김순자", LocalDate.of(1954, 3, 2));
    }

    @Test
    @DisplayName("HLT-01 건강 정보를 넣은 적이 없으면 빈 목록과 null을 돌려준다")
    void getEmptyHealth() throws Exception {
        mockMvc.perform(get("/api/v1/me/health").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.drugAllergies", hasSize(0)))
            .andExpect(jsonPath("$.data.foodAllergies", hasSize(0)))
            .andExpect(jsonPath("$.data.diseases", hasSize(0)))
            .andExpect(jsonPath("$.data.surgeries", hasSize(0)))
            .andExpect(jsonPath("$.data.isPregnant").doesNotExist())
            .andExpect(jsonPath("$.data.healthCheckedAt").doesNotExist())
            .andExpect(jsonPath("$.data.guardianName").doesNotExist());
    }

    @Test
    @DisplayName("HLT-01 저장된 건강 정보와 연결된 보호자 이름을 돌려준다")
    void getHealth() throws Exception {
        saveHealth();
        connectGuardian("010-9876-5432");

        mockMvc.perform(get("/api/v1/me/health").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.drugAllergies[0].allergyId").isNumber())
            .andExpect(jsonPath("$.data.drugAllergies[0].inputName").value("페니실린계 항생제"))
            .andExpect(jsonPath("$.data.drugAllergies[0].atcCode").value("J01C"))
            .andExpect(jsonPath("$.data.foodAllergies[0].allergenGroupCode").value("OYSTER"))
            .andExpect(jsonPath("$.data.foodAllergies[0].name").value("굴"))
            .andExpect(jsonPath("$.data.diseases[*].diseaseCode", contains("HYPERTENSION", "DIABETES")))
            .andExpect(jsonPath("$.data.surgeries[0].surgeryName").value("백내장 수술"))
            .andExpect(jsonPath("$.data.surgeries[0].surgeryDate").value("2023-05-10"))
            .andExpect(jsonPath("$.data.isPregnant").value(false))
            .andExpect(jsonPath("$.data.healthCheckedAt").isNotEmpty())
            .andExpect(jsonPath("$.data.guardianName").value("김민수"));
    }

    @Test
    @DisplayName("HLT-01 최근 확인 시각은 한국 시각으로 준다 (오전 9시 전에 저장해도 날짜가 하루 전으로 보이지 않게)")
    void healthCheckedAtInKst() throws Exception {
        saveHealth();
        deviceUserRepository.flush();
        // 한국 시각 12/28 오전 8시 = UTC 12/27 23시
        jdbcClient.sql("UPDATE device_user SET health_checked_at = :at WHERE id = :id")
            .param("at", OffsetDateTime.parse("2026-12-27T23:00:00Z"))
            .param("id", patient.getId())
            .update();
        entityManager.clear();

        mockMvc.perform(get("/api/v1/me/health").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.healthCheckedAt").value("2026-12-28T08:00:00+09:00"));
    }

    @Test
    @DisplayName("HLT-02 보낸 목록으로 통째로 바꾸고 최근 확인 시각을 남긴다")
    void updateHealth() throws Exception {
        saveHealth();

        String body = HEALTH_BODY.formatted("\"ASTHMA\"", "2020-01-01")
            .replace("\"foodAllergenCodes\": [\"OYSTER\"]", "\"foodAllergenCodes\": []");
        mockMvc.perform(put("/api/v1/me/health")
                .header("X-Device-Token", PATIENT_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content(body))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("저장했어요."))
            .andExpect(jsonPath("$.data.diseases[*].diseaseCode", contains("ASTHMA")))
            .andExpect(jsonPath("$.data.foodAllergies", hasSize(0)))
            .andExpect(jsonPath("$.data.surgeries", hasSize(1)))
            .andExpect(jsonPath("$.data.surgeries[0].surgeryDate").value("2020-01-01"))
            .andExpect(jsonPath("$.data.healthCheckedAt").isNotEmpty());

        assertThat(patient.getHealthCheckedAt()).isNotNull();
    }

    @Test
    @DisplayName("HLT-02 없는 질환 코드면 400이고 기존 정보는 그대로 남는다")
    void rejectUnknownDisease() throws Exception {
        saveHealth();

        mockMvc.perform(put("/api/v1/me/health")
                .header("X-Device-Token", PATIENT_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content(HEALTH_BODY.formatted("\"NOT_A_DISEASE\"", "2020-01-01")))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        mockMvc.perform(get("/api/v1/me/health").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(jsonPath("$.data.diseases", hasSize(2)));
    }

    @Test
    @DisplayName("HLT-02 수술 일자가 미래면 400")
    void rejectFutureSurgery() throws Exception {
        String future = LocalDate.now().plusDays(10).toString();
        mockMvc.perform(put("/api/v1/me/health")
                .header("X-Device-Token", PATIENT_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content(HEALTH_BODY.formatted("", future)))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("기기 토큰이 없으면 401")
    void rejectWithoutToken() throws Exception {
        mockMvc.perform(get("/api/v1/me/health"))
            .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/v1/me/emergency-card"))
            .andExpect(status().isUnauthorized());
    }

    @Test
    @DisplayName("HLT-05 이름·알레르기·복용 중인 약·영양제·질환·보호자 연락처를 한 번에 돌려준다")
    void getEmergencyCard() throws Exception {
        saveHealth();
        connectGuardian("010-9876-5432");
        insertMedication("OTC", OTC_ITEM_SEQ, null, "타이레놀정", "ACTIVE");
        insertMedication("OTC", OTC_ITEM_SEQ, null, "다 먹은 약", "COMPLETED");
        String supplementReportNo = anySupplementReportNo();
        if (supplementReportNo != null) {
            insertMedication("SUPPLEMENT", null, supplementReportNo, "오메가3", "ACTIVE");
        }

        var result = mockMvc.perform(get("/api/v1/me/emergency-card").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.name").value("김순자"))
            .andExpect(jsonPath("$.data.birthDate").value("1954-03-02"))
            .andExpect(jsonPath("$.data.allergies", contains("페니실린계 항생제", "굴")))
            .andExpect(jsonPath("$.data.medications", hasSize(1)))
            .andExpect(jsonPath("$.data.medications[0].displayName").value("타이레놀정"))
            .andExpect(jsonPath("$.data.medications[0].doseText").value("1회 1정 · 하루 3번"))
            .andExpect(jsonPath("$.data.diseases", contains("고혈압", "당뇨병")))
            .andExpect(jsonPath("$.data.guardian.name").value("김민수"))
            .andExpect(jsonPath("$.data.guardian.phone").value("010-9876-5432"));

        if (supplementReportNo != null) {
            result.andExpect(jsonPath("$.data.supplements[0].displayName").value("오메가3"));
        }
    }

    @Test
    @DisplayName("HLT-05 보호자가 없으면 guardian null, 번호를 안 넣었으면 phone만 null")
    void emergencyCardGuardian() throws Exception {
        mockMvc.perform(get("/api/v1/me/emergency-card").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(jsonPath("$.data.guardian").doesNotExist())
            .andExpect(jsonPath("$.data.allergies", hasSize(0)))
            .andExpect(jsonPath("$.data.medications", hasSize(0)));

        connectGuardian(null);
        mockMvc.perform(get("/api/v1/me/emergency-card").header("X-Device-Token", PATIENT_TOKEN))
            .andExpect(jsonPath("$.data.guardian.name").value("김민수"))
            .andExpect(jsonPath("$.data.guardian.phone").doesNotExist());
    }

    private void saveHealth() {
        HealthInfoRequest request = new HealthInfoRequest(
            List.of(new HealthInfoRequest.DrugAllergy("페니실린계 항생제", null, "J01C")),
            List.of("OYSTER"),
            List.of("DIABETES", "HYPERTENSION"),
            List.of(new HealthInfoRequest.Surgery("백내장 수술", LocalDate.of(2023, 5, 10))),
            false,
            null);
        healthInfoService.replaceHealthInfo(patient, request);
    }

    private void connectGuardian(String phone) {
        DeviceUser guardian = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(GUARDIAN_TOKEN)));
        guardian.saveBasicInfo("김민수", LocalDate.of(1980, 1, 1));
        deviceUserRepository.flush();
        jdbcClient.sql("UPDATE device_user SET phone = :phone WHERE id = :id")
            .param("phone", phone)
            .param("id", guardian.getId())
            .update();
        // SQL로 바꾼 번호를 다시 읽어 온다
        entityManager.refresh(guardian);
        guardianLinkRepository.save(GuardianLink.connect(patient.getId(), guardian.getId(), null, OffsetDateTime.now()));
    }

    private void insertMedication(String type, String itemSeq, String reportNo, String displayName, String status) {
        deviceUserRepository.flush();
        boolean isActive = "ACTIVE".equals(status);
        jdbcClient.sql("""
                INSERT INTO medication (device_user_id, medication_type, item_seq, supplement_report_no, display_name,
                    dose_amount, dose_unit, daily_frequency, duration_type, start_date, end_date,
                    medication_status, registration_channel)
                VALUES (:userId, :type, :itemSeq, :reportNo, :displayName,
                    1, '정', 3, :durationType, CURRENT_DATE, :endDate, :status, 'SEARCH')
                """)
            .param("userId", patient.getId())
            .param("type", type)
            .param("itemSeq", itemSeq)
            .param("reportNo", reportNo)
            .param("displayName", displayName)
            .param("durationType", isActive ? "CONTINUOUS" : "TODAY")
            .param("endDate", isActive ? null : LocalDate.now())
            .param("status", status)
            .update();
    }

    private String anySupplementReportNo() {
        return jdbcClient.sql("SELECT report_no FROM supplement LIMIT 1")
            .query(String.class)
            .optional()
            .orElse(null);
    }
}
