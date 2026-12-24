package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.contains;
import static org.hamcrest.Matchers.empty;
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
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import com.yoyak.record.CheckedVia;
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
import java.util.Arrays;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.http.MediaType;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 복용 체크 API. 지금은 13:05, 점심 회차(13:00)의 첫 알림이 온 상황에서 시작한다
@SpringBootTest
@Transactional
class SlotTakeApiTest {

    private static final String PATIENT_TOKEN = "slot-take-patient-token";
    private static final String GUARDIAN_TOKEN = "slot-take-guardian-token";
    // 로컬 시드: 타이레놀정500(OTC), 영양제
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final String SUPPLEMENT_REPORT_NO = "200400200023967";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final OffsetDateTime NOW = at(TODAY, 13, 5);

    @TestConfiguration
    static class FixedClockConfig {

        @Bean
        @Primary
        Clock fixedClock() {
            return Clock.fixed(NOW.toInstant(), ClockConfig.KST);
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
    private MedicationScheduleRepository medicationScheduleRepository;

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
    private DoseSlot lunch;
    private DoseRecord first;
    private DoseRecord second;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = saveUser(PATIENT_TOKEN);
        guardian = saveUser(GUARDIAN_TOKEN);
        lunch = doseSlotRepository.save(DoseSlot.create(patient, TODAY, SlotType.LUNCH, at(TODAY, 13, 0)));
        lunch.advanceTo(1, at(TODAY, 13, 15));
        first = addRecord(lunch, MedicationType.OTC);
        second = addRecord(lunch, MedicationType.OTC);
        first.startReminding();
        second.startReminding();
    }

