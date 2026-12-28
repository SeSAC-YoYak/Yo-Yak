package com.yoyak.guardian.service;

import com.yoyak.alarm.Alarm;
import com.yoyak.alarm.AlarmRepository;
import com.yoyak.alarm.DoseSlot;
import com.yoyak.alarm.DoseSlotRepository;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.domain.GuardianLinkStatus;
import com.yoyak.guardian.dto.GuardianNudgeResponse;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.guardian.repository.GuardianRecordReader;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import java.time.Clock;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.EnumSet;
import java.util.List;
import java.util.Set;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// GDN-07 알림 한 번 더: 보호자가 누르면 복약자에게 NUDGE 알림을 만들어 ALM-01 폴링에서 전체 화면 알림으로 뜨게 한다
@Slf4j
@Service
@RequiredArgsConstructor
public class GuardianNudgeService {

    // 정책정의서 3번: 알림 대상은 처방약과 일반의약품 (영양제 제외). 중단(STOPPED)된 약은 빠진다 (AlarmReminderService와 같은 기준)
    private static final Set<MedicationType> ALARM_TARGET_TYPES =
        EnumSet.of(MedicationType.PRESCRIPTION, MedicationType.OTC);
    private static final Set<MedicationStatus> ALARM_TARGET_STATUSES =
        EnumSet.of(MedicationStatus.ACTIVE, MedicationStatus.COMPLETED);
    // GDN-07: 같은 회차에 1분 안에 다시 보내면 429 (명세 '확인 필요', 프론트 mock과 같게)
    private static final Duration NUDGE_INTERVAL = Duration.ofMinutes(1);

    private final GuardianLinkRepository guardianLinkRepository;
    private final DoseSlotRepository doseSlotRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final AlarmRepository alarmRepository;
    private final DeviceUserRepository deviceUserRepository;
    private final GuardianRecordReader guardianRecordReader;
    private final Clock clock;

    public record NudgeResult(GuardianNudgeResponse response, String patientName) {
    }

    @Transactional
    public NudgeResult nudge(Long guardianId, Long slotId) {
        GuardianLink link = guardianLinkRepository.findByGuardianIdAndLinkStatus(guardianId, GuardianLinkStatus.CONNECTED)
            .orElseThrow(() -> new BusinessException(ErrorCode.GUARDIAN_NOT_CONNECTED));

        // 회차를 잠가서 동시에 두 번 눌러도 1분 제한이 지켜지게 한다
        DoseSlot slot = doseSlotRepository.findByIdForUpdate(slotId)
            .orElseThrow(() -> new BusinessException(ErrorCode.SLOT_NOT_FOUND));
        if (!slot.getDeviceUser().getId().equals(link.getPatientId())) {
            throw new BusinessException(ErrorCode.GUARDIAN_NOT_CONNECTED);
        }

        List<DoseRecord> targets = doseRecordRepository.findAlarmTargets(
            slotId, ALARM_TARGET_TYPES, ALARM_TARGET_STATUSES);
        // 알림 대상 약이 없는 회차(영양제만)는 보호자 화면에 나오지 않는다
        if (targets.isEmpty()) {
            throw new BusinessException(ErrorCode.SLOT_NOT_FOUND);
        }
        if (targets.stream().allMatch(record -> record.getDoseStatus() == DoseStatus.TAKEN)) {
            throw new BusinessException(ErrorCode.ALREADY_TAKEN);
        }
        // 알림을 끈 복약자에게는 ALM-01이 알림을 돌려주지 않아, 만들어도 뜨지 않는다 (정책정의서 3번 알림 끄기)
        if (!slot.getDeviceUser().isAlarmEnabled()) {
            throw new BusinessException(ErrorCode.PATIENT_ALARM_DISABLED);
        }

        OffsetDateTime now = OffsetDateTime.now(clock);
        boolean isTooFrequent = guardianRecordReader.findLastNudgedAt(slotId)
            .map(lastNudgedAt -> now.isBefore(lastNudgedAt.plus(NUDGE_INTERVAL)))
            .orElse(false);
        if (isTooFrequent) {
            throw new BusinessException(ErrorCode.NUDGE_TOO_FREQUENT);
        }

        Alarm alarm = alarmRepository.save(
            Alarm.nudge(slot, deviceUserRepository.getReferenceById(guardianId), link, now));
        log.info("알림 한 번 더 생성: alarmId={}, doseSlotId={}, guardianLinkId={}", alarm.getId(), slotId, link.getId());

        return new NudgeResult(
            new GuardianNudgeResponse(alarm.getId(), alarm.getDeliverAt()),
            slot.getDeviceUser().getName());
    }
}
