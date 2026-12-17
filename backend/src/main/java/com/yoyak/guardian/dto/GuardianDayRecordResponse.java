package com.yoyak.guardian.dto;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

// GDN-08 복약자 날짜별 약 복용 상세
public record GuardianDayRecordResponse(
    Patient patient,
    LocalDate date,
    String dayOfWeek,
    boolean isToday,
    boolean isFuture,
    Summary summary,
    LocalDate prevDate,
    LocalDate nextDate,
    List<Slot> slots
) {

    public record Patient(Long patientId, String name) {
    }

    public record Summary(int taken, int elapsed, int scheduled, int remaining) {
    }

    public record Slot(
        String slotType,
        OffsetDateTime scheduledAt,
        List<String> medications,
        String status,
        OffsetDateTime takenAt,
        String recordedVia,
        boolean takenAfterMissed
    ) {
    }
}
