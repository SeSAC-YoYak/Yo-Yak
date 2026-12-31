package com.yoyak.alarm;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.record.CheckedVia;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseRecordRepository.DoseRecordKey;
import com.yoyak.record.DoseStatus;
import java.time.Clock;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// DOS-01 지난 기록을 먹었어요 ↔ 못 먹었어요로 정정한다 (정책정의서 3번, 12/9 결정)
@Slf4j
@Service
@RequiredArgsConstructor
public class DoseService {

    private static final int CORRECTABLE_DAYS = 1;

    private final DoseSlotRepository doseSlotRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final SlotService slotService;
    private final Clock clock;

    // checkedVia: 지난 미복용 카드는 PAST_CARD, 상담의 확인 카드(CHT-04)는 CHAT
    @Transactional
    public DoseCorrectResponse correct(Long deviceUserId, Long doseRecordId, DoseCorrectRequest request,
                                       CheckedVia checkedVia) {
        return correct(deviceUserId, doseRecordId, request, checkedVia, OffsetDateTime.now(clock));
    }

    @Transactional
    DoseCorrectResponse correct(Long deviceUserId, Long doseRecordId, DoseCorrectRequest request,
                                CheckedVia checkedVia, OffsetDateTime now) {
        DoseStatus result = request.result();
        if (result != DoseStatus.TAKEN && result != DoseStatus.NOT_TAKEN) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }

        DoseRecordKey key = doseRecordRepository.findKeyById(doseRecordId)
            .orElseThrow(() -> new BusinessException(ErrorCode.DOSE_NOT_FOUND));
        if (!key.getDeviceUserId().equals(deviceUserId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
        if (key.getDoseSlotId() == null) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }

        DoseSlot doseSlot = doseSlotRepository.findByIdForUpdate(key.getDoseSlotId())
            .orElseThrow(() -> new BusinessException(ErrorCode.DOSE_NOT_FOUND));
        DoseRecord doseRecord = doseRecordRepository.findById(doseRecordId)
            .orElseThrow(() -> new BusinessException(ErrorCode.DOSE_NOT_FOUND));

        checkCorrectable(doseSlot, doseRecord, result, now);
        if (result == DoseStatus.TAKEN) {
            doseRecord.correctToTaken(resolveTakenAt(doseSlot, request.takenAt(), now), checkedVia, now);
            slotService.finishIfAllTaken(doseSlot, now);
        } else {
            doseRecord.correctToNotTaken(checkedVia, now);
        }
        log.info("복용 기록 정정: doseRecordId={}, result={}", doseRecordId, result);

        return new DoseCorrectResponse(doseRecord.getId(), doseRecord.getDoseStatus(), doseRecord.getCheckedVia());
    }

    private void checkCorrectable(DoseSlot doseSlot, DoseRecord doseRecord, DoseStatus result, OffsetDateTime now) {
        LocalDate oldestDate = toKstDate(now).minusDays(CORRECTABLE_DAYS);
        if (doseSlot.getSlotDate().isBefore(oldestDate)) {
            throw new BusinessException(ErrorCode.CORRECTION_PERIOD_EXPIRED);
        }
        if (!doseRecord.isCorrectable()) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        if (doseRecord.getDoseStatus() == result) {
            throw new BusinessException(ErrorCode.ALREADY_RECORDED);
        }
    }

    private OffsetDateTime resolveTakenAt(DoseSlot doseSlot, OffsetDateTime takenAt, OffsetDateTime now) {
        if (takenAt == null) {
            return doseSlot.getScheduledAt().isAfter(now) ? now : doseSlot.getScheduledAt();
        }
        if (takenAt.isAfter(now) || toKstDate(takenAt).isBefore(doseSlot.getSlotDate())) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        return takenAt;
    }

    private static LocalDate toKstDate(OffsetDateTime time) {
        return time.atZoneSameInstant(ClockConfig.KST).toLocalDate();
    }
}
