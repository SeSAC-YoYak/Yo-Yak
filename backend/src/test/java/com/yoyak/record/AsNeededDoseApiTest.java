package com.yoyak.record;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.assertj.core.api.ThrowableAssert.ThrowingCallable;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 필요할 때만 약 기록 API. 서비스 테스트의 지금은 12/21 09:00, HTTP 테스트는 실제 시각을 쓴다
@SpringBootTest
@Transactional
class AsNeededDoseApiTest {

    private static final String TOKEN = "as-needed-dose-token";
    private static final String OTHER_TOKEN = "as-needed-dose-other-token";
    // 로컬 시드: 타이레놀정500(OTC)
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final LocalDate START_DATE = TODAY.minusDays(5);
    private static final OffsetDateTime NOW = at(TODAY, 9, 0);

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private AsNeededDoseService asNeededDoseService;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private MedicationRepository medicationRepository;

    @Autowired
    private DoseRecordRepository doseRecordRepository;

    @Autowired
    private EntityManager entityManager;

    private MockMvc mockMvc;
    private DeviceUser patient;
    private Medication asNeeded;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
        deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(OTHER_TOKEN)));
        asNeeded = saveMedication(DurationType.AS_NEEDED);
    }

    @Test
    @DisplayName("DOS-02 시각과 복용량을 보내지 않으면 지금, 약의 1회 복용량으로 기록한다")
    void defaults() {
        AsNeededDoseResponse response = take(asNeeded, null, null);

        assertThat(response.takenTodayCount()).isEqualTo(1);
        DoseRecord saved = doseRecordRepository.findById(response.doseRecordId()).orElseThrow();
        assertThat(saved.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(saved.getDoseSlot()).isNull();
        assertThat(saved.getDeviceUser().getId()).isEqualTo(patient.getId());
        assertThat(saved.getDoseAmount()).isEqualByComparingTo("2");
        assertThat(saved.getDoseUnit()).isEqualTo("정");
        assertThat(saved.getTakenAt()).isEqualTo(NOW);
        assertThat(saved.getCheckedAt()).isEqualTo(NOW);
        assertThat(saved.getCheckedVia()).isEqualTo(CheckedVia.TODAY);
    }

    @Test
    @DisplayName("DOS-02 시각과 복용량을 보내면 그대로 기록하고, 기록한 시각은 지금으로 남긴다")
    void customValues() {
        AsNeededDoseResponse response = take(asNeeded, at(TODAY, 7, 30), new BigDecimal("0.5"));

        DoseRecord saved = doseRecordRepository.findById(response.doseRecordId()).orElseThrow();
        assertThat(saved.getDoseAmount()).isEqualByComparingTo("0.5");
        assertThat(saved.getTakenAt()).isEqualTo(at(TODAY, 7, 30));
        assertThat(saved.getCheckedAt()).isEqualTo(NOW);
    }

    @Test
    @DisplayName("DOS-02 같은 약을 여러 번 기록할 수 있고, 이 약을 오늘 먹은 횟수만 센다")
    void countToday() {
        Medication another = saveMedication(DurationType.AS_NEEDED);
        take(another, null, null);

        assertThat(take(asNeeded, at(TODAY.minusDays(1), 23, 59), null).takenTodayCount()).isZero();
        assertThat(take(asNeeded, at(TODAY, 0, 0), null).takenTodayCount()).isEqualTo(1);
        assertThat(take(asNeeded, null, null).takenTodayCount()).isEqualTo(2);
    }

    @Test
    @DisplayName("DOS-02 먹은 시각이 미래이거나 약을 등록한 날보다 앞이면 INVALID_INPUT")
    void invalidTakenAt() {
        assertError(() -> take(asNeeded, NOW.plusMinutes(1), null), ErrorCode.INVALID_INPUT);
        assertError(() -> take(asNeeded, at(START_DATE.minusDays(1), 23, 59), null), ErrorCode.INVALID_INPUT);
        assertThat(doseRecordRepository.findAllByMedicationId(asNeeded.getId())).isEmpty();

        assertThat(take(asNeeded, at(START_DATE, 0, 0), null).doseRecordId()).isNotNull();
    }

    @Test
    @DisplayName("DOS-02 일정이 있는 약은 NOT_AS_NEEDED, 그만 먹는 약은 INVALID_INPUT")
    void notRecordable() {
        Medication scheduled = saveMedication(DurationType.CONTINUOUS);
        Medication finished = saveMedication(DurationType.AS_NEEDED);
        finished.complete();

        assertError(() -> take(scheduled, null, null), ErrorCode.NOT_AS_NEEDED);
        assertError(() -> take(finished, null, null), ErrorCode.INVALID_INPUT);
    }

    @Test
    @DisplayName("DOS-02 HTTP: 기록하면 201과 기록 ID, 오늘 먹은 횟수를 돌려준다")
    void httpCreated() throws Exception {
        perform(TOKEN, asNeeded.getId(), "{\"checkedVia\": \"DRAWER\"}")
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.message").value("기록했어요."))
            .andExpect(jsonPath("$.data.doseRecordId").isNumber())
            .andExpect(jsonPath("$.data.takenTodayCount").value(1));
        perform(TOKEN, asNeeded.getId(), "{\"checkedVia\": \"TODAY\", \"doseAmount\": 1.5}")
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.data.takenTodayCount").value(2));
    }

    @ParameterizedTest
    @ValueSource(strings = {
        "{}",
        "{\"checkedVia\": \"CHAT\"}",
        "{\"checkedVia\": \"PHONE\"}",
        "{\"checkedVia\": \"TODAY\", \"doseAmount\": 0}",
        "{\"checkedVia\": \"TODAY\", \"doseAmount\": -1}",
        "{\"checkedVia\": \"TODAY\", \"doseAmount\": 0.001}",
        "{\"checkedVia\": \"TODAY\", \"doseAmount\": 10000}",
        "{\"checkedVia\": \"TODAY\", \"takenAt\": \"어제\"}",
        "{\"checkedVia\": \"TODAY\", \"takenAt\": \"2999-01-01T00:00:00+09:00\"}"
    })
    @DisplayName("DOS-02 HTTP: 잘못된 입력은 400 INVALID_INPUT이고 기록하지 않는다")
    void httpInvalidInput(String body) throws Exception {
        perform(TOKEN, asNeeded.getId(), body)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        assertThat(doseRecordRepository.findAllByMedicationId(asNeeded.getId())).isEmpty();
    }

    @Test
    @DisplayName("DOS-02 HTTP: 일정이 있는 약 400, 토큰 없음 401, 남의 약 403, 없는 약 404")
    void httpRejected() throws Exception {
        String body = "{\"checkedVia\": \"TODAY\"}";
        Medication scheduled = saveMedication(DurationType.CONTINUOUS);

        perform(TOKEN, scheduled.getId(), body)
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("NOT_AS_NEEDED"))
            .andExpect(jsonPath("$.message").value("일정이 있는 약은 체크리스트에서 기록해 주세요."));
        mockMvc.perform(post("/api/v1/medications/{id}/doses", asNeeded.getId())
                .contentType(MediaType.APPLICATION_JSON)
                .content(body))
            .andExpect(status().isUnauthorized());
        perform(OTHER_TOKEN, asNeeded.getId(), body)
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        perform(TOKEN, Long.MAX_VALUE, body)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("MEDICATION_NOT_FOUND"));

        assertThat(doseRecordRepository.findAllByMedicationId(asNeeded.getId())).isEmpty();
    }

    // ---- 도우미 ----

    private AsNeededDoseResponse take(Medication medication, OffsetDateTime takenAt, BigDecimal doseAmount) {
        flushAndClear();
        AsNeededDoseResponse response = asNeededDoseService.take(patient.getId(), medication.getId(),
            new AsNeededDoseRequest(takenAt, doseAmount, CheckedVia.TODAY), NOW);
        flushAndClear();
        return response;
    }

    private ResultActions perform(String token, Long medicationId, String body) throws Exception {
        flushAndClear();
        return mockMvc.perform(post("/api/v1/medications/{id}/doses", medicationId)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }

    private static void assertError(ThrowingCallable call, ErrorCode errorCode) {
        assertThatThrownBy(call)
            .isInstanceOfSatisfying(BusinessException.class,
                exception -> assertThat(exception.getErrorCode()).isEqualTo(errorCode));
    }

    // 실제 요청처럼 DB에서 새로 읽게 한다
    private void flushAndClear() {
        entityManager.flush();
        entityManager.clear();
    }

    private Medication saveMedication(DurationType durationType) {
        return medicationRepository.save(Medication.builder()
            .deviceUser(patient)
            .medicationType(MedicationType.OTC)
            .itemSeq(OTC_ITEM_SEQ)
            .displayName("타이레놀")
            .doseAmount(new BigDecimal("2"))
            .doseUnit("정")
            .dailyFrequency(durationType == DurationType.AS_NEEDED ? null : 1)
            .durationType(durationType)
            .startDate(START_DATE)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(patient)
            .build());
    }

    private static OffsetDateTime at(LocalDate date, int hour, int minute) {
        return OffsetDateTime.of(date, LocalTime.of(hour, minute), KST);
    }
}
