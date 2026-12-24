package com.yoyak.alarm;

import com.yoyak.medication.SlotType;
import java.time.OffsetDateTime;
import java.util.List;

// ALM-01 응답
public record PendingAlarmsResponse(
    List<PendingAlarm> alarms,
    int pollIntervalSeconds
) {
    public record PendingAlarm(
        Long alarmId,
        AlarmType alarmType,
        Long slotId,
        SlotType slotType,
        OffsetDateTime scheduledAt,
        Integer alarmStep,
        boolean canSnooze,
        OffsetDateTime nextAlarmAt,
        boolean guardianNotified,
        int uncheckedCount,
        String senderName,
        String patientName
    ) {
    }
}
