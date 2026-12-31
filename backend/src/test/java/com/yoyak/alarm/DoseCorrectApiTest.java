package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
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
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 지난 미복용 정정 API. 서비스 테스트의 지금은 12/21 09:00, HTTP 테스트는 실제 시각의 어제 회차를 쓴다
@SpringBootTest
@Transactional
class DoseCorrectApiTest {

    private static final String TOKEN = "dose-correct-token";
    private static final String OTHER_TOKEN = "dose-correct-other-token";
    // 로컬 시드: 타이레놀정500(OTC)
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final LocalDate YESTERDAY = TODAY.minusDays(1);
    private static final OffsetDateTime NOW = at(TODAY, 9, 0);

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DoseService doseService;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private MedicationRepository medicationRepository;

    @Autowired
    private DoseSlotRepository doseSlotRepository;

    @Autowired
    private DoseRecordRepository doseRecordRepository;

    @Autowired
    private AlarmRepository alarmRepository;

    @Autowired
    private EntityManager entityManager;

    private MockMvc mockMvc;
    private DeviceUser patient;
    private DeviceUser other;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
        other = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(OTHER_TOKEN)));
    }

    @Test
    @DisplayName("DOS-01 어제 미복용을 먹었어요로 고치면 예정 시각에 먹은 것으로 기록한다")
    void missedToTaken() {
        DoseRecord missed = missedRecord(saveSlot(YESTERDAY, SlotType.DINNER, 19, 0));

        DoseCorrectResponse response = correct(missed, DoseStatus.TAKEN, null);

        assertThat(response).isEqualTo(
            new DoseCorrectResponse(missed.getId(), DoseStatus.TAKEN, CheckedVia.PAST_CARD));
        DoseRecord saved = reload(missed);
        assertThat(saved.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(saved.getTakenAt()).isEqualTo(at(YESTERDAY, 19, 0));
        assertThat(saved.getCheckedAt()).isEqualTo(NOW);
        assertThat(saved.getCheckedVia()).isEqualTo(CheckedVia.PAST_CARD);
        assertThat(saved.getMealTaken()).isNull();
    }

    @Test
    @DisplayName("DOS-01 못 먹었어요로 고친 뒤에도 먹었어요로, 다시 못 먹었어요로 바꿀 수 있다")
    void changeAgain() {
        DoseRecord missed = missedRecord(saveSlot(YESTERDAY, SlotType.DINNER, 19, 0));

        correct(missed, DoseStatus.NOT_TAKEN, null);
        assertThat(reload(missed).getDoseStatus()).isEqualTo(DoseStatus.NOT_TAKEN);

        correct(missed, DoseStatus.TAKEN, at(YESTERDAY, 21, 10));
        assertThat(reload(missed).getTakenAt()).isEqualTo(at(YESTERDAY, 21, 10));

        correct(missed, DoseStatus.NOT_TAKEN, null);
        DoseRecord saved = reload(missed);
        assertThat(saved.getDoseStatus()).isEqualTo(DoseStatus.NOT_TAKEN);
        assertThat(saved.getTakenAt()).isNull();
    }

    @Test
    @DisplayName("DOS-01 체크리스트로 먹었다고 한 오늘 기록도 못 먹었어요로 고칠 수 있고, 식사 여부도 지운다")
    void takenToNotTaken() {
        DoseRecord taken = addRecord(saveSlot(TODAY, SlotType.BREAKFAST, 8, 30));
        taken.take(true, CheckedVia.CHECKLIST, at(TODAY, 8, 35));

        correct(taken, DoseStatus.NOT_TAKEN, null);

        DoseRecord saved = reload(taken);
        assertThat(saved.getDoseStatus()).isEqualTo(DoseStatus.NOT_TAKEN);
        assertThat(saved.getTakenAt()).isNull();
        assertThat(saved.getMealTaken()).isNull();
    }

    @Test
    @DisplayName("DOS-01 회차의 약을 모두 먹었어요로 고치면 남아 있던 알림이 다시 뜨지 않는다")
    void finishAlarm() {
        DoseSlot breakfast = saveSlot(TODAY, SlotType.BREAKFAST, 7, 0);
        DoseRecord first = addRecord(breakfast);
        DoseRecord second = addRecord(breakfast);
        miss(breakfast, first, second);
        alarmRepository.save(Alarm.dose(breakfast, 4, at(TODAY, 8, 0)));

        correct(first, DoseStatus.TAKEN, null);
        assertThat(alarmRepository.findPendingAlarms(patient.getId(), NOW)).hasSize(1);

        correct(second, DoseStatus.TAKEN, null);
        flushAndClear();
        assertThat(alarmRepository.findPendingAlarms(patient.getId(), NOW)).isEmpty();
    }

    @Test
    @DisplayName("DOS-01 전날까지만 고칠 수 있다")
    void periodExpired() {
        DoseRecord old = missedRecord(saveSlot(TODAY.minusDays(2), SlotType.DINNER, 19, 0));

        assertError(() -> correct(old, DoseStatus.TAKEN, null), ErrorCode.CORRECTION_PERIOD_EXPIRED);
        assertThat(reload(old).getDoseStatus()).isEqualTo(DoseStatus.MISSED);
    }

    @Test
    @DisplayName("DOS-01 같은 값으로 다시 고치면 ALREADY_RECORDED")
    void alreadyRecorded() {
        DoseRecord missed = missedRecord(saveSlot(YESTERDAY, SlotType.DINNER, 19, 0));
        correct(missed, DoseStatus.TAKEN, null);

        assertError(() -> correct(missed, DoseStatus.TAKEN, at(YESTERDAY, 20, 0)), ErrorCode.ALREADY_RECORDED);
        assertThat(reload(missed).getTakenAt()).isEqualTo(at(YESTERDAY, 19, 0));
    }

    @Test
    @DisplayName("DOS-01 예정·알림 중인 기록, 회차 없는 기록, 고칠 수 없는 상태값은 INVALID_INPUT")
    void notCorrectable() {
        DoseRecord scheduled = addRecord(saveSlot(TODAY, SlotType.DINNER, 19, 0));
        DoseRecord reminding = addRecord(saveSlot(TODAY, SlotType.BREAKFAST, 8, 30));
        reminding.startReminding();
        DoseRecord withoutSlot = DoseRecord.scheduled(null, saveMedication());
        withoutSlot.take(false, CheckedVia.TODAY, at(TODAY, 8, 0));
        doseRecordRepository.save(withoutSlot);
        DoseRecord missed = missedRecord(saveSlot(YESTERDAY, SlotType.DINNER, 19, 0));

        assertError(() -> correct(scheduled, DoseStatus.TAKEN, null), ErrorCode.INVALID_INPUT);
        assertError(() -> correct(reminding, DoseStatus.NOT_TAKEN, null), ErrorCode.INVALID_INPUT);
        assertError(() -> correct(withoutSlot, DoseStatus.NOT_TAKEN, null), ErrorCode.INVALID_INPUT);
        assertError(() -> correct(missed, DoseStatus.SCHEDULED, null), ErrorCode.INVALID_INPUT);
    }

    @Test
    @DisplayName("DOS-01 먹은 시각이 미래이거나 복용 날짜보다 앞이면 INVALID_INPUT")
    void invalidTakenAt() {
        DoseRecord missed = missedRecord(saveSlot(YESTERDAY, SlotType.DINNER, 19, 0));

        assertError(() -> correct(missed, DoseStatus.TAKEN, NOW.plusMinutes(1)), ErrorCode.INVALID_INPUT);
        assertError(() -> correct(missed, DoseStatus.TAKEN, at(YESTERDAY.minusDays(1), 23, 59)),
            ErrorCode.INVALID_INPUT);
        assertThat(reload(missed).getDoseStatus()).isEqualTo(DoseStatus.MISSED);
    }

    @Test
    @DisplayName("DOS-01 예정보다 일찍 먹은 약을 다시 먹었어요로 고치면 미래 시각이 아니라 지금으로 기록한다")
    void takenBeforeSchedule() {
        DoseRecord dinner = addRecord(saveSlot(TODAY, SlotType.DINNER, 19, 0));
        dinner.take(true, CheckedVia.CHECKLIST, at(TODAY, 8, 50));

        correct(dinner, DoseStatus.NOT_TAKEN, null);
        correct(dinner, DoseStatus.TAKEN, null);

        assertThat(reload(dinner).getTakenAt()).isEqualTo(NOW);
    }

    @Test
    @DisplayName("DOS-01 HTTP: 정정하면 200, 같은 요청을 한 번 더 보내면 409")
    void httpOk() throws Exception {
        DoseRecord missed = missedRecord(saveSlot(realYesterday(), SlotType.DINNER, 19, 0));

        perform(TOKEN, missed.getId(), "{\"result\": \"NOT_TAKEN\"}")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("기록했어요."))
            .andExpect(jsonPath("$.data.doseRecordId").value(missed.getId()))
            .andExpect(jsonPath("$.data.doseStatus").value("NOT_TAKEN"))
            .andExpect(jsonPath("$.data.checkedVia").value("PAST_CARD"));
        perform(TOKEN, missed.getId(), "{\"result\": \"NOT_TAKEN\"}")
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("ALREADY_RECORDED"));
    }

    @Test
    @DisplayName("DOS-01 HTTP: 잘못된 result 400, 토큰 없음 401, 남의 기록 403, 없는 기록 404")
    void httpRejected() throws Exception {
        DoseRecord missed = missedRecord(saveSlot(realYesterday(), SlotType.DINNER, 19, 0));

        for (String body : new String[]{"{}", "{\"result\": \"EATEN\"}", "{\"result\": \"MISSED\"}"}) {
            perform(TOKEN, missed.getId(), body)
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
        }
        mockMvc.perform(post("/api/v1/doses/{id}/correct", missed.getId())
                .contentType(MediaType.APPLICATION_JSON).content("{\"result\": \"TAKEN\"}"))
            .andExpect(status().isUnauthorized());
        perform(OTHER_TOKEN, missed.getId(), "{\"result\": \"TAKEN\"}")
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        perform(TOKEN, Long.MAX_VALUE, "{\"result\": \"TAKEN\"}")
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("DOSE_NOT_FOUND"));

        assertThat(reload(missed).getDoseStatus()).isEqualTo(DoseStatus.MISSED);
    }

    // ---- 도우미 ----

    private DoseCorrectResponse correct(DoseRecord doseRecord, DoseStatus result, OffsetDateTime takenAt) {
        flushAndClear();
        return doseService.correct(patient.getId(), doseRecord.getId(),
            new DoseCorrectRequest(result, takenAt), CheckedVia.PAST_CARD, NOW);
    }

    private ResultActions perform(String token, Long doseRecordId, String body) throws Exception {
        flushAndClear();
        return mockMvc.perform(post("/api/v1/doses/{id}/correct", doseRecordId)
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

    private DoseRecord reload(DoseRecord doseRecord) {
        flushAndClear();
        return doseRecordRepository.findById(doseRecord.getId()).orElseThrow();
    }

    private DoseSlot saveSlot(LocalDate date, SlotType slotType, int hour, int minute) {
        return doseSlotRepository.save(DoseSlot.create(patient, date, slotType, at(date, hour, minute)));
    }

    private DoseRecord addRecord(DoseSlot doseSlot) {
        return doseRecordRepository.save(DoseRecord.scheduled(doseSlot, saveMedication()));
    }

    private DoseRecord missedRecord(DoseSlot doseSlot) {
        DoseRecord doseRecord = addRecord(doseSlot);
        miss(doseSlot, doseRecord);
        return doseRecord;
    }

    // 마지막 알림까지 체크하지 않아 미복용 처리된 상태로 만든다
    private void miss(DoseSlot doseSlot, DoseRecord... doseRecords) {
        OffsetDateTime missedAt = doseSlot.getScheduledAt().plusMinutes(75);
        doseSlot.advanceTo(DoseSlot.LAST_ALARM_STEP, missedAt);
        for (DoseRecord doseRecord : doseRecords) {
            doseRecord.startReminding();
            doseRecord.markMissed();
        }
        doseSlot.markMissedProcessed(missedAt);
    }

    private Medication saveMedication() {
        return medicationRepository.save(Medication.builder()
            .deviceUser(patient)
            .medicationType(MedicationType.OTC)
            .itemSeq(OTC_ITEM_SEQ)
            .displayName("타이레놀")
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.CONTINUOUS)
            .startDate(TODAY.minusDays(5))
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(patient)
            .build());
    }

    private static LocalDate realYesterday() {
        return LocalDate.now(ClockConfig.KST).minusDays(1);
    }

    private static OffsetDateTime at(LocalDate date, int hour, int minute) {
        return OffsetDateTime.of(date, LocalTime.of(hour, minute), KST);
    }
}
