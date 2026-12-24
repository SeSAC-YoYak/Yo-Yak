package com.yoyak.alarm;

import com.yoyak.config.AppProperties;
import org.springframework.stereotype.Component;

import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

@Component
public class AlarmStepPolicy {

    private final List<Integer> stepOffsetMinutes;
    private final int missedOffsetMinutes;
    // 정책정의서 9번: 보호자 알림 시각 = 첫 알림 + 30분
    private final int guardianNotifyMinutes;

    public AlarmStepPolicy(AppProperties properties) {
        AppProperties.Alarm alarm = properties.alarm();
        List<Integer> offsets = new ArrayList<>();
        offsets.add(0);
        offsets.addAll(alarm.reminderMinutes());

        if(offsets.size() != DoseSlot.LAST_ALARM_STEP) {
            throw new IllegalStateException("app.alarm.reminder-minutes는 3개여야 합니다: " + alarm.reminderMinutes());
        }

        // 스케줄러는 단계 시각에만 회차를 처리한다. 보호자 알림 시각이 단계 시각이 아니면 늦게 나가므로 켜질 때 막는다
        if (!offsets.contains(alarm.guardianNotifyMinutes())) {
            throw new IllegalStateException("app.alarm.guardian-notify-minutes는 알림 단계 시각 중 하나여야 합니다: "
                + alarm.guardianNotifyMinutes());
        }

        this.stepOffsetMinutes = List.copyOf(offsets);
        this.missedOffsetMinutes = offsets.get(DoseSlot.LAST_ALARM_STEP -1) + alarm.missedAfterLastMinutes();
        this.guardianNotifyMinutes = alarm.guardianNotifyMinutes();
    }

    public Optional<AlarmStep> dueStep(OffsetDateTime scheduledAt, int currentStep, OffsetDateTime now) {
        int dueStep = 0;
        for(int step=1; step<=DoseSlot.LAST_ALARM_STEP; step++) {
            if(!stepTime(scheduledAt, step).isAfter(now)) {
                dueStep = step;
            }
        }
        if(dueStep <= currentStep) {
            return Optional.empty();
        }
        return Optional.of(new AlarmStep(dueStep, stepTime(scheduledAt, dueStep), nextAlarmAt(scheduledAt, dueStep)));
    }

    // 보호자 미확인 알림 시각 (13:00 → 13:30)
    public OffsetDateTime guardianNotifyAt(OffsetDateTime scheduledAt) {
        return scheduledAt.plusMinutes(guardianNotifyMinutes);
    }

    public OffsetDateTime missedAt(OffsetDateTime scheduledAt) {
        return scheduledAt.plusMinutes(missedOffsetMinutes);
    }

    private OffsetDateTime stepTime(OffsetDateTime scheduledAt, int step) {
        return scheduledAt.plusMinutes(stepOffsetMinutes.get(step - 1));
    }

    private OffsetDateTime nextAlarmAt(OffsetDateTime scheduledAt, int step) {
        if(step == DoseSlot.LAST_ALARM_STEP) {
            return missedAt(scheduledAt);
        }
        return stepTime(scheduledAt, step + 1);
    }
}
