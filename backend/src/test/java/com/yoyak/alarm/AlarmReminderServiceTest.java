package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;

import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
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
    private AlarmStepPolicy alarmStepPolicy;

    private DeviceUser deviceUser;
    private DoseSlot doseSlot;

    @BeforeEach
    void setUp() {
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("alarm-reminder-test")));
        doseSlot = doseSlotRepository.save(DoseSlot.create(deviceUser, TODAY, SlotType.LUNCH, SCHEDULED_AT));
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
    @DisplayName("4단계 뒤 14:15에는 아무것도 하지 않는다 (미복용 처리는 12/22)")
    void nothingAfterLastStep() {
        addRecord(MedicationType.OTC, OTC_ITEM_SEQ);
        processAt(at(13, 0));
        processAt(at(13, 15));
        processAt(at(13, 30));
        processAt(at(14, 0));

        processAt(at(14, 15));

        assertSlot(4, at(14, 15));
        assertThat(alarmRepository.findAllByDoseSlotId(doseSlot.getId())).hasSize(4);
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

    // "지금"을 정해서 서비스를 부른다. 같은 테스트 트랜잭션 안에서 돈다
    private void processAt(OffsetDateTime now) {
        Clock clock = Clock.fixed(now.toInstant(), ClockConfig.KST);
        new AlarmReminderService(doseSlotRepository, doseRecordRepository, alarmRepository, alarmStepPolicy, clock)
            .process(doseSlot.getId());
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

    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(2026, 12, 21, hour, minute, 0, 0, KST);
    }
}
