package com.yoyak.chat.dto;

import com.yoyak.chat.domain.ChatRole;
import com.yoyak.chat.domain.ChatTopic;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import com.yoyak.record.DoseStatus;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

// CHT-06 요청 payload. ai/app/schemas/chat.py ChatRequest와 필드 이름이 같아야 한다
// context.lastAction은 확인 카드를 붙일 때 추가한다
public record AiChatRequest(
    Long sessionId,
    ChatTopic topic,
    String content,
    List<History> history,
    Context context
) {

    public record History(ChatRole role, String content) {
    }

    public record Context(
        OffsetDateTime now,
        Profile profile,
        List<MedicationContext> medications,
        List<DoseContext> todayDoses,
        List<DoseContext> yesterdayDoses
    ) {
    }

    public record Profile(
        LocalDate birthDate,
        Boolean isPregnant,
        Boolean isLactating,
        List<String> diseaseCodes,
        List<DrugAllergy> drugAllergies,
        List<String> foodAllergenCodes
    ) {
    }

    public record DrugAllergy(String inputName, String ingredientCode, String atcCode) {
    }

    public record MedicationContext(
        Long medicationId,
        String itemSeq,
        String reportNo,
        String displayName,
        MedicationType medicationType,
        String prescriptionName,
        BigDecimal doseAmount,
        String doseUnit,
        Integer dailyFrequency,
        DurationType durationType,
        List<ScheduleContext> schedules
    ) {
    }

    public record ScheduleContext(TimingType timingType, SlotType slotType, Integer offsetMinutes) {
    }

    public record DoseContext(
        Long doseRecordId,
        Long medicationId,
        Long slotId,
        SlotType slotType,
        DoseStatus doseStatus,
        OffsetDateTime takenAt,
        BigDecimal doseAmount,
        String doseUnit,
        OffsetDateTime scheduledAt
    ) {
    }
}
