package com.yoyak.medication;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

// 약 카드의 복용법 문구. 예: "1회 1정 · 하루 3번 · 아침·점심·저녁 식후 30분"
// 복용 시점 문구는 화면 frontend/lib/meds/medsFormat.js의 formatTimings와 같은 규칙이다
final class DoseText {

    private static final Map<SlotType, String> SLOT_LABELS = Map.of(
        SlotType.BREAKFAST, "아침",
        SlotType.LUNCH, "점심",
        SlotType.DINNER, "저녁",
        SlotType.BEDTIME, "취침 전");

    private DoseText() {
    }

    static String of(Medication medication, List<MedicationSchedule> schedules) {
        String perDose = "1회 " + medication.getDoseAmount().stripTrailingZeros().toPlainString()
            + medication.getDoseUnit();
        if (medication.getDurationType() == DurationType.AS_NEEDED) {
            return perDose + " · 필요할 때";
        }
        List<String> parts = new ArrayList<>();
        parts.add(perDose);
        if (medication.getDailyFrequency() != null) {
            parts.add("하루 " + medication.getDailyFrequency() + "번");
        }
        String timings = timings(schedules);
        if (!timings.isEmpty()) {
            parts.add(timings);
        }
        return String.join(" · ", parts);
    }

    // "아침·저녁 식후 30분 · 취침 30분 전". 같은 복용 시점·시간끼리 끼니를 묶는다
    static String timings(List<MedicationSchedule> schedules) {
        Map<String, List<MedicationSchedule>> groups = schedules.stream()
            .sorted(Comparator.comparing(MedicationSchedule::getSlotType))
            .collect(Collectors.groupingBy(
                schedule -> schedule.getTimingType() + "-" + schedule.getOffsetMinutes(),
                LinkedHashMap::new,
                Collectors.toList()));
        return groups.values().stream()
            .map(DoseText::groupText)
            .collect(Collectors.joining(" · "));
    }

    private static String groupText(List<MedicationSchedule> group) {
        MedicationSchedule first = group.getFirst();
        String label = timingLabel(first.getTimingType(), first.getOffsetMinutes());
        if (first.getTimingType() == TimingType.BEDTIME) {
            return label;
        }
        String slots = group.stream()
            .map(schedule -> SLOT_LABELS.get(schedule.getSlotType()))
            .collect(Collectors.joining("·"));
        return slots + " " + label;
    }

    // "식후 30분" / "식후 바로" / "식전 30분" / "식사 직전" / "취침 30분 전" / "취침 직전"
    static String timingLabel(TimingType timingType, int offsetMinutes) {
        String offset = offsetMinutes % 60 == 0 ? offsetMinutes / 60 + "시간" : offsetMinutes + "분";
        return switch (timingType) {
            case BEDTIME -> offsetMinutes == 0 ? "취침 직전" : "취침 " + offset + " 전";
            case BEFORE_MEAL -> offsetMinutes == 0 ? "식사 직전" : "식전 " + offset;
            case AFTER_MEAL -> offsetMinutes == 0 ? "식후 바로" : "식후 " + offset;
        };
    }
}
