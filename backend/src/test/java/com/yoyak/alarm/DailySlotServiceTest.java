package com.yoyak.alarm;

import static org.assertj.core.api.Assertions.assertThat;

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
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalTime;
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

// 실제 로컬 DB에 저장하고 끝나면 되돌린다. 12/22(오늘) 회차를 만든다
@SpringBootTest
@Transactional
class DailySlotServiceTest {

    // 로컬 시드: 타이레놀정500(OTC)
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);
    private static final LocalDate TODAY = LocalDate.of(2026, 12, 22);

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private MedicationRepository medicationRepository;

    @Autowired
    private MedicationScheduleRepository medicationScheduleRepository;

    @Autowired
    private DoseSlotRepository doseSlotRepository;

    @Autowired
    private DoseRecordRepository doseRecordRepository;

    @Autowired
    private DailySlotService dailySlotService;

    private DeviceUser deviceUser;

    @BeforeEach
    void setUp() {
        deviceUser = DeviceUser.create(deviceTokenProvider.hash("daily-slot-test"));
        deviceUser.saveMealTimes(LocalTime.of(8, 0), LocalTime.of(12, 30), LocalTime.of(18, 30), LocalTime.of(22, 0));
        deviceUserRepository.save(deviceUser);
    }

    @Test
    @DisplayName("계속 먹는 약은 점심 후 30분(13:00)·저녁 후 30분(19:00) 회차와 SCHEDULED 기록을 만든다")
    void createTodaySlots() {
        Medication medication = addMedication(DurationType.CONTINUOUS, TODAY.minusDays(1), null);

        int createdCount = dailySlotService.createSlots(deviceUser.getId(), TODAY);

        assertThat(createdCount).isEqualTo(2);
        List<DoseSlot> slots = todaySlots();
        assertThat(slots).extracting(DoseSlot::getScheduledAt)
            .containsExactlyInAnyOrder(at(13, 0), at(19, 0));
        assertThat(slots).extracting(DoseSlot::getNextAlarmAt)
            .containsExactlyInAnyOrder(at(13, 0), at(19, 0));
        assertThat(doseRecordRepository.findAllByMedicationId(medication.getId()))
            .extracting(DoseRecord::getDoseStatus).containsOnly(DoseStatus.SCHEDULED).hasSize(2);
    }

    @Test
    @DisplayName("같은 날 두 번 돌려도(서버 재시작) 기록이 늘지 않는다")
    void runTwice() {
        Medication medication = addMedication(DurationType.CONTINUOUS, TODAY.minusDays(1), null);
        dailySlotService.createSlots(deviceUser.getId(), TODAY);

        int createdCount = dailySlotService.createSlots(deviceUser.getId(), TODAY);

        assertThat(createdCount).isZero();
        assertThat(todaySlots()).hasSize(2);
        assertThat(doseRecordRepository.findAllByMedicationId(medication.getId())).hasSize(2);
    }

    @Test
    @DisplayName("같은 시각에 먹는 약 2개는 회차 1개에 기록 2개")
    void sameTimeMedications() {
        addMedication(DurationType.CONTINUOUS, TODAY.minusDays(1), null);
        addMedication(DurationType.CONTINUOUS, TODAY.minusDays(3), null);

        dailySlotService.createSlots(deviceUser.getId(), TODAY);

        List<DoseSlot> slots = todaySlots();
        assertThat(slots).hasSize(2);
        assertThat(slots).allSatisfy(slot ->
            assertThat(doseRecordRepository.findAllByDoseSlotId(slot.getId())).hasSize(2));
    }

    @Test
    @DisplayName("필요할 때 먹는 약·중단한 약·오늘 등록한 약·기간 끝난 약은 회차를 만들지 않는다")
    void skipNonTargets() {
        addMedication(DurationType.AS_NEEDED, TODAY.minusDays(1), null);
        Medication stopped = addMedication(DurationType.CONTINUOUS, TODAY.minusDays(1), null);
        // 약 중단 API(DRW)가 아직 없어서 상태를 직접 넣는다 (CHECK: STOPPED이면 stopped_at 필수)
        ReflectionTestUtils.setField(stopped, "medicationStatus", MedicationStatus.STOPPED);
        ReflectionTestUtils.setField(stopped, "stoppedAt", at(9, 0).minusDays(1));
        addMedication(DurationType.CONTINUOUS, TODAY, null);
        addMedication(DurationType.CUSTOM, TODAY.minusDays(3), TODAY.minusDays(1));

        int createdCount = dailySlotService.createSlots(deviceUser.getId(), TODAY);

        assertThat(createdCount).isZero();
        assertThat(todaySlots()).isEmpty();
        assertThat(dailySlotService.findTargetUserIds(TODAY)).doesNotContain(deviceUser.getId());
    }

    @Test
    @DisplayName("end_date가 어제인 약은 COMPLETED, 오늘까지인 약과 중단한 약은 그대로")
    void completeExpired() {
        Medication expired = addMedication(DurationType.CUSTOM, TODAY.minusDays(3), TODAY.minusDays(1));
        Medication endsToday = addMedication(DurationType.CUSTOM, TODAY.minusDays(3), TODAY);

        dailySlotService.completeExpired(TODAY);

        assertThat(expired.getMedicationStatus()).isEqualTo(MedicationStatus.COMPLETED);
        assertThat(endsToday.getMedicationStatus()).isEqualTo(MedicationStatus.ACTIVE);
        assertThat(dailySlotService.findTargetUserIds(TODAY)).contains(deviceUser.getId());
    }

    @Test
    @DisplayName("12/19까지 회차가 있고 12/22에 켜지면 12/20·12/21만 채우고, 다시 돌려도 늘지 않는다")
    void createSkippedSlots() {
        addMedication(DurationType.CONTINUOUS, TODAY.minusDays(5), null);
        dailySlotService.createSlots(deviceUser.getId(), TODAY.minusDays(3));

        assertThat(dailySlotService.findSkippedCheckUserIds(TODAY)).contains(deviceUser.getId());
        assertThat(dailySlotService.createSkippedSlots(deviceUser.getId(), TODAY)).isEqualTo(4);

        assertThat(slotsOn(TODAY.minusDays(4))).isEmpty();
        assertThat(slotsOn(TODAY.minusDays(2))).extracting(DoseSlot::getScheduledAt)
            .containsExactlyInAnyOrder(at(13, 0).minusDays(2), at(19, 0).minusDays(2));
        assertThat(slotsOn(TODAY.minusDays(1))).hasSize(2);
        assertThat(todaySlots()).isEmpty();
        assertThat(dailySlotService.createSkippedSlots(deviceUser.getId(), TODAY)).isZero();
    }

    @Test
    @DisplayName("꺼져 있는 동안 기간이 끝난 약은 끝난 날까지만 채운다")
    void createSkippedSlotsUntilEndDate() {
        addMedication(DurationType.CUSTOM, TODAY.minusDays(4), TODAY.minusDays(2));
        dailySlotService.createSlots(deviceUser.getId(), TODAY.minusDays(3));

        assertThat(dailySlotService.createSkippedSlots(deviceUser.getId(), TODAY)).isEqualTo(2);

        assertThat(slotsOn(TODAY.minusDays(2))).hasSize(2);
        assertThat(slotsOn(TODAY.minusDays(1))).isEmpty();
    }

    @Test
    @DisplayName("회차가 하나도 없으면 등록한 다음 날부터 채우고, 필요할 때 먹는 약은 만들지 않는다")
    void createSkippedSlotsWithoutAnySlot() {
        addMedication(DurationType.AS_NEEDED, TODAY.minusDays(5), null);
        assertThat(dailySlotService.createSkippedSlots(deviceUser.getId(), TODAY)).isZero();

        addMedication(DurationType.CONTINUOUS, TODAY.minusDays(2), null);
        assertThat(dailySlotService.createSkippedSlots(deviceUser.getId(), TODAY)).isEqualTo(2);

        assertThat(slotsOn(TODAY.minusDays(2))).isEmpty();
        assertThat(slotsOn(TODAY.minusDays(1))).hasSize(2);
    }

    // 점심·저녁 식후 30분 두 번 먹는 약
    private Medication addMedication(DurationType durationType, LocalDate startDate, LocalDate endDate) {
        Medication medication = medicationRepository.save(Medication.builder()
            .deviceUser(deviceUser)
            .medicationType(MedicationType.OTC)
            .itemSeq(OTC_ITEM_SEQ)
            .displayName("회차 생성 테스트 약")
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(durationType == DurationType.AS_NEEDED ? null : 2)
            .durationType(durationType)
            .startDate(startDate)
            .endDate(endDate)
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(deviceUser)
            .build());
        medicationScheduleRepository.save(MedicationSchedule.create(medication, TimingType.AFTER_MEAL, SlotType.LUNCH, 30));
        medicationScheduleRepository.save(MedicationSchedule.create(medication, TimingType.AFTER_MEAL, SlotType.DINNER, 30));
        return medication;
    }

    private List<DoseSlot> todaySlots() {
        return slotsOn(TODAY);
    }

    private List<DoseSlot> slotsOn(LocalDate date) {
        return doseSlotRepository.findAllByDeviceUserIdAndSlotDate(deviceUser.getId(), date);
    }

    private static OffsetDateTime at(int hour, int minute) {
        return OffsetDateTime.of(2026, 12, 22, hour, minute, 0, 0, KST);
    }
}
