package com.yoyak.health;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.hasSize;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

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
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

@SpringBootTest
@Transactional
class ProcedureApiTest {

    private static final String TOKEN = "procedure-test-token";
    private static final String OTHER_TOKEN = "procedure-test-other-token";
    private static final String URL = "/api/v1/procedures";
    private static final String OTC_ITEM_SEQ = "202106092";

    private static final String BODY = """
        {
          "procedureType": "%s",
          "scheduledDate": "2027-01-05",
          "heldMedications": [%s]
        }
        """;
    private static final String HELD = """
        {"medicationId": %d, "holdStartDate": "%s", "holdEndDate": "%s"}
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
    private ProcedureHeldMedicationRepository procedureHeldMedicationRepository;

    @Autowired
    private JdbcClient jdbcClient;

    private MockMvc mockMvc;
    private DeviceUser user;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        user = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
    }

    @Test
    @DisplayName("HLT-03 일정이 없으면 빈 목록")
    void emptyList() throws Exception {
        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.procedures", hasSize(0)));
    }

    @Test
    @DisplayName("HLT-04 일정과 멈춤 약을 저장하고, HLT-03에서 약 이름과 함께 돌려준다")
    void createAndList() throws Exception {
        long medicationId = insertMedication(user, "□□정", "ACTIVE");

        create(BODY.formatted("대장 내시경", HELD.formatted(medicationId, "2026-12-29", "2027-01-05")))
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.message").value("저장했어요."))
            .andExpect(jsonPath("$.data.procedureId").isNumber());
        create(BODY.formatted("치과 발치", "").replace("2027-01-05", "2026-12-30"))
            .andExpect(status().isCreated());

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.procedures[*].procedureType", contains("치과 발치", "대장 내시경")))
            .andExpect(jsonPath("$.data.procedures[0].heldMedications", hasSize(0)))
            .andExpect(jsonPath("$.data.procedures[1].scheduledDate").value("2027-01-05"))
            .andExpect(jsonPath("$.data.procedures[1].heldMedications[0].medicationId").value(medicationId))
            .andExpect(jsonPath("$.data.procedures[1].heldMedications[0].displayName").value("□□정"))
            .andExpect(jsonPath("$.data.procedures[1].heldMedications[0].holdStartDate").value("2026-12-29"))
            .andExpect(jsonPath("$.data.procedures[1].heldMedications[0].holdEndDate").value("2027-01-05"));
    }

    @Test
    @DisplayName("HLT-04 종류가 비었거나 멈춤 종료일이 시작일보다 앞서면 400")
    void rejectInvalidInput() throws Exception {
        long medicationId = insertMedication(user, "□□정", "ACTIVE");

        create(BODY.formatted(" ", ""))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
        create(BODY.formatted("대장 내시경", HELD.formatted(medicationId, "2027-01-05", "2026-12-29")))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
        create("{\"procedureType\": \"대장 내시경\"}")
            .andExpect(status().isBadRequest());
    }

    @Test
    @DisplayName("HLT-04 복용 중이 아닌 약이나 같은 약을 두 번 넣으면 400")
    void rejectNotActiveOrDuplicate() throws Exception {
        long completedId = insertMedication(user, "다 먹은 약", "COMPLETED");
        long activeId = insertMedication(user, "□□정", "ACTIVE");

        create(BODY.formatted("대장 내시경", HELD.formatted(completedId, "2026-12-29", "2027-01-05")))
            .andExpect(status().isBadRequest());
        String twice = HELD.formatted(activeId, "2026-12-29", "2027-01-05") + ","
            + HELD.formatted(activeId, "2026-12-30", "2027-01-05");
        create(BODY.formatted("대장 내시경", twice))
            .andExpect(status().isBadRequest());

        assertThat(procedureHeldMedicationRepository.count()).isZero();
    }

    @Test
    @DisplayName("HLT-04 다른 사람의 약이나 없는 약을 지정하면 403이고 일정도 저장하지 않는다")
    void rejectOthersMedication() throws Exception {
        DeviceUser other = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(OTHER_TOKEN)));
        long othersId = insertMedication(other, "남의 약", "ACTIVE");

        create(BODY.formatted("대장 내시경", HELD.formatted(othersId, "2026-12-29", "2027-01-05")))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        create(BODY.formatted("대장 내시경", HELD.formatted(999_999_999L, "2026-12-29", "2027-01-05")))
            .andExpect(status().isForbidden());

        mockMvc.perform(get(URL).header("X-Device-Token", TOKEN))
            .andExpect(jsonPath("$.data.procedures", hasSize(0)));
    }

    @Test
    @DisplayName("다른 사람의 일정은 보이지 않고, 토큰이 없으면 401")
    void onlyMine() throws Exception {
        create(BODY.formatted("대장 내시경", "")).andExpect(status().isCreated());
        deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(OTHER_TOKEN)));

        mockMvc.perform(get(URL).header("X-Device-Token", OTHER_TOKEN))
            .andExpect(jsonPath("$.data.procedures", hasSize(0)));
        mockMvc.perform(get(URL))
            .andExpect(status().isUnauthorized());
    }

    private ResultActions create(String body) throws Exception {
        return mockMvc.perform(post(URL)
            .header("X-Device-Token", TOKEN)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }

    private long insertMedication(DeviceUser owner, String displayName, String medicationStatus) {
        deviceUserRepository.flush();
        boolean isActive = "ACTIVE".equals(medicationStatus);
        return jdbcClient.sql("""
                INSERT INTO medication (device_user_id, medication_type, item_seq, display_name,
                    dose_amount, dose_unit, daily_frequency, duration_type, start_date, end_date,
                    medication_status, registration_channel)
                VALUES (:userId, 'OTC', :itemSeq, :displayName, 1, '정', 3, :durationType,
                    CURRENT_DATE, :endDate, :status, 'SEARCH')
                RETURNING id
                """)
            .param("userId", owner.getId())
            .param("itemSeq", OTC_ITEM_SEQ)
            .param("displayName", displayName)
            .param("durationType", isActive ? "CONTINUOUS" : "TODAY")
            .param("endDate", isActive ? null : LocalDate.now())
            .param("status", medicationStatus)
            .query(Long.class)
            .single();
    }
}
