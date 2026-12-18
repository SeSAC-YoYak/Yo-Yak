package com.yoyak.medication;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.yoyak.alarm.DoseSlot;
import com.yoyak.alarm.DoseSlotRepository;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest
@Transactional
class MedicationEntityTest {

    // 로컬 시드의 처방약 (노바스크정5밀리그람, ETC)과 일반의약품 (타이레놀정500밀리그람, OTC)
    private static final String ETC_ITEM_SEQ = "200610660";
    private static final String OTC_ITEM_SEQ = "202106092";
    private static final ZoneOffset KST = ZoneOffset.ofHours(9);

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

    private DeviceUser deviceUser;

    @BeforeEach
    void setUp() {
        deviceUser = deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash("medication-entity-test")));
    }

    @Test
    @DisplayName("처방·약·복용 규칙·회차·기록을 DB CHECK에 걸리지 않고 저장한다")
    void saveAll() {
        LocalDate today = LocalDate.of(2026, 12, 17);
        Prescription prescription = prescriptionRepository.saveAndFlush(
            Prescription.create(deviceUser, "혈압약", today, deviceUser));
        Medication medication = medicationRepository.saveAndFlush(prescriptionMedication(prescription, today));
        MedicationSchedule schedule = medicationScheduleRepository.saveAndFlush(
            MedicationSchedule.create(medication, TimingType.AFTER_MEAL, SlotType.LUNCH, 30));

        OffsetDateTime scheduledAt = OffsetDateTime.of(today.atTime(13, 0), KST);
        DoseSlot doseSlot = doseSlotRepository.saveAndFlush(
            DoseSlot.create(deviceUser, today, SlotType.LUNCH, scheduledAt));
        DoseRecord doseRecord = doseRecordRepository.saveAndFlush(DoseRecord.scheduled(doseSlot, medication));

        assertThat(medication.getMedicationStatus()).isEqualTo(MedicationStatus.ACTIVE);
        assertThat(schedule.getOffsetMinutes()).isEqualTo(30);
        assertThat(doseSlot.getAlarmStep()).isZero();
        assertThat(doseSlot.getNextAlarmAt()).isEqualTo(scheduledAt);
        assertThat(doseRecord.getDoseStatus()).isEqualTo(DoseStatus.SCHEDULED);
        assertThat(doseRecord.getDoseAmount()).isEqualByComparingTo("1");
        assertThat(doseSlotRepository.findByDeviceUserIdAndScheduledAt(deviceUser.getId(), scheduledAt)).isPresent();
        assertThat(medicationRepository.existsByDeviceUserIdAndMedicationStatus(
            deviceUser.getId(), MedicationStatus.ACTIVE)).isTrue();
    }

    @Test
    @DisplayName("같은 사용자·같은 시각의 회차는 두 개 만들 수 없다 (UNIQUE)")
    void duplicateSlot() {
        LocalDate today = LocalDate.of(2026, 12, 17);
        OffsetDateTime scheduledAt = OffsetDateTime.of(today.atTime(13, 0), KST);
        doseSlotRepository.saveAndFlush(DoseSlot.create(deviceUser, today, SlotType.LUNCH, scheduledAt));

        assertThatThrownBy(() -> doseSlotRepository.saveAndFlush(
            DoseSlot.create(deviceUser, today, SlotType.LUNCH, scheduledAt)))
            .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    @DisplayName("drug 표에서 전문/일반을 읽고, 없는 약은 비어 있다")
    void findDrugEtcOtc() {
        assertThat(medicationRepository.findDrugEtcOtc(ETC_ITEM_SEQ)).contains("ETC");
        assertThat(medicationRepository.findDrugEtcOtc(OTC_ITEM_SEQ)).contains("OTC");
        assertThat(medicationRepository.findDrugEtcOtc("999999999")).isEmpty();
    }

    private Medication prescriptionMedication(Prescription prescription, LocalDate today) {
        return Medication.builder()
            .deviceUser(deviceUser)
            .prescription(prescription)
            .medicationType(MedicationType.PRESCRIPTION)
            .itemSeq(ETC_ITEM_SEQ)
            .displayName("노바스크정5밀리그람(암로디핀베실산염)")
            .recognizedName("노바스크정5mg")
            .isNameCorrected(true)
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .totalDays(3)
            .durationType(DurationType.CUSTOM)
            .firstDoseSlot(SlotType.LUNCH)
            .startDate(today)
            .endDate(today.plusDays(2))
            .registrationChannel(RegistrationChannel.ENVELOPE)
            .registeredBy(deviceUser)
            .build();
    }
}
