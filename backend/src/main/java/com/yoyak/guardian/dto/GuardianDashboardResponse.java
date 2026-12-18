package com.yoyak.guardian.dto;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

// GDN-06 ○○ 님 복약 현황
public record GuardianDashboardResponse(
    Patient patient,
    StatusCard statusCard,
    WeeklyAdherence weeklyAdherence,
    Health health,
    List<Medication> medications
) {

    public record Patient(Long patientId, String name, String phone) {
    }

    public record StatusCard(
        String status,
        Long slotId,
        String slotType,
        OffsetDateTime scheduledAt,
        Integer alarmStep,
        List<String> uncheckedMedications,
        String message,
        boolean canNudge,
        OffsetDateTime lastNudgedAt
    ) {
    }

    public record WeeklyAdherence(
        LocalDate weekStart,
        LocalDate weekEnd,
        Double rate,
        int taken,
        int total,
        List<Day> days
    ) {
    }

    public record Day(
        LocalDate date,
        String dayOfWeek,
        int taken,
        int elapsed,
        int scheduled,
        boolean hasMissed,
        boolean isToday,
        boolean isFuture
    ) {
    }

    public record Health(
        List<String> drugAllergies,
        List<String> foodAllergies,
        List<String> diseases,
        List<Surgery> surgeries
    ) {
    }

    public record Surgery(String surgeryName, LocalDate surgeryDate) {
    }

    public record Medication(
        Long medicationId,
        String displayName,
        String medicationType,
        String prescriptionName,
        String doseText,
        boolean isRegisteredByGuardian
    ) {
    }
}
