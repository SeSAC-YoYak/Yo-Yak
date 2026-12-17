package com.yoyak.medication;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

public record MedicationPreviewResponse(
    List<AlarmTime> alarmTimes,
    OffsetDateTime firstAlarmAt,
    LocalDate startDate,
    LocalDate endDate
) {
}
