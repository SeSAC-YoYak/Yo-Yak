package com.yoyak.medication;

import com.yoyak.alarm.DoseSlotGenerator;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Objects;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Slf4j
@Service
@RequiredArgsConstructor
public class MedicationService {

    private static final String ETC = "ETC";

    private final DeviceUserRepository deviceUserRepository;
    private final PrescriptionRepository prescriptionRepository;
    private final MedicationRepository medicationRepository;
    private final MedicationScheduleRepository medicationScheduleRepository;
    private final DoseTimeCalculator doseTimeCalculator;
    private final DoseSlotGenerator doseSlotGenerator;
    private final Clock clock;

    @Transactional(readOnly = true)
    public MedicationPreviewResponse preview(Long deviceUserId, MedicationPreviewRequest request) {
        DeviceUser targetUser = findTargetUser(deviceUserId, request.targetUserId());
        List<ScheduleRequest> schedules = request.schedulesOrEmpty();
        doseTimeCalculator.validate(schedules, request.durationType(), request.customDays(), request.firstDoseSlot());

        LocalDateTime now = LocalDateTime.now(clock);
        LocalDate startDate = now.toLocalDate();
        LocalDate endDate = doseTimeCalculator.endDate(request.durationType(), startDate, request.customDays());
        List<AlarmTime> alarmTimes = doseTimeCalculator.alarmTimes(targetUser, schedules);
        OffsetDateTime firstAlarmAt = doseTimeCalculator.firstAlarmAt(
            targetUser, schedules, request.firstDoseSlot(), startDate, endDate, now.toLocalTime());

        return new MedicationPreviewResponse(alarmTimes, firstAlarmAt, startDate, endDate);
    }


    @Transactional
    public MedicationCreateResponse create(Long deviceUserId, MedicationCreateRequest request) {
        DeviceUser targetUser = findTargetUser(deviceUserId, request.targetUserId());
        DeviceUser registeredBy = targetUser;

        validateCreateRequest(request);

        LocalDateTime now = LocalDateTime.now(clock);
        LocalDate today = now.toLocalDate();
        LocalTime nowTime = now.toLocalTime();

        Prescription prescription = savePrescriptionIfNeeded(targetUser, registeredBy, request);

        List<Long> medicationIds = new ArrayList<>();
        List<OffsetDateTime> firstAlarmAts = new ArrayList<>();
        int doseRecordCount = 0;
        for (MedicationItemRequest item : request.medications()) {
            List<ScheduleRequest> schedules = item.schedulesOrEmpty();
            LocalDate endDate = doseTimeCalculator.endDate(item.durationType(), today, item.customDays());

            Medication medication = medicationRepository.save(Medication.builder()
                .deviceUser(targetUser)
                .prescription(item.medicationType() == MedicationType.PRESCRIPTION ? prescription : null)
                .medicationType(item.medicationType())
                .itemSeq(item.itemSeq())
                .displayName(item.displayName())
                .recognizedName(item.recognizedName())
                .isNameCorrected(Boolean.TRUE.equals(item.isNameCorrected()))
                .doseAmount(item.doseAmount())
                .doseUnit(item.doseUnit())
                .dailyFrequency(item.durationType() == DurationType.AS_NEEDED ? null : item.dailyFrequency())
                .totalDays(item.totalDays())
                .durationType(item.durationType())
                .firstDoseSlot(item.firstDoseSlot())
                .startDate(today)
                .endDate(endDate)
                .registrationChannel(request.registrationChannel())
                .registeredBy(registeredBy)
                .build());
            medicationIds.add(medication.getId());

            schedules.forEach(schedule -> medicationScheduleRepository.save(MedicationSchedule.create(
                medication, schedule.timingType(), schedule.slotType(), schedule.offsetMinutes())));

            List<AlarmTime> todayAlarmTimes = doseTimeCalculator.todayAlarmTimes(
                targetUser, schedules, item.firstDoseSlot(), nowTime);
            doseRecordCount += doseSlotGenerator.createSlots(targetUser, medication, today, todayAlarmTimes);

            firstAlarmAts.add(doseTimeCalculator.firstAlarmAt(
                targetUser, schedules, item.firstDoseSlot(), today, endDate, nowTime));
        }

        OffsetDateTime firstAlarmAt = firstAlarmAts.stream()
            .filter(Objects::nonNull)
            .min(Comparator.naturalOrder())
            .orElse(null);

        log.info("약 등록: deviceUserId={}, medicationCount={}, todayDoseRecordCount={}",
            targetUser.getId(), medicationIds.size(), doseRecordCount);

        return new MedicationCreateResponse(
            targetUser.getId(),
            prescription == null ? null : prescription.getId(),
            medicationIds,
            firstAlarmAt,
            false);
    }

    private void validateCreateRequest(MedicationCreateRequest request) {
        if (request.registrationChannel() == RegistrationChannel.SEED) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }

        boolean hasPrescriptionMedication = request.medications().stream()
            .anyMatch(item -> item.medicationType() == MedicationType.PRESCRIPTION);
        // 400: 처방 이름 누락
        if (hasPrescriptionMedication && request.prescription() == null) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }

        for (MedicationItemRequest item : request.medications()) {
            // 영양제 등록은 화면만 (정책정의서, MED-02)
            if (item.medicationType() == MedicationType.SUPPLEMENT) {
                throw new BusinessException(ErrorCode.INVALID_INPUT);
            }
            doseTimeCalculator.validate(
                item.schedulesOrEmpty(), item.durationType(), item.customDays(), item.firstDoseSlot());
            validateDrug(item);
        }
    }

    // DB에 없는 약은 DRUG_NOT_CONFIRMED, OTC로 고른 전문의약품은 DRUG_TYPE_MISMATCH
    private void validateDrug(MedicationItemRequest item) {
        if (item.itemSeq() == null || item.itemSeq().isBlank()) {
            throw new BusinessException(ErrorCode.DRUG_NOT_CONFIRMED);
        }
        String etcOtc = medicationRepository.findDrugEtcOtc(item.itemSeq())
            .orElseThrow(() -> new BusinessException(ErrorCode.DRUG_NOT_CONFIRMED));
        if (item.medicationType() == MedicationType.OTC && ETC.equals(etcOtc)) {
            throw new BusinessException(ErrorCode.DRUG_TYPE_MISMATCH);
        }
    }

    // 처방약이 하나라도 있을 때만 처방 묶음을 만든다. 일반의약품만이면 prescription은 무시
    private Prescription savePrescriptionIfNeeded(DeviceUser targetUser, DeviceUser registeredBy,
                                                  MedicationCreateRequest request) {
        boolean hasPrescriptionMedication = request.medications().stream()
            .anyMatch(item -> item.medicationType() == MedicationType.PRESCRIPTION);
        if (!hasPrescriptionMedication) {
            return null;
        }
        PrescriptionRequest prescription = request.prescription();
        return prescriptionRepository.save(Prescription.create(
            targetUser, prescription.prescriptionName(), prescription.dispensedDate(), registeredBy));
    }

    // 대신 등록 보호자 연결되면
    private DeviceUser findTargetUser(Long deviceUserId, Long targetUserId) {
        if (targetUserId != null && !targetUserId.equals(deviceUserId)) {
            throw new BusinessException(ErrorCode.GUARDIAN_NOT_CONNECTED);
        }
        return deviceUserRepository.findById(deviceUserId)
            .orElseThrow(() -> new BusinessException(ErrorCode.DEVICE_TOKEN_INVALID));
    }
}