    @Test
    @DisplayName("SLT-02 다 먹으면 기록을 남기고, 다음 알림을 멈추고, 알림에 TAKE로 응답한다")
    void takeAll() throws Exception {
        Alarm alarm = dose(1);

        take(PATIENT_TOKEN, lunch, alarm.getId(), true, first.getId(), second.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("기록했어요."))
            .andExpect(jsonPath("$.data.takenCount").value(2))
            .andExpect(jsonPath("$.data.remainingCount").value(0))
            .andExpect(jsonPath("$.data.nextAlarmAt").isEmpty())
            .andExpect(jsonPath("$.data.mealWarning").value(false))
            .andExpect(jsonPath("$.data.alreadyRecordedIds", empty()));

        DoseRecord saved = reload(first);
        assertThat(saved.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(saved.getMealTaken()).isTrue();
        assertThat(saved.getTakenAt()).isEqualTo(NOW);
        assertThat(saved.getCheckedVia()).isEqualTo(CheckedVia.CHECKLIST);
        assertThat(saved.getDoseSlot().getNextAlarmAt()).isNull();
        assertThat(alarmRepository.findById(alarm.getId()).orElseThrow().getResponse()).isEqualTo(AlarmResponse.TAKE);
    }

    @Test
    @DisplayName("SLT-02 일부만 먹으면 재알림이 계속되고, 식사 체크 없이 식후 약을 먹으면 mealWarning이 true")
    void takePartly() throws Exception {
        take(PATIENT_TOKEN, lunch, null, false, first.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.takenCount").value(1))
            .andExpect(jsonPath("$.data.remainingCount").value(1))
            .andExpect(jsonPath("$.data.nextAlarmAt").value("2026-12-21T13:15:00+09:00"))
            .andExpect(jsonPath("$.data.mealWarning").value(true));

        assertThat(reload(first).getMealTaken()).isFalse();
        assertThat(reload(second).getDoseStatus()).isEqualTo(DoseStatus.REMINDING);
    }

    @Test
    @DisplayName("SLT-02 영양제만 남으면 남은 약은 0개이고 알림을 멈춘다")
    void onlySupplementLeft() throws Exception {
        DoseRecord supplement = addRecord(lunch, MedicationType.SUPPLEMENT);

        take(PATIENT_TOKEN, lunch, null, true, first.getId(), second.getId())
            .andExpect(jsonPath("$.data.remainingCount").value(0))
            .andExpect(jsonPath("$.data.nextAlarmAt").isEmpty());

        assertThat(reload(supplement).getDoseStatus()).isEqualTo(DoseStatus.SCHEDULED);
        assertThat(reload(first).getDoseSlot().getNextAlarmAt()).isNull();
    }

    @Test
    @DisplayName("SLT-02 alarmId 없이 다 먹어도 받을 알림에서 사라진다")
    void takeWithoutAlarmId() throws Exception {
        dose(1);

        take(PATIENT_TOKEN, lunch, null, true, first.getId(), second.getId()).andExpect(status().isOk());

        flushAndClear();
        mockMvc.perform(get("/api/v1/alarms/pending")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, PATIENT_TOKEN))
            .andExpect(jsonPath("$.data.alarms", empty()));
    }

    @Test
    @DisplayName("SLT-02 마지막 알림 뒤에 약이 남으면 미복용 처리 시각을 다음 알림으로 보내지 않는다")
    void lastStep() throws Exception {
        lunch.advanceTo(4, at(TODAY, 14, 15));

        take(PATIENT_TOKEN, lunch, null, true, first.getId())
            .andExpect(jsonPath("$.data.remainingCount").value(1))
            .andExpect(jsonPath("$.data.nextAlarmAt").isEmpty());

        // 남은 약의 미복용 처리는 그대로 진행돼야 한다
        assertThat(reload(first).getDoseSlot().getNextAlarmAt()).isEqualTo(at(TODAY, 14, 15));
    }

    @Test
    @DisplayName("SLT-02 미복용 처리된 뒤에도 오늘 회차는 먹었다고 기록할 수 있다")
    void takeAfterMissed() throws Exception {
        lunch.advanceTo(4, at(TODAY, 14, 15));
        first.markMissed();
        second.markMissed();
        lunch.markMissedProcessed(at(TODAY, 14, 15));

        take(PATIENT_TOKEN, lunch, null, true, first.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.remainingCount").value(1))
            .andExpect(jsonPath("$.data.nextAlarmAt").isEmpty());

        assertThat(reload(first).getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(reload(second).getDoseStatus()).isEqualTo(DoseStatus.MISSED);
    }

    @Test
    @DisplayName("SLT-02 일부가 이미 기록됐으면 나머지만 기록하고, 모두 기록됐으면 409")
    void alreadyRecorded() throws Exception {
        first.take(true, CheckedVia.CHECKLIST, at(TODAY, 13, 1));

        take(PATIENT_TOKEN, lunch, null, true, first.getId(), second.getId())
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.takenCount").value(1))
            .andExpect(jsonPath("$.data.alreadyRecordedIds", contains(first.getId().intValue())));
        take(PATIENT_TOKEN, lunch, null, true, first.getId(), second.getId())
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.errorCode").value("ALREADY_RECORDED"));

        assertThat(reload(first).getTakenAt()).isEqualTo(at(TODAY, 13, 1));
    }

    @Test
    @DisplayName("SLT-02 끝난 어제 회차는 400, 자정을 넘겨 아직 알림 중인 어제 회차는 기록된다")
    void pastSlot() throws Exception {
        LocalDate yesterday = TODAY.minusDays(1);
        DoseSlot finished = doseSlotRepository.save(
            DoseSlot.create(patient, yesterday, SlotType.LUNCH, at(yesterday, 13, 0)));
        finished.stopAlarm();
        DoseSlot reminding = doseSlotRepository.save(
            DoseSlot.create(patient, yesterday, SlotType.BEDTIME, at(yesterday, 23, 30)));
        DoseRecord finishedRecord = addRecord(finished, MedicationType.OTC);
        DoseRecord remindingRecord = addRecord(reminding, MedicationType.OTC);

        take(PATIENT_TOKEN, finished, null, true, finishedRecord.getId())
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
        take(PATIENT_TOKEN, reminding, null, true, remindingRecord.getId()).andExpect(status().isOk());
    }

    @Test
    @DisplayName("SLT-02 빈 목록, 다른 회차의 기록, 다른 회차·보호자 알림은 400이고 아무것도 기록하지 않는다")
    void invalidInput() throws Exception {
        DoseSlot dinner = doseSlotRepository.save(
            DoseSlot.create(patient, TODAY, SlotType.DINNER, at(TODAY, 19, 0)));
        DoseRecord dinnerRecord = addRecord(dinner, MedicationType.OTC);
        Alarm dinnerAlarm = alarmRepository.save(Alarm.dose(dinner, 1, at(TODAY, 19, 0)));
        GuardianLink link = guardianLinkRepository.save(
            GuardianLink.connect(patient.getId(), guardian.getId(), null, at(TODAY, 8, 0)));
        Alarm guardianAlarm = alarmRepository.save(
            Alarm.guardianUnchecked(lunch, guardian, link, at(TODAY, 13, 30)));

        take(PATIENT_TOKEN, lunch, null, true).andExpect(status().isBadRequest());
        take(PATIENT_TOKEN, lunch, null, true, first.getId(), dinnerRecord.getId())
            .andExpect(status().isBadRequest());
        take(PATIENT_TOKEN, lunch, dinnerAlarm.getId(), true, first.getId()).andExpect(status().isBadRequest());
        take(PATIENT_TOKEN, lunch, guardianAlarm.getId(), true, first.getId())
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));

        assertThat(reload(first).isTaken()).isFalse();
    }

    @Test
    @DisplayName("SLT-02 다른 사용자의 회차는 403, 없는 회차는 404")
    void rejected() throws Exception {
        take(GUARDIAN_TOKEN, lunch, null, true, first.getId())
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        perform(PATIENT_TOKEN, Long.MAX_VALUE, body(null, true, first.getId()))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("SLOT_NOT_FOUND"));

        assertThat(reload(first).isTaken()).isFalse();
    }

