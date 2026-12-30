package com.yoyak.alarm;

import com.yoyak.device.DeviceUserRepository;
import com.yoyak.guardian.repository.GuardianLinkRepository;
import com.yoyak.medication.MedicationStatus;
import com.yoyak.medication.MedicationType;
import com.yoyak.record.DoseRecord;
import com.yoyak.record.DoseRecordRepository;
import com.yoyak.record.DoseStatus;
import java.time.Clock;
import java.time.OffsetDateTime;
import java.util.EnumSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import com.yoyak.device.DeviceUser;
import com.yoyak.guardian.domain.GuardianLink;
import com.yoyak.guardian.domain.GuardianLinkStatus;

// ALM-03 재알림: 처리할 시각이 된 회차 하나를 단계표대로 처리한다
@Service
@RequiredArgsConstructor
public class AlarmReminderService {

    // 정책정의서 3번: 알림 대상은 처방약과 일반의약품. 영양제는 알리지 않는다
    static final Set<MedicationType> ALARM_TARGET_TYPES =
        EnumSet.of(MedicationType.PRESCRIPTION, MedicationType.OTC);

    static final Set<MedicationStatus> ALARM_TARGET_STATUSES =
        EnumSet.of(MedicationStatus.ACTIVE, MedicationStatus.COMPLETED);

    private final DoseSlotRepository doseSlotRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final AlarmRepository alarmRepository;
    private final GuardianLinkRepository guardianLinkRepository;
    private final DeviceUserRepository deviceUserRepository;
    private final AlarmStepPolicy alarmStepPolicy;
    private final Clock clock;

    // 회차 하나 = 트랜잭션 하나. 알림 저장, 기록 상태, 회차 단계·시각이 함께 저장되거나 함께 취소된다
    @Transactional
    public void process(Long doseSlotId) {
        DoseSlot doseSlot = doseSlotRepository.findByIdForUpdate(doseSlotId).orElse(null);
        OffsetDateTime now = OffsetDateTime.now(clock);
        if (doseSlot == null || !isDue(doseSlot, now)) {
            return;
        }

        // 중단(STOPPED)된 약은 남은 알림에서 빠진다.
        List<DoseRecord> targets = doseRecordRepository.findAlarmTargets(
            doseSlotId, ALARM_TARGET_TYPES, ALARM_TARGET_STATUSES);
        List<DoseRecord> untaken = targets.stream()
            .filter(doseRecord -> doseRecord.getDoseStatus() != DoseStatus.TAKEN)
            .toList();
        if (untaken.isEmpty()) {
            doseSlot.stopAlarm();
            return;
        }

        if(doseSlot.getAlarmStep() == DoseSlot.LAST_ALARM_STEP) {
            processMissed(doseSlot, untaken, now);
            return;
        }

        Optional<AlarmStep> dueStep = alarmStepPolicy.dueStep(doseSlot.getScheduledAt(), doseSlot.getAlarmStep(), now);
        if (dueStep.isEmpty()) {
            return;
        }
        AlarmStep alarmStep = dueStep.get();

        boolean isPastMissedTime = !now.isBefore(alarmStepPolicy.missedAt(doseSlot.getScheduledAt()));
        boolean isAlarmEnabled =doseSlot.getDeviceUser().isAlarmEnabled();

        // 정책정의서 3번 (12/11): 알림을 끄면 알림만 멈추고 단계·상태는 켰을 때와 같이 진행한다
        // 늦게 만들어진 회차는 만들어지기 전에 지난 단계만 알림 없이 넘기고, 남은 단계는 알린다 (이슈 #95)
        if (isAlarmEnabled && !isPastMissedTime && !doseSlot.isCreatedAfter(alarmStep.deliverAt())) {
            alarmRepository.save(Alarm.dose(doseSlot, alarmStep.step(), alarmStep.deliverAt()));
        }

        OffsetDateTime guardianNotifyAt = alarmStepPolicy.guardianNotifyAt(doseSlot.getScheduledAt());

        if(!doseSlot.isGuardianNotified() && !now.isBefore(guardianNotifyAt)
            && !isPastMissedTime && !doseSlot.isCreatedAfter(guardianNotifyAt)) {
            findGuardianLink(doseSlot).ifPresent(guardianLink -> {
                if(isAlarmEnabled) {
                    alarmRepository.save(Alarm.guardianUnchecked(
                        doseSlot, guardianOf(guardianLink), guardianLink, guardianNotifyAt));
                }
                doseSlot.markGuardianNotified(now);
            });
        }

        untaken.forEach(DoseRecord::startReminding);
        doseSlot.advanceTo(alarmStep.step(), alarmStep.nextAlarmAt());
    }

    private void processMissed(DoseSlot doseSlot, List<DoseRecord> untaken, OffsetDateTime now) {
        untaken.forEach(doseRecord -> {
            doseRecord.startReminding();
            doseRecord.markMissed();
        });

        // 복약자에게 복용 알림을 한 번도 보내지 못한 회차는 보호자에게도 알리지 않는다 (이슈 #95)
        if(doseSlot.getDeviceUser().isAlarmEnabled()
            && alarmRepository.existsByDoseSlotIdAndAlarmType(doseSlot.getId(), AlarmType.DOSE)) {
            OffsetDateTime missedAt = alarmStepPolicy.missedAt(doseSlot.getScheduledAt());
            findGuardianLink(doseSlot).ifPresent(guardianLink -> alarmRepository.save(
                Alarm.guardianMissed(doseSlot, guardianOf(guardianLink), guardianLink, missedAt)));
        }
        doseSlot.markMissedProcessed(now);

    }

    // 다른 실행이 이미 처리했으면 next_alarm_at이 바뀌어 있다
    private boolean isDue(DoseSlot doseSlot, OffsetDateTime now) {
        return doseSlot.getNextAlarmAt() != null && !doseSlot.getNextAlarmAt().isAfter(now);
    }

    private Optional<GuardianLink> findGuardianLink(DoseSlot doseSlot) {
        return guardianLinkRepository.findByPatientIdAndLinkStatus(
            doseSlot.getDeviceUser().getId(), GuardianLinkStatus.CONNECTED);
    }

    private DeviceUser guardianOf(GuardianLink guardianLink) {
        return deviceUserRepository.getReferenceById(guardianLink.getGuardianId());
    }
}
