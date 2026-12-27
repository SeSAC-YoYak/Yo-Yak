package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.empty;
import static org.hamcrest.Matchers.hasSize;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 알림 전달 API. 지금은 13:40, 점심 회차(13:00)가 3단계까지 온 상황에서 시작한다
@SpringBootTest
@Transactional
class AlarmApiTest {

    private static final String PATIENT_TOKEN = "alarm-api-patient-token";
    private static final String GUARDIAN_TOKEN = "alarm-api-guardian-token";
    // 로컬 시드: 노바스크정(ETC), 타이레놀정500(OTC)
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);

    @TestConfiguration
    static class FixedClockConfig {

        @Bean
        @Primary
        Clock fixedClock() {
            return Clock.fixed(at(13, 40).toInstant(), ClockConfig.KST);
        }
    }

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
    private DeviceUser guardian;
    private GuardianLink guardianLink;
    private DoseSlot lunch;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = saveUser(PATIENT_TOKEN, "김순자");
        guardian = saveUser(GUARDIAN_TOKEN, "박민수");
        guardianLink = guardianLinkRepository.save(
            GuardianLink.connect(patient.getId(), guardian.getId(), null, at(8, 0)));

        lunch = doseSlotRepository.save(DoseSlot.create(patient, TODAY, SlotType.LUNCH, at(13, 0)));
        lunch.advanceTo(3, at(14, 0));
        lunch.markGuardianNotified(at(13, 30));
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ, DoseStatus.REMINDING);
        addRecord(MedicationType.PRESCRIPTION, ETC_ITEM_SEQ, DoseStatus.TAKEN);
    }

    @Test
    @DisplayName("ALM-01 명세 예시: 3단계 복용 알림을 명세 필드대로 돌려주고, 조회만으로는 전달 완료로 기록하지 않는다")
    void pendingDose() throws Exception {
        Alarm alarm = dose(3, at(13, 30));

        pending(PATIENT_TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.pollIntervalSeconds").value(30))
            .andExpect(jsonPath("$.data.alarms", hasSize(1)))
            .andExpect(jsonPath("$.data.alarms[0].alarmId").value(alarm.getId()))
            .andExpect(jsonPath("$.data.alarms[0].alarmType").value("DOSE"))
            .andExpect(jsonPath("$.data.alarms[0].slotId").value(lunch.getId()))
            .andExpect(jsonPath("$.data.alarms[0].slotType").value("LUNCH"))
            .andExpect(jsonPath("$.data.alarms[0].scheduledAt").value("2026-12-21T13:00:00+09:00"))
            .andExpect(jsonPath("$.data.alarms[0].alarmStep").value(3))
            .andExpect(jsonPath("$.data.alarms[0].canSnooze").value(true))
            .andExpect(jsonPath("$.data.alarms[0].nextAlarmAt").value("2026-12-21T14:00:00+09:00"))
            .andExpect(jsonPath("$.data.alarms[0].guardianNotified").value(true))
            .andExpect(jsonPath("$.data.alarms[0].uncheckedCount").value(1))
            .andExpect(jsonPath("$.data.alarms[0].senderName").isEmpty())
            .andExpect(jsonPath("$.data.alarms[0].patientName").isEmpty());

        assertThat(reload(alarm).getDeliveredAt()).isNull();
    }

    @Test
    @DisplayName("ALM-01 받을 알림이 없으면 빈 배열")
    void pendingEmpty() throws Exception {
        pending(PATIENT_TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.alarms", empty()))
            .andExpect(jsonPath("$.data.pollIntervalSeconds").value(30));
    }

    @Test
    @DisplayName("ALM-01 보호자 알림에는 복약자 이름이 있고, 미루기와 다음 알림 시각은 없다")
    void pendingGuardian() throws Exception {
        guardianUnchecked();

        pending(GUARDIAN_TOKEN)
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.alarms", hasSize(1)))
            .andExpect(jsonPath("$.data.alarms[0].alarmType").value("GUARDIAN_UNCHECKED"))
            .andExpect(jsonPath("$.data.alarms[0].patientName").value("김순자"))
            .andExpect(jsonPath("$.data.alarms[0].uncheckedCount").value(1))
            .andExpect(jsonPath("$.data.alarms[0].alarmStep").isEmpty())
            .andExpect(jsonPath("$.data.alarms[0].canSnooze").value(false))
            .andExpect(jsonPath("$.data.alarms[0].nextAlarmAt").isEmpty());
    }

    @Test
    @DisplayName("ALM-01 마지막(4단계) 알림은 미룰 수 없고, 미복용 처리 시각을 다음 알림 시각으로 보내지 않는다")
    void pendingLastStep() throws Exception {
        lunch.advanceTo(4, at(14, 15));
        dose(4, at(13, 40));

        pending(PATIENT_TOKEN)
            .andExpect(jsonPath("$.data.alarms[0].alarmStep").value(4))
            .andExpect(jsonPath("$.data.alarms[0].canSnooze").value(false))
            .andExpect(jsonPath("$.data.alarms[0].nextAlarmAt").isEmpty());
    }

    @Test
    @DisplayName("ALM-01 기기 토큰이 없으면 401")
    void pendingWithoutToken() throws Exception {
        mockMvc.perform(get("/api/v1/alarms/pending"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    @Test
    @DisplayName("ALM-02 미루면 다음 알림 시각을 알려주고, 회차는 그대로이며, 다음 조회부터 빠진다")
    void snooze() throws Exception {
        Alarm alarm = dose(3, at(13, 30));

        snooze(PATIENT_TOKEN, alarm.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("14:00에 다시 알려드릴게요."))
            .andExpect(jsonPath("$.data.alarmId").value(alarm.getId()))
            .andExpect(jsonPath("$.data.nextAlarmAt").value("2026-12-21T14:00:00+09:00"))
            .andExpect(jsonPath("$.data.nextAlarmStep").value(4));

        Alarm saved = reload(alarm);
        assertThat(saved.getResponse()).isEqualTo(AlarmResponse.SNOOZE);
        assertThat(saved.getRespondedAt()).isEqualTo(at(13, 40));
        assertThat(saved.getDoseSlot().getAlarmStep()).isEqualTo(3);
        assertThat(saved.getDoseSlot().getNextAlarmAt()).isEqualTo(at(14, 0));
        pending(PATIENT_TOKEN).andExpect(jsonPath("$.data.alarms", empty()));
    }

    @Test
    @DisplayName("ALM-02 두 번 미루면 두 번째는 409")
    void snoozeTwice() throws Exception {
        Alarm alarm = dose(3, at(13, 30));
        snooze(PATIENT_TOKEN, alarm.getId()).andExpect(status().isOk());

        snooze(PATIENT_TOKEN, alarm.getId())
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("ALREADY_RESPONDED"));
    }

    @Test
    @DisplayName("ALM-02 마지막(4단계) 알림과 보호자 알림은 미룰 수 없다 (400)")
    void snoozeNotAllowed() throws Exception {
        Alarm guardianAlarm = guardianUnchecked();
        Alarm lastAlarm = dose(4, at(13, 40));

        snooze(PATIENT_TOKEN, lastAlarm.getId())
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("SNOOZE_NOT_ALLOWED"));
        snooze(GUARDIAN_TOKEN, guardianAlarm.getId())
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("SNOOZE_NOT_ALLOWED"));
    }

    @Test
    @DisplayName("ALM-02 3단계 화면을 늦게 눌러 회차가 이미 4단계면 미룰 수 없다 (400)")
    void snoozeAfterSlotReachedLastStep() throws Exception {
        Alarm alarm = dose(3, at(13, 30));
        lunch.advanceTo(4, at(14, 15));

        snooze(PATIENT_TOKEN, alarm.getId())
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("SNOOZE_NOT_ALLOWED"));
        assertThat(reload(alarm).isResponded()).isFalse();
    }

    @Test
    @DisplayName("ALM-02 이미 다 먹은 회차의 알림을 미루면 409")
    void snoozeAfterAllTaken() throws Exception {
        Alarm alarm = dose(3, at(13, 30));
        lunch.stopAlarm();

        snooze(PATIENT_TOKEN, alarm.getId())
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("ALREADY_RESPONDED"));
    }

    @Test
    @DisplayName("ALM-02 다른 사용자의 알림은 403, 없는 알림은 404")
    void snoozeForbiddenOrMissing() throws Exception {
        Alarm alarm = dose(3, at(13, 30));

        snooze(GUARDIAN_TOKEN, alarm.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        snooze(PATIENT_TOKEN, Long.MAX_VALUE)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("ALARM_NOT_FOUND"));
        assertThat(reload(alarm).isResponded()).isFalse();
    }

    @Test
    @DisplayName("ALM-04 띄운 시각을 기록하고, 응답 전이라 조회에는 계속 나온다")
    void displayed() throws Exception {
        Alarm alarm = dose(3, at(13, 30));

        displayed(PATIENT_TOKEN, alarm.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data").isEmpty());

        assertThat(reload(alarm).getDeliveredAt()).isEqualTo(at(13, 40));
        pending(PATIENT_TOKEN).andExpect(jsonPath("$.data.alarms", hasSize(1)));
    }

    @Test
    @DisplayName("ALM-04 다른 탭이 먼저 기록했으면 200이고 처음 시각이 남는다")
    void displayedTwice() throws Exception {
        Alarm alarm = dose(3, at(13, 30));
        alarm.markDelivered(at(13, 31));

        displayed(PATIENT_TOKEN, alarm.getId()).andExpect(status().isOk());

        assertThat(reload(alarm).getDeliveredAt()).isEqualTo(at(13, 31));
    }

    @Test
    @DisplayName("ALM-04 보호자 알림(배너)도 기록한다")
    void displayedGuardian() throws Exception {
        Alarm alarm = guardianUnchecked();

        displayed(GUARDIAN_TOKEN, alarm.getId()).andExpect(status().isOk());

        assertThat(reload(alarm).getDeliveredAt()).isEqualTo(at(13, 40));
    }

    @Test
    @DisplayName("ALM-04 다른 사용자의 알림은 403, 없는 알림은 404")
    void displayedForbiddenOrMissing() throws Exception {
        Alarm alarm = dose(3, at(13, 30));

        displayed(GUARDIAN_TOKEN, alarm.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        displayed(PATIENT_TOKEN, Long.MAX_VALUE)
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("ALARM_NOT_FOUND"));
        assertThat(reload(alarm).getDeliveredAt()).isNull();
    }

    private ResultActions pending(String token) throws Exception {
        flushAndClear();
        return mockMvc.perform(get("/api/v1/alarms/pending")
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token));
    }

    private ResultActions snooze(String token, Long alarmId) throws Exception {
        flushAndClear();
        return mockMvc.perform(post("/api/v1/alarms/{alarmId}/snooze", alarmId)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token));
    }

    private ResultActions displayed(String token, Long alarmId) throws Exception {
        flushAndClear();
        return mockMvc.perform(post("/api/v1/alarms/{alarmId}/displayed", alarmId)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token));
    }

    // 실제 요청처럼 DB에서 새로 읽게 한다
    private void flushAndClear() {
        entityManager.flush();
        entityManager.clear();
    }

    private Alarm reload(Alarm alarm) {
        flushAndClear();
        return alarmRepository.findById(alarm.getId()).orElseThrow();
    }

    private DeviceUser saveUser(String token, String name) {
        DeviceUser deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(token)));
        deviceUser.saveBasicInfo(name, LocalDate.of(1954, 3, 2));
        return deviceUser;
    }

    private Alarm dose(int alarmStep, OffsetDateTime deliverAt) {
        return alarmRepository.save(Alarm.dose(lunch, alarmStep, deliverAt));
    }

    private Alarm guardianUnchecked() {
        return alarmRepository.save(Alarm.guardianUnchecked(lunch, guardian, guardianLink, at(13, 30)));
    }

    private void addRecord(MedicationType medicationType, String itemSeq, DoseStatus doseStatus) {
        Medication medication = medicationRepository.save(Medication.builder()
            .deviceUser(patient)
            .medicationType(medicationType)
            .itemSeq(itemSeq)
            .displayName("알림 API 테스트 약 " + itemSeq)
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.TODAY)
            .startDate(TODAY)
            .endDate(TODAY)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(patient)
            .build());
        DoseRecord doseRecord = DoseRecord.scheduled(lunch, medication);
        // 복용 체크 API(SLT-02)가 아직 없어서 상태를 직접 넣는다 (CHECK: TAKEN이면 taken_at 필수)
        ReflectionTestUtils.setField(doseRecord, "doseStatus", doseStatus);
        if (doseStatus == DoseStatus.TAKEN) {
            ReflectionTestUtils.setField(doseRecord, "takenAt", at(13, 10));
        }
        doseRecordRepository.save(doseRecord);
    }

    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(TODAY, LocalTime.of(hour, minute), KST);
    }
}
