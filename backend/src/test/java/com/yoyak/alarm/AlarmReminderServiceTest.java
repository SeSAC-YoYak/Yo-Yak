package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;

import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.transaction.annotation.Transactional;

// 실제 로컬 DB에 저장하고 끝나면 되돌린다. 첫 알림 13:00 회차로 ALM-03 단계표를 따라간다
@SpringBootTest
@Transactional
class AlarmReminderServiceTest {

    // 로컬 시드: 노바스크정(ETC), 타이레놀정500(OTC)
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 21);
    private static final OffsetDateTime SCHEDULED_AT = at(13, 0);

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
    private GuardianLinkRepository guardianLinkRepository;

    @Autowired
    private AlarmStepPolicy alarmStepPolicy;

    private DeviceUser deviceUser;
    private DoseSlot doseSlot;

    @BeforeEach
    void setUp() {
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("alarm-reminder-test")));
        doseSlot = doseSlotRepository.save(DoseSlot.create(deviceUser, TODAY, SlotType.LUNCH, SCHEDULED_AT));
        // created_at은 실제 시각으로 들어가서, 00:00에 만들어진 회차로 맞춘다
        createdAt(at(0, 0));
    }

    @Test
    @DisplayName("13:00·13:15·13:30·14:00에 1~4단계 알림을 만들고, 기록은 REMINDING, 다음 처리는 14:15")
    void remindFourSteps() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);

        processAt(at(13, 0));
        assertSlot(1, at(13, 15));
        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.REMINDING);

        processAt(at(13, 15));
        assertSlot(2, at(13, 30));
        processAt(at(13, 30));
        assertSlot(3, at(14, 0));
        processAt(at(14, 0));
        assertSlot(4, at(14, 15));

        List<Alarm> alarms = alarmRepository.findAllByDoseSlotId(doseSlot.getId());
        assertThat(alarms).extracting(Alarm::getAlarmStep).containsExactlyInAnyOrder(1, 2, 3, 4);
        assertThat(alarms).extracting(Alarm::getAlarmType).containsOnly(AlarmType.DOSE);
        assertThat(alarms).extracting(Alarm::getDeliverAt)
            .containsExactlyInAnyOrder(at(13, 0), at(13, 15), at(13, 30), at(14, 0));
    }

    @Test
    @DisplayName("처리할 시각 전이면 아무것도 하지 않는다")
    void notDueYet() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);

        processAt(at(12, 59));

        assertSlot(0, SCHEDULED_AT);
        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.SCHEDULED);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("모두 TAKEN이면 알림을 만들지 않고 회차를 멈춘다")
    void allTaken() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        markTaken(doseRecord);

        processAt(at(13, 0));

        assertThat(doseSlot.getNextAlarmAt()).isNull();
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("일부만 TAKEN이면 계속 알리고, 안 먹은 약만 REMINDING이 된다")
    void partlyTaken() {
        DoseRecord taken = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        DoseRecord untaken = addRecord(MedicationType.PRESCRIPTION, ETC_ITEM_SEQ);
        markTaken(taken);

        processAt(at(13, 0));

        assertSlot(1, at(13, 15));
        assertThat(taken.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(untaken.getDoseStatus()).isEqualTo(DoseStatus.REMINDING);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).hasSize(1);
    }

    @Test
    @DisplayName("중단(STOPPED)된 약만 남은 회차는 알림 대상이 없어 멈춘다")
    void stoppedMedicationOnly() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        Medication medication = doseRecord.getMedication();
        // 약 중단 메서드가 아직 없어서 상태를 직접 넣는다 (CHECK: STOPPED이면 stopped_at 필수)
        ReflectionTestUtils.setField(medication, "medicationStatus", MedicationStatus.STOPPED);
        ReflectionTestUtils.setField(medication, "stoppedAt", at(12, 0));

        processAt(at(13, 0));

        assertThat(doseSlot.getNextAlarmAt()).isNull();
        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.SCHEDULED);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("밀린 회차를 13:40에 처음 처리하면 3단계 알림 1개만 만들고 다음 처리는 14:00")
    void catchUp() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);

        processAt(at(13, 40));

        assertSlot(3, at(14, 0));
        List<Alarm> alarms = alarmRepository.findAllByDoseSlotId(doseSlot.getId());
        assertThat(alarms).hasSize(1);
        assertThat(alarms.get(0).getAlarmStep()).isEqualTo(3);
        assertThat(alarms.get(0).getDeliverAt()).isEqualTo(at(13, 30));
    }

    @Test
    @DisplayName("알림을 끈 사용자는 알림 행만 없고 단계·시각·REMINDING은 같다")
    void alarmDisabled() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        // 알림 끄기 API(SET-01)가 아직 없어서 값을 직접 넣는다
        ReflectionTestUtils.setField(deviceUser, "alarmEnabled", false);

        processAt(at(13, 0));

        assertSlot(1, at(13, 15));
        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.REMINDING);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("미복용 처리 시각(14:15)이 지난 16:00에 처음 처리하면 지난 알림은 만들지 않고 4단계·다음 14:15로 맞춘다")
    void pastMissedTime() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);

        processAt(at(16, 0));

        assertSlot(4, at(14, 15));
        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.REMINDING);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("3단계까지 보낸 뒤 밀려서 14:20에 처리하면 4단계 알림은 만들지 않는다")
    void pastMissedTimeAfterSomeSteps() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        processAt(at(13, 0));
        processAt(at(13, 15));
        processAt(at(13, 30));

        processAt(at(14, 20));

        assertSlot(4, at(14, 15));
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId()))
            .extracting(Alarm::getAlarmStep).containsExactlyInAnyOrder(1, 2, 3);
    }

    @Test
    @DisplayName("13:30에 안 먹은 약이 있고 보호자가 연결돼 있으면 보호자 미확인 알림 1개를 보호자에게 만든다")
    void guardianUnchecked() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        GuardianLink guardianLink = connectGuardian();

        processAt(at(13, 0));
        processAt(at(13, 15));
        assertThat(guardianAlarms()).isEmpty();

        processAt(at(13, 30));

        List<Alarm> guardianAlarms = guardianAlarms();
        assertThat(guardianAlarms).hasSize(1);
        Alarm alarm = guardianAlarms.get(0);
        assertThat(alarm.getAlarmType()).isEqualTo(AlarmType.GUARDIAN_UNCHECKED);
        assertThat(alarm.getReceiver().getId()).isEqualTo(guardianLink.getGuardianId());
        assertThat(alarm.getGuardianLink().getId()).isEqualTo(guardianLink.getId());
        assertThat(alarm.getDeliverAt()).isEqualTo(at(13, 30));
        assertThat(alarm.getAlarmStep()).isNull();
        assertThat(doseSlot.getGuardianNotifiedAt()).isEqualTo(at(13, 30));
        assertSlot(3, at(14, 0));
    }

    @Test
    @DisplayName("보호자 미확인 알림은 회차당 한 번이다 (14:00 4단계에서 다시 만들지 않는다)")
    void guardianUncheckedOnce() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();

        processAt(at(13, 30));
        processAt(at(14, 0));

        assertThat(guardianAlarms()).hasSize(1);
        assertSlot(4, at(14, 15));
    }

    @Test
    @DisplayName("밀려서 14:05에 처음 처리해도 보호자 미확인 알림은 한 번 만든다 (보낼 시각은 13:30)")
    void guardianUncheckedOnCatchUp() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();

        processAt(at(14, 5));

        assertThat(guardianAlarms()).extracting(Alarm::getDeliverAt).containsExactly(at(13, 30));
        assertSlot(4, at(14, 15));
    }

    @Test
    @DisplayName("보호자 연결이 해제됐으면 보호자 알림을 만들지 않고, 복용 알림 3단계는 그대로 만든다")
    void disconnectedGuardian() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian().disconnect(deviceUser.getId(), at(12, 30));

        processAt(at(13, 30));

        assertThat(guardianAlarms()).isEmpty();
        assertThat(doseSlot.isGuardianNotified()).isFalse();
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId()))
            .extracting(Alarm::getAlarmStep).containsExactly(3);
    }

    @Test
    @DisplayName("13:30 전에 다 먹었으면 보호자 알림을 만들지 않는다")
    void takenBeforeGuardianTime() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        processAt(at(13, 0));
        processAt(at(13, 15));
        markTaken(doseRecord);

        processAt(at(13, 30));

        assertThat(guardianAlarms()).isEmpty();
        assertThat(doseSlot.getNextAlarmAt()).isNull();
    }

    @Test
    @DisplayName("알림을 끈 사용자는 보호자 알림 행을 만들지 않지만 보호자 알림 시각은 기록한다")
    void guardianWithAlarmDisabled() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        ReflectionTestUtils.setField(deviceUser, "alarmEnabled", false);

        processAt(at(13, 30));

        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
        assertThat(doseSlot.getGuardianNotifiedAt()).isEqualTo(at(13, 30));
    }
    @Test
    @DisplayName("14:15까지 체크가 없으면 MISSED로 바꾸고 회차를 끝낸다 (보호자가 없으면 보호자 알림 없음)")
    void missedAfterLastStep() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        processFourSteps();

        processAt(at(14, 15));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(doseSlot.getMissedProcessedAt()).isEqualTo(at(14, 15));
        assertSlot(4, null);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).hasSize(4);
    }

    @Test
    @DisplayName("일부만 먹었으면 안 먹은 약만 MISSED, 보호자에게 미복용 알림 1개 (보낼 시각 14:15)")
    void missedWithGuardian() {
        DoseRecord taken = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        DoseRecord untaken = addRecord(MedicationType.PRESCRIPTION, ETC_ITEM_SEQ);
        GuardianLink guardianLink = connectGuardian();
        processFourSteps();
        markTaken(taken);

        processAt(at(14, 15));

        assertThat(taken.getDoseStatus()).isEqualTo(DoseStatus.TAKEN);
        assertThat(untaken.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        List<Alarm> missedAlarms = alarmRepository.findAllByDoseSlotId(doseSlot.getId()).stream()
            .filter(alarm -> alarm.getAlarmType() == AlarmType.GUARDIAN_MISSED)
            .toList();
        assertThat(missedAlarms).hasSize(1);
        assertThat(missedAlarms.get(0).getReceiver().getId()).isEqualTo(guardianLink.getGuardianId());
        assertThat(missedAlarms.get(0).getDeliverAt()).isEqualTo(at(14, 15));
    }

    @Test
    @DisplayName("미복용 처리한 회차는 다시 찾지 않고, 다시 불러도 아무것도 바뀌지 않는다")
    void missedOnlyOnce() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        processFourSteps();
        assertThat(doseSlotRepository.findDueSlotIds(at(14, 15))).contains(doseSlot.getId());

        processAt(at(14, 15));
        processAt(at(14, 30));

        assertThat(doseSlotRepository.findDueSlotIds(at(14, 30))).doesNotContain(doseSlot.getId());
        assertThat(guardianAlarms()).extracting(Alarm::getAlarmType)
            .containsExactlyInAnyOrder(AlarmType.GUARDIAN_UNCHECKED, AlarmType.GUARDIAN_MISSED);
    }

    @Test
    @DisplayName("알림을 끈 사용자도 14:15에 MISSED는 기록하고, 알림 행은 만들지 않는다")
    void missedWithAlarmDisabled() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        ReflectionTestUtils.setField(deviceUser, "alarmEnabled", false);
        processFourSteps();

        processAt(at(14, 15));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(doseSlot.getMissedProcessedAt()).isEqualTo(at(14, 15));
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("서버가 꺼져 있다 16:00에 켜지면 다음 실행(30초 뒤)에서 MISSED로 기록만 하고 보호자에게 알리지 않는다")
    void missedOnCatchUp() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();

        processAt(at(16, 0));
        assertSlot(4, at(14, 15));
        processAt(at(16, 0).plusSeconds(30));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertSlot(4, null);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("복용 알림을 한 번 보낸 뒤 서버가 꺼졌다 16:00에 켜지면 보호자에게 미복용을 알린다")
    void missedOnCatchUpAfterFirstAlarm() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        processAt(at(13, 0));

        processAt(at(16, 0));
        processAt(at(16, 0).plusSeconds(30));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).extracting(Alarm::getAlarmType)
            .containsExactlyInAnyOrder(AlarmType.DOSE, AlarmType.GUARDIAN_MISSED);
    }

    @Test
    @DisplayName("16:00에 늦게 만들어진 회차는 MISSED로 기록만 하고 복용 알림·보호자 알림을 만들지 않는다")
    void createdLateAfterMissedTime() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        createdAt(at(16, 0));

        processAt(at(16, 0));
        processAt(at(16, 0).plusSeconds(30));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(doseSlot.getMissedProcessedAt()).isEqualTo(at(16, 0).plusSeconds(30));
        assertSlot(4, null);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
    }

    @Test
    @DisplayName("13:05에 만들어진 회차는 지난 1단계만 건너뛰고 13:15·13:30·14:00 알림과 보호자 알림을 보낸다")
    void createdLateAfterFirstStep() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        createdAt(at(13, 5));

        processAt(at(13, 5));
        assertSlot(1, at(13, 15));
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).isEmpty();
        processAt(at(13, 15));
        processAt(at(13, 30));
        processAt(at(14, 0));
        processAt(at(14, 15));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId()))
            .filteredOn(alarm -> alarm.getAlarmType() == AlarmType.DOSE)
            .extracting(Alarm::getAlarmStep).containsExactlyInAnyOrder(2, 3, 4);
        assertThat(guardianAlarms()).extracting(Alarm::getAlarmType)
            .containsExactlyInAnyOrder(AlarmType.GUARDIAN_UNCHECKED, AlarmType.GUARDIAN_MISSED);
    }

    @Test
    @DisplayName("13:40에 만들어진 회차는 14:00 마지막 알림만 보내고, 보호자에게는 미확인 없이 미복용만 알린다")
    void createdLateBeforeMissedTime() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        createdAt(at(13, 40));

        processAt(at(13, 40));
        assertSlot(3, at(14, 0));
        processAt(at(14, 0));
        processAt(at(14, 15));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(doseSlot.isGuardianNotified()).isFalse();
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId()))
            .filteredOn(alarm -> alarm.getAlarmType() == AlarmType.DOSE)
            .extracting(Alarm::getAlarmStep).containsExactly(4);
        assertThat(guardianAlarms()).extracting(Alarm::getAlarmType)
            .containsExactly(AlarmType.GUARDIAN_MISSED);
    }

    @Test
    @DisplayName("알림 중에 약이 기간 종료(COMPLETED)돼도 마지막 알림과 미복용 처리까지 한다")
    void completedDuringReminding() {
        DoseRecord doseRecord = addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        connectGuardian();
        processAt(at(13, 0));
        processAt(at(13, 15));
        processAt(at(13, 30));
        // 23:00 회차라면 00:00 회차 생성 작업이 여기서 완료 처리한다
        doseRecord.getMedication().complete();

        processAt(at(14, 0));
        processAt(at(14, 15));

        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.MISSED);
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId()))
            .filteredOn(alarm -> alarm.getAlarmType() == AlarmType.DOSE)
            .extracting(Alarm::getAlarmStep).containsExactlyInAnyOrder(1, 2, 3, 4);
        assertThat(guardianAlarms()).extracting(Alarm::getAlarmType)
            .containsExactlyInAnyOrder(AlarmType.GUARDIAN_UNCHECKED, AlarmType.GUARDIAN_MISSED);
    }

    // "지금"을 정해서 서비스를 부른다. 같은 테스트 트랜잭션 안에서 돈다
    private void processAt(OffsetDateTime now) {
        Clock clock = Clock.fixed(now.toInstant(), ClockConfig.KST);
        new AlarmReminderService(doseSlotRepository, doseRecordRepository, alarmRepository,
            guardianLinkRepository, deviceUserRepository, alarmStepPolicy, clock)
            .process(doseSlot.getId());
    }

    private void createdAt(OffsetDateTime createdAt) {
        ReflectionTestUtils.setField(doseSlot, "createdAt", createdAt);
    }

    private void assertSlot(int alarmStep, OffsetDateTime nextAlarmAt) {
        assertThat(doseSlot.getAlarmStep()).isEqualTo(alarmStep);
        assertThat(doseSlot.getNextAlarmAt()).isEqualTo(nextAlarmAt);
    }

    private DoseRecord addRecord(MedicationType medicationType, String itemSeq) {
        Medication medication = medicationRepository.save(Medication.builder()
            .deviceUser(deviceUser)
            .medicationType(medicationType)
            .itemSeq(itemSeq)
            .displayName("알림 테스트 약 " + itemSeq)
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.TODAY)
            .startDate(TODAY)
            .endDate(TODAY)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(deviceUser)
            .build());
        return doseRecordRepository.save(DoseRecord.scheduled(doseSlot, medication));
    }

    // 복용 체크 API(SLT-02)가 아직 없어서 상태를 직접 넣는다 (CHECK: TAKEN이면 taken_at 필수)
    private void markTaken(DoseRecord doseRecord) {
        ReflectionTestUtils.setField(doseRecord, "doseStatus", DoseStatus.TAKEN);
        ReflectionTestUtils.setField(doseRecord, "takenAt", at(12, 50));
    }

    private void processFourSteps() {
        processAt(at(13, 0));
        processAt(at(13, 15));
        processAt(at(13, 30));
        processAt(at(14, 0));
    }

    private GuardianLink connectGuardian() {
        DeviceUser guardian = deviceUserRepository.save(
            DeviceUser.create(deviceTokenProvider.hash("alarm-reminder-guardian")));
        return guardianLinkRepository.save(GuardianLink.connect(deviceUser.getId(), guardian.getId(), null, at(12, 0)));
    }

    private List<Alarm> guardianAlarms() {
        return alarmRepository.findAllByDoseSlotId(doseSlot.getId()).stream()
            .filter(alarm -> alarm.getAlarmType() != AlarmType.DOSE)
            .toList();
    }
    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(2026, 12, 21, hour, minute, 0, 0, KST);
    }
}
