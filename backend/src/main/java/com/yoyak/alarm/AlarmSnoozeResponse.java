package com.yoyak.alarm;

import java.time.OffsetDateTime;

public record AlarmSnoozeResponse(
    Long alarmId,
    OffsetDateTime nextAlarmAt,
    int nextAlarmStep
) {
}
