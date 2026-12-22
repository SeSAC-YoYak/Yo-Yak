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

    public AlarmStepPolicy(AppProperties properties) {
        AppProperties.Alarm alarm = properties.alarm();
        List<Integer> offsets = new ArrayList<>();
        offsets.add(0);
        offsets.addAll(alarm.reminderMinutes());

        if(offsets.size() != DoseSlot.LAST_ALARM_STEP) {
            throw new IllegalStateException("app.alarm.reminder-minutes는 3개여야 합니다: " + alarm.reminderMinutes());
        }

        this.stepOffsetMinutes = List.copyOf(offsets);
        this.missedOffsetMinutes = offsets.get(DoseSlot.LAST_ALARM_STEP -1) + alarm.missedAfterLastMinutes();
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
