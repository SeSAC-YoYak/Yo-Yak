package com.yoyak.alarm;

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

// ALM-03 재알림: 처리할 시각이 된 회차 하나를 단계표대로 처리한다
@Service
@RequiredArgsConstructor
public class AlarmReminderService {

    // 정책정의서 3번: 알림 대상은 처방약과 일반의약품. 영양제는 알리지 않는다
    private static final Set<MedicationType> ALARM_TARGET_TYPES =
        EnumSet.of(MedicationType.PRESCRIPTION, MedicationType.OTC);

    private final DoseSlotRepository doseSlotRepository;
    private final DoseRecordRepository doseRecordRepository;
    private final AlarmRepository alarmRepository;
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

        // 중단(STOPPED)·기간 종료(COMPLETED) 약은 남은 알림에서 빠진다 (ALM-03)
        List<DoseRecord> targets = doseRecordRepository.findAlarmTargets(
            doseSlotId, ALARM_TARGET_TYPES, MedicationStatus.ACTIVE);
        List<DoseRecord> untaken = targets.stream()
            .filter(doseRecord -> doseRecord.getDoseStatus() != DoseStatus.TAKEN)
            .toList();
        if (untaken.isEmpty()) {
            doseSlot.stopAlarm();
            return;
        }

        Optional<AlarmStep> dueStep = alarmStepPolicy.dueStep(doseSlot.getScheduledAt(), doseSlot.getAlarmStep(), now);
        if (dueStep.isEmpty()) {
            return;
        }
        AlarmStep alarmStep = dueStep.get();

        boolean isPastMissedTime = !now.isBefore(alarmStepPolicy.missedAt(doseSlot.getScheduledAt()));

        // 정책정의서 3번 (12/11): 알림을 끄면 알림만 멈추고 단계·상태는 켰을 때와 같이 진행한다
        if (doseSlot.getDeviceUser().isAlarmEnabled() && !isPastMissedTime) {
            alarmRepository.save(Alarm.dose(doseSlot, alarmStep.step(), alarmStep.deliverAt()));
        }
        untaken.forEach(DoseRecord::startReminding);
        doseSlot.advanceTo(alarmStep.step(), alarmStep.nextAlarmAt());
    }

    // 다른 실행이 이미 처리했으면 next_alarm_at이 바뀌어 있다
    private boolean isDue(DoseSlot doseSlot, OffsetDateTime now) {
        return doseSlot.getNextAlarmAt() != null && !doseSlot.getNextAlarmAt().isAfter(now);
    }
}