    private ResultActions take(String token, DoseSlot doseSlot, Long alarmId, boolean mealTaken,
                               Long... doseRecordIds) throws Exception {
        return perform(token, doseSlot.getId(), body(alarmId, mealTaken, doseRecordIds));
    }

    private ResultActions perform(String token, Long slotId, String body) throws Exception {
        flushAndClear();
        return mockMvc.perform(post("/api/v1/slots/{slotId}/take", slotId)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token)
            .contentType(MediaType.APPLICATION_JSON)
            .content(body));
    }

    private static String body(Long alarmId, boolean mealTaken, Long... doseRecordIds) {
        return "{\"alarmId\": %s, \"mealTaken\": %s, \"doseRecordIds\": %s}"
            .formatted(alarmId, mealTaken, Arrays.toString(doseRecordIds));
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

    private DeviceUser saveUser(String token) {
        DeviceUser deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(token)));
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(23, 30));
        return deviceUser;
    }

    private Alarm dose(int alarmStep) {
        return alarmRepository.save(Alarm.dose(lunch, alarmStep, at(TODAY, 13, 0)));
    }

    private DoseRecord addRecord(DoseSlot doseSlot, MedicationType type) {
        boolean isSupplement = type == MedicationType.SUPPLEMENT;
        Medication medication = Medication.builder()
            .deviceUser(patient)
            .medicationType(type)
            .itemSeq(isSupplement ? null : OTC_ITEM_SEQ)
            .displayName("복용 체크 테스트 약")
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.CONTINUOUS)
            .startDate(TODAY.minusDays(1))
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(patient)
            .build();
        // 영양제 등록 API가 없어서 품목보고번호를 직접 넣는다 (CHECK: 영양제는 supplement_report_no 필수)
        if (isSupplement) {
            ReflectionTestUtils.setField(medication, "supplementReportNo", SUPPLEMENT_REPORT_NO);
        }
        medicationRepository.save(medication);
        boolean isBedtime = doseSlot.getSlotType() == SlotType.BEDTIME;
        medicationScheduleRepository.save(MedicationSchedule.create(medication,
            isBedtime ? TimingType.BEDTIME : TimingType.AFTER_MEAL, doseSlot.getSlotType(), isBedtime ? 0 : 30));
        return doseRecordRepository.save(DoseRecord.scheduled(doseSlot, medication));
    }

    private static OffsetDateTime at(LocalDate date, int hour, int minute) {
        return OffsetDateTime.of(date, LocalTime.of(hour, minute), KST);
    }
}
