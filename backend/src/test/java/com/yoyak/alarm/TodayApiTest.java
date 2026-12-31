package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;
import static org.hamcrest.Matchers.empty;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.Prescription;
import com.yoyak.medication.PrescriptionRepository;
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
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 오늘 화면 API. 지금은 12/21 13:05. 회차 시각은 아침 08:30, 점심 13:00, 저녁 19:00, 취침 전 22:00
@SpringBootTest
@Transactional
class TodayApiTest {

    private static final String TOKEN = "today-api-token";
    // 로컬 시드: 노바스크정(ETC), 타이레놀정500(OTC), 영양제
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final String SUPPLEMENT_REPORT_NO = "200400200023967";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final LocalDate YESTERDAY = TODAY.minusDays(1);
    private static final OffsetDateTime NOW = at(TODAY, 13, 5);

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private TodayService todayService;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private PrescriptionRepository prescriptionRepository;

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

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        patient = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(TOKEN)));
        patient.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
    }

    @Test
    @DisplayName("TDY-01 남은 약은 오늘 전체에서, 진행률은 시간이 지난 회차에서만 센다")
    void remainingAndProgress() {
        DoseSlot breakfast = saveSlot(TODAY, SlotType.BREAKFAST, 8, 30);
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        DoseSlot dinner = saveSlot(TODAY, SlotType.DINNER, 19, 0);
        take(addRecord(breakfast, prescribed("감기약A")), at(TODAY, 8, 35));
        take(addRecord(breakfast, supplement("오메가3")), at(TODAY, 8, 35));
        addRecord(lunch, otc("타이레놀"));
        addRecord(dinner, otc("저녁약"));
        addRecord(dinner, supplement("비타민D"));

        TodayResponse response = getToday(NOW);

        assertThat(response.date()).isEqualTo(TODAY);
        assertThat(response.hasMedication()).isTrue();
        assertThat(response.remainingCount()).isEqualTo(2);
        assertThat(response.progress().medication()).isEqualTo(new TodayResponse.Count(1, 2));
        assertThat(response.progress().supplement()).isEqualTo(new TodayResponse.Count(1, 1));
    }

    @Test
    @DisplayName("TDY-01 오늘 일정은 시각 순이고, 처방약만 처방 이름이 있다")
    void slots() {
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        DoseSlot breakfast = saveSlot(TODAY, SlotType.BREAKFAST, 8, 30);
        addRecord(lunch, otc("타이레놀"));
        DoseRecord coldMedicine = addRecord(breakfast, prescribed("감기약A"));

        TodayResponse response = getToday(NOW);

        assertThat(response.slots()).extracting(TodayResponse.Slot::slotType)
            .containsExactly(SlotType.BREAKFAST, SlotType.LUNCH);
        TodayResponse.Slot first = response.slots().getFirst();
        assertThat(first.slotId()).isEqualTo(breakfast.getId());
        assertThat(first.scheduledAt()).isEqualTo(at(TODAY, 8, 30));
        assertThat(first.scheduledAt().getOffset()).isEqualTo(KST);
        TodayResponse.Item item = first.items().getFirst();
        assertThat(item.doseRecordId()).isEqualTo(coldMedicine.getId());
        assertThat(item.displayName()).isEqualTo("감기약A");
        assertThat(item.prescriptionName()).isEqualTo("감기약");
        assertThat(item.timingType()).isEqualTo(TimingType.AFTER_MEAL);
        assertThat(item.doseStatus()).isEqualTo(DoseStatus.SCHEDULED);
        assertThat(response.slots().getLast().items().getFirst().prescriptionName()).isNull();
    }

    @Test
    @DisplayName("TDY-01 중단한 약은 남은 약·진행률·일정에서 모두 빠진다")
    void excludeStopped() {
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        Medication stopped = otc("중단한 약");
        ReflectionTestUtils.setField(stopped, "medicationStatus", MedicationStatus.STOPPED);
        ReflectionTestUtils.setField(stopped, "stoppedAt", at(TODAY, 12, 0));
        addRecord(lunch, stopped);

        TodayResponse response = getToday(NOW);

        assertThat(response.hasMedication()).isFalse();
        assertThat(response.remainingCount()).isZero();
        assertThat(response.progress().medication()).isEqualTo(new TodayResponse.Count(0, 0));
        assertThat(response.slots()).isEmpty();
    }

    @Test
    @DisplayName("TDY-01 등록한 약이 없으면 hasMedication이 false이고 목록은 빈 배열이다")
    void noMedication() throws Exception {
        entityManager.flush();

        mockMvc.perform(get("/api/v1/today").header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("조회했어요."))
            .andExpect(jsonPath("$.data.hasMedication").value(false))
            .andExpect(jsonPath("$.data.remainingCount").value(0))
            .andExpect(jsonPath("$.data.progress.medication.total").value(0))
            .andExpect(jsonPath("$.data.activeAlarm").isEmpty())
            .andExpect(jsonPath("$.data.pastMissed", empty()))
            .andExpect(jsonPath("$.data.slots", empty()))
            .andExpect(jsonPath("$.data.asNeededMedications", empty()))
            .andExpect(jsonPath("$.data.endedToday", empty()));
    }

    @Test
    @DisplayName("TDY-01 기기 토큰이 없으면 401")
    void unauthorized() throws Exception {
        mockMvc.perform(get("/api/v1/today"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.errorCode").value("DEVICE_TOKEN_INVALID"));
    }

    @Test
    @DisplayName("TDY-01 알림 중인 회차가 있으면 다음 알림보다 먼저 보여준다")
    void reminding() {
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        lunch.advanceTo(1, at(TODAY, 13, 15));
        addRecord(lunch, otc("점심약")).startReminding();
        addRecord(saveSlot(TODAY, SlotType.DINNER, 19, 0), otc("저녁약"));
        Alarm alarm = alarmRepository.save(Alarm.dose(lunch, 1, at(TODAY, 13, 0)));

        TodayResponse.ActiveAlarm activeAlarm = getToday(NOW).activeAlarm();

        assertThat(activeAlarm.slotState()).isEqualTo(TodayResponse.SlotState.REMINDING);
        assertThat(activeAlarm.slotId()).isEqualTo(lunch.getId());
        assertThat(activeAlarm.alarmId()).isEqualTo(alarm.getId());
        assertThat(activeAlarm.alarmStep()).isEqualTo(1);
        assertThat(activeAlarm.nextAlarmAt()).isEqualTo(at(TODAY, 13, 15));
        assertThat(activeAlarm.canSnooze()).isTrue();
    }

    @Test
    @DisplayName("TDY-01 이미 미룬 알림이면 alarmId는 null이고 다음 알림 시각은 그대로 준다")
    void snoozed() {
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        lunch.advanceTo(1, at(TODAY, 13, 15));
        addRecord(lunch, otc("점심약")).startReminding();
        alarmRepository.save(Alarm.dose(lunch, 1, at(TODAY, 13, 0))).snooze(at(TODAY, 13, 2));

        TodayResponse.ActiveAlarm activeAlarm = getToday(NOW).activeAlarm();

        assertThat(activeAlarm.slotState()).isEqualTo(TodayResponse.SlotState.REMINDING);
        assertThat(activeAlarm.alarmId()).isNull();
        assertThat(activeAlarm.nextAlarmAt()).isEqualTo(at(TODAY, 13, 15));
    }

    @Test
    @DisplayName("TDY-01 마지막 알림이면 미룰 수 없고, 미복용 처리 시각을 다음 알림으로 주지 않는다")
    void lastStep() {
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        lunch.advanceTo(4, at(TODAY, 14, 15));
        addRecord(lunch, otc("점심약")).startReminding();

        TodayResponse.ActiveAlarm activeAlarm = getToday(at(TODAY, 14, 5)).activeAlarm();

        assertThat(activeAlarm.slotState()).isEqualTo(TodayResponse.SlotState.REMINDING);
        assertThat(activeAlarm.canSnooze()).isFalse();
        assertThat(activeAlarm.nextAlarmAt()).isNull();
    }

    @Test
    @DisplayName("TDY-01 가장 최근 회차가 미복용이면 미복용 카드, 먹었다고 고치면 다음 알림 카드")
    void missedThenTaken() {
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        DoseRecord lunchRecord = addRecord(lunch, otc("점심약"));
        miss(lunch, lunchRecord, at(TODAY, 14, 15));
        DoseSlot dinner = saveSlot(TODAY, SlotType.DINNER, 19, 0);
        addRecord(dinner, otc("저녁약"));

        TodayResponse.ActiveAlarm missed = getToday(at(TODAY, 15, 0)).activeAlarm();
        assertThat(missed.slotState()).isEqualTo(TodayResponse.SlotState.MISSED);
        assertThat(missed.slotId()).isEqualTo(lunch.getId());
        assertThat(missed.canSnooze()).isFalse();

        take(doseRecordRepository.findById(lunchRecord.getId()).orElseThrow(), at(TODAY, 15, 1));

        TodayResponse.ActiveAlarm upcoming = getToday(at(TODAY, 15, 1)).activeAlarm();
        assertThat(upcoming.slotState()).isEqualTo(TodayResponse.SlotState.UPCOMING);
        assertThat(upcoming.slotId()).isEqualTo(dinner.getId());
        assertThat(upcoming.alarmId()).isNull();
        assertThat(upcoming.nextAlarmAt()).isEqualTo(at(TODAY, 19, 0));
        assertThat(upcoming.canSnooze()).isFalse();
    }

    @Test
    @DisplayName("TDY-01 알림 전에 미리 먹은 회차도 시각이 지나면 이전 미복용 대신 다음 알림을 보여준다")
    void takenBeforeAlarm() {
        DoseSlot breakfast = saveSlot(TODAY, SlotType.BREAKFAST, 8, 30);
        miss(breakfast, addRecord(breakfast, otc("아침약")), at(TODAY, 9, 45));
        DoseSlot lunch = saveSlot(TODAY, SlotType.LUNCH, 13, 0);
        // 다 먹으면 SLT-02가 알림을 멈춰서 단계가 0에 머문다
        take(addRecord(lunch, otc("점심약")), at(TODAY, 12, 50));
        lunch.stopAlarm();
        DoseSlot dinner = saveSlot(TODAY, SlotType.DINNER, 19, 0);
        addRecord(dinner, otc("저녁약"));

        assertThat(getToday(at(TODAY, 12, 55)).activeAlarm().slotId()).isEqualTo(breakfast.getId());

        TodayResponse.ActiveAlarm activeAlarm = getToday(at(TODAY, 13, 5)).activeAlarm();
        assertThat(activeAlarm.slotState()).isEqualTo(TodayResponse.SlotState.UPCOMING);
        assertThat(activeAlarm.slotId()).isEqualTo(dinner.getId());
    }

    @Test
    @DisplayName("TDY-01 알림을 껐거나 영양제만 있으면 알림 카드가 없다")
    void noActiveAlarm() {
        addRecord(saveSlot(TODAY, SlotType.DINNER, 19, 0), supplement("비타민D"));
        assertThat(getToday(NOW).activeAlarm()).isNull();

        // getToday가 영속성 컨텍스트를 비우므로 다시 읽어서 쓴다
        patient = deviceUserRepository.findById(patient.getId()).orElseThrow();
        addRecord(saveSlot(TODAY, SlotType.BEDTIME, 22, 0), otc("취침약"));
        assertThat(getToday(NOW).activeAlarm()).isNotNull();

        ReflectionTestUtils.setField(
            deviceUserRepository.findById(patient.getId()).orElseThrow(), "alarmEnabled", false);
        TodayResponse response = getToday(NOW);
        assertThat(response.activeAlarm()).isNull();
        assertThat(response.slots()).hasSize(2);
    }

    @Test
    @DisplayName("TDY-01 자정을 넘겨 알림 중인 어제 회차도 알림 카드로 보여준다")
    void remindingAfterMidnight() {
        DoseSlot bedtime = saveSlot(YESTERDAY, SlotType.BEDTIME, 23, 30);
        bedtime.advanceTo(3, at(TODAY, 0, 30));
        Medication ended = endingOn(YESTERDAY, "어제 끝난 약");
        ended.complete();
        addRecord(bedtime, ended).startReminding();

        TodayResponse response = getToday(at(TODAY, 0, 10));

        assertThat(response.hasMedication()).isTrue();
        assertThat(response.activeAlarm().slotId()).isEqualTo(bedtime.getId());
        assertThat(response.activeAlarm().slotState()).isEqualTo(TodayResponse.SlotState.REMINDING);
        assertThat(response.slots()).isEmpty();
        assertThat(response.pastMissed()).isEmpty();
    }

    @Test
    @DisplayName("TDY-01 지난 미복용은 어제 것만, 어제 끝난 약도 넣고, 먹은 약은 뺀다")
    void pastMissed() {
        DoseSlot dinner = saveSlot(YESTERDAY, SlotType.DINNER, 19, 0);
        Medication ended = endingOn(YESTERDAY, "어제 끝난 약");
        ended.complete();
        DoseRecord missed = addRecord(dinner, ended);
        miss(dinner, missed, at(YESTERDAY, 20, 15));
        take(addRecord(saveSlot(YESTERDAY, SlotType.BREAKFAST, 8, 30), endingOn(YESTERDAY, "먹은 약")),
            at(YESTERDAY, 8, 35));

        TodayResponse response = getToday(NOW);

        assertThat(response.pastMissed()).containsExactly(new TodayResponse.PastMissed(
            missed.getId(), YESTERDAY, SlotType.DINNER, "어제 끝난 약", DoseStatus.MISSED));
        assertThat(response.hasMedication()).isTrue();
        assertThat(response.activeAlarm()).isNull();
        assertThat(response.remainingCount()).isZero();
        // 하루 더 지나면 고칠 수 있는 기간이 끝나 카드에서 사라진다
        assertThat(getToday(NOW.plusDays(1)).pastMissed()).isEmpty();
    }

    @Test
    @DisplayName("TDY-01 지난 미복용 카드에서 고친 약은 고친 상태로 남아 다시 바꿀 수 있다")
    void pastMissedAfterCorrect() {
        DoseSlot dinner = saveSlot(YESTERDAY, SlotType.DINNER, 19, 0);
        DoseRecord taken = addRecord(dinner, otc("먹은 걸로 고친 약"));
        DoseRecord notTaken = addRecord(dinner, otc("못 먹은 걸로 고친 약"));
        DoseRecord checked = addRecord(dinner, otc("체크리스트로 먹은 약"));
        take(checked, at(YESTERDAY, 19, 5));
        for (DoseRecord doseRecord : List.of(taken, notTaken)) {
            doseRecord.startReminding();
            doseRecord.markMissed();
        }
        taken.correctToTaken(at(YESTERDAY, 19, 0), CheckedVia.PAST_CARD, NOW);
        notTaken.correctToNotTaken(CheckedVia.PAST_CARD, NOW);

        assertThat(getToday(NOW).pastMissed())
            .extracting(TodayResponse.PastMissed::doseRecordId, TodayResponse.PastMissed::doseStatus)
            .containsExactlyInAnyOrder(
                tuple(taken.getId(), DoseStatus.TAKEN),
                tuple(notTaken.getId(), DoseStatus.NOT_TAKEN));
    }

    @Test
    @DisplayName("TDY-01 필요할 때만 약은 오늘 먹은 횟수를 세고, 일정에는 넣지 않는다")
    void asNeeded() {
        Medication asNeeded = medicationRepository.save(
            medication(MedicationType.OTC, null, "두통약", DurationType.AS_NEEDED, null));
        saveTakenWithoutSlot(asNeeded, at(YESTERDAY, 23, 59));
        saveTakenWithoutSlot(asNeeded, at(TODAY, 0, 0));
        saveTakenWithoutSlot(asNeeded, at(TODAY, 9, 0));

        TodayResponse response = getToday(NOW);

        assertThat(response.asNeededMedications()).containsExactly(
            new TodayResponse.AsNeededMedication(asNeeded.getId(), "두통약", 2));
        assertThat(response.hasMedication()).isTrue();
        assertThat(response.remainingCount()).isZero();
        assertThat(response.slots()).isEmpty();
    }

    @Test
    @DisplayName("TDY-01 오늘이 마지막 날인 약만 endedToday에 넣는다")
    void endedToday() {
        Medication endsToday = medicationRepository.save(endingOn(TODAY, "오늘 끝나는 약"));
        medicationRepository.save(endingOn(TODAY.plusDays(1), "내일 끝나는 약"));
        medicationRepository.save(otc("계속 먹는 약"));

        assertThat(getToday(NOW).endedToday()).containsExactly(
            new TodayResponse.EndedMedication(endsToday.getId(), "오늘 끝나는 약"));
    }

    // ---- 도우미 ----

    // 실제 요청처럼 DB에서 새로 읽게 한다
    private TodayResponse getToday(OffsetDateTime now) {
        entityManager.flush();
        entityManager.clear();
        return todayService.getToday(patient.getId(), now);
    }

    private DoseSlot saveSlot(LocalDate date, SlotType slotType, int hour, int minute) {
        return doseSlotRepository.save(DoseSlot.create(patient, date, slotType, at(date, hour, minute)));
    }

    // 회차 시간대에 맞는 일정(식후 30분, 취침 전은 0분)과 기록을 같이 저장한다
    private DoseRecord addRecord(DoseSlot doseSlot, Medication medication) {
        medicationRepository.save(medication);
        boolean isBedtime = doseSlot.getSlotType() == SlotType.BEDTIME;
        medicationScheduleRepository.save(MedicationSchedule.create(medication,
            isBedtime ? TimingType.BEDTIME : TimingType.AFTER_MEAL, doseSlot.getSlotType(), isBedtime ? 0 : 30));
        return doseRecordRepository.save(DoseRecord.scheduled(doseSlot, medication));
    }

    private void take(DoseRecord doseRecord, OffsetDateTime takenAt) {
        doseRecord.take(true, CheckedVia.CHECKLIST, takenAt);
    }

    // 마지막 알림까지 체크하지 않아 미복용 처리된 상태로 만든다
    private void miss(DoseSlot doseSlot, DoseRecord doseRecord, OffsetDateTime missedAt) {
        doseSlot.advanceTo(4, missedAt);
        doseRecord.startReminding();
        doseRecord.markMissed();
        doseSlot.markMissedProcessed(missedAt);
    }

    // DOS-02가 만들 기록과 같은 모양: 회차 없이 바로 TAKEN
    private void saveTakenWithoutSlot(Medication medication, OffsetDateTime takenAt) {
        DoseRecord doseRecord = DoseRecord.scheduled(null, medication);
        doseRecord.take(false, CheckedVia.TODAY, takenAt);
        doseRecordRepository.save(doseRecord);
    }

    private Medication endingOn(LocalDate endDate, String name) {
        return medication(MedicationType.OTC, null, name, DurationType.CUSTOM, endDate);
    }

    private Medication prescribed(String name) {
        Prescription prescription = prescriptionRepository.save(
            Prescription.create(patient, "감기약", YESTERDAY, patient));
        return medication(MedicationType.PRESCRIPTION, prescription, name, DurationType.CONTINUOUS, null);
    }

    private Medication otc(String name) {
        return medication(MedicationType.OTC, null, name, DurationType.CONTINUOUS, null);
    }

    // 영양제 등록 API가 없어서 품목보고번호를 직접 넣는다 (CHECK: 영양제는 supplement_report_no 필수)
    private Medication supplement(String name) {
        Medication medication = medication(MedicationType.SUPPLEMENT, null, name, DurationType.CONTINUOUS, null);
        ReflectionTestUtils.setField(medication, "supplementReportNo", SUPPLEMENT_REPORT_NO);
        return medication;
    }

    // 어제부터 먹은 약. 계속 먹거나 필요할 때만이면 endDate는 null (CHECK)
    private Medication medication(MedicationType type, Prescription prescription, String name,
                                  DurationType durationType, LocalDate endDate) {
        String itemSeq = switch (type) {
            case PRESCRIPTION -> ETC_ITEM_SEQ;
            case OTC -> OTC_ITEM_SEQ;
            case SUPPLEMENT -> null;
        };
        return Medication.builder()
            .deviceUser(patient)
            .prescription(prescription)
            .medicationType(type)
            .itemSeq(itemSeq)
            .displayName(name)
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(durationType == DurationType.AS_NEEDED ? null : 1)
            .durationType(durationType)
            .startDate(YESTERDAY)
            .endDate(endDate)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(patient)
            .build();
    }

    private static OffsetDateTime at(LocalDate date, int hour, int minute) {
        return OffsetDateTime.of(date, LocalTime.of(hour, minute), KST);
    }
}
