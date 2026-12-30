package com.yoyak.alarm;

import com.yoyak.config.ClockConfig;
import com.yoyak.medication.DoseTimeCalculator;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.TimingType;
import com.yoyak.record.DoseRecord;
import java.time.LocalTime;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

// 회차 안의 약이 식후·식전·취침 전 중 무엇인지 찾는다 (SLT-01·02, TDY-01)
@Component
@RequiredArgsConstructor
public class TimingTypeResolver {

    private final MedicationScheduleRepository medicationScheduleRepository;
    private final DoseTimeCalculator doseTimeCalculator;

    // 약 ID → 그 약의 복용 일정. 약마다 따로 조회하지 않게 한 번에 읽는다
    public Map<Long, List<MedicationSchedule>> findSchedules(List<DoseRecord> doseRecords) {
        List<Long> medicationIds = doseRecords.stream()
            .map(doseRecord -> doseRecord.getMedication().getId())
            .distinct()
            .toList();
        if (medicationIds.isEmpty()) {
            return Map.of();
        }
        return medicationScheduleRepository.findAllByMedicationIdIn(medicationIds).stream()
            .collect(Collectors.groupingBy(schedule -> schedule.getMedication().getId()));
    }

    // 시각이 같으면 시간대가 달라도 한 회차로 합쳐진다 (예: 저녁 식후 30분 = 취침 전).
    // 그래서 시각이 같은 일정을 먼저 찾고, 식사 시간을 바꿔 시각이 달라졌으면 시간대로 찾는다
    public TimingType resolve(DoseSlot doseSlot, List<MedicationSchedule> schedules) {
        LocalTime slotTime = doseSlot.getScheduledAt().atZoneSameInstant(ClockConfig.KST).toLocalTime();
        return schedules.stream()
            .filter(schedule -> alarmTime(doseSlot, schedule).equals(slotTime))
            .findFirst()
            .or(() -> schedules.stream()
                .filter(schedule -> schedule.getSlotType() == doseSlot.getSlotType())
                .findFirst())
            .orElseGet(schedules::getFirst)
            .getTimingType();
    }

    private LocalTime alarmTime(DoseSlot doseSlot, MedicationSchedule schedule) {
        return doseTimeCalculator.alarmTime(doseSlot.getDeviceUser(), schedule.getTimingType(),
            schedule.getSlotType(), schedule.getOffsetMinutes());
    }
}
