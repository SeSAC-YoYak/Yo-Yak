package com.yoyak.alarm;

import java.time.OffsetDateTime;

public record AlarmStep(
    int step,
    OffsetDateTime deliverAt,
    OffsetDateTime nextAlarmAt
) {
}
