package com.yoyak.alarm;

import java.time.OffsetDateTime;
import java.util.List;

public record SlotTakeResponse (
    int takenCount,
    int remainingCount,
    OffsetDateTime nextAlarmAt,
    boolean mealWarning,
    List<Long> alreadyRecordedIds
) {
}
