package com.yoyak.record;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationStatus;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Clock;
import java.time.LocalDate;
import java.time.OffsetDateTime;

@Service
@Slf4j
@RequiredArgsConstructor
public class AsNeededDoseService {

    private final MedicationRepository medicationRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final Clock clock;

    @Transactional
    public AsNeededDoseResponse take(Long deviceUserId, Long medicationId, AsNeededDoseRequest request) {
        return take(deviceUserId, medicationId, request, OffsetDateTime.now(clock));
    }

    @Transactional
    AsNeededDoseResponse take(Long deviceUserId, Long medicationId, AsNeededDoseRequest request, OffsetDateTime now) {
        Medication medication = medicationRepository.findById(medicationId)
            .orElseThrow(() -> new BusinessException(ErrorCode.MEDICATION_NOT_FOUND));
        checkRecordable(medication, deviceUserId);

        OffsetDateTime takenAt = resolveTakenAt(medication, request.takenAt(), now);
        BigDecimal doseAmount = request.doseAmount() == null ? medication.getDoseAmount() : request.doseAmount();
        DoseRecord doseRecord = doseRecordRepository.save(
            DoseRecord.asNeeded(medication, doseAmount, takenAt, request.checkedVia(), now));
        log.info("필요할 때만 약 복용 기록: doseRecordId={}, checkedVia={}", doseRecord.getId(), request.checkedVia());

        return new AsNeededDoseResponse(doseRecord.getId(), countTakenToday(deviceUserId, medicationId, now));
    }

    private void checkRecordable(Medication medication, Long deviceUserId) {
        if (!medication.getDeviceUser().getId().equals(deviceUserId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
        if (medication.getDurationType() != DurationType.AS_NEEDED) {
            throw new BusinessException(ErrorCode.NOT_AS_NEEDED);
        }
        if (medication.getMedicationStatus() != MedicationStatus.ACTIVE) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    private OffsetDateTime resolveTakenAt(Medication medication, OffsetDateTime takenAt, OffsetDateTime now) {
        if (takenAt == null) {
            return now;
        }
        if (takenAt.isAfter(now) || toKstDate(takenAt).isBefore(medication.getStartDate())) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        return takenAt;
    }

    // 오늘 화면(TDY-01)과 같은 쿼리로 세어 두 화면의 횟수가 달라지지 않게 한다
    private int countTakenToday(Long deviceUserId, Long medicationId, OffsetDateTime now) {
        LocalDate today = toKstDate(now);
        return (int) doseRecordRepository
            .findTakenMedicationIdsWithoutSlot(deviceUserId, startOf(today), startOf(today.plusDays(1)))
            .stream()
            .filter(medicationId::equals)
            .count();
    }

    private static LocalDate toKstDate(OffsetDateTime time) {
        return time.atZoneSameInstant(ClockConfig.KST).toLocalDate();
    }

    private static OffsetDateTime startOf(LocalDate date) {
        return date.atStartOfDay(ClockConfig.KST).toOffsetDateTime();
    }

}
