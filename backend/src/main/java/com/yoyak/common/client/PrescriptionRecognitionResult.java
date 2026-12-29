package com.yoyak.common.client;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;

// REG-09 응답. 못 읽은 값은 null 그대로 둔다
public record PrescriptionRecognitionResult(
    LocalDate dispensedDate,
    List<Item> medications
) {
    public record Item(
        String tempId,
        String recognizedName,
        String nameStatus,
        String itemSeq,
        String itemName,
        List<Candidate> candidates,
        BigDecimal doseAmount,
        String doseUnit,
        Integer dailyFrequency,
        Integer totalDays,
        List<Timing> timings
    ) {
    }

    public record Candidate(String itemSeq, String itemName, double similarity) {
    }

    public record Timing(String timingType, String slotType, Integer offsetMinutes) {
    }
}
