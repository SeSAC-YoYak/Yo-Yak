package com.yoyak.record;

public record AsNeededDoseResponse (
    Long doseRecordId,
    int takenTodayCount
) {
}
