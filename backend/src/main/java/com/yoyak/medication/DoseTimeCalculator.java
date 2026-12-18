package com.yoyak.medication;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUser;

import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.util.Comparator;
import java.util.EnumSet;
import java.util.List;
import java.util.Set;

import org.springframework.stereotype.Component;


@Component
public class DoseTimeCalculator {

    private static final Set<Integer> ALLOWED_OFFSET_MINUTES = Set.of(0, 30, 60);

    private static final int MIN_CUSTOM_DAYS = 1;
    private static final int MAX_CUSTOM_DAYS = 90;

    public void validate(List<ScheduleRequest> schedules,
                         DurationType durationType,
                         Integer customDays,
                         SlotType firstDoseSlot) {

        if (durationType == DurationType.AS_NEEDED) {
            if (!schedules.isEmpty() || firstDoseSlot != null) {
                throw invalidInput();
            }
            return;
        }
        if (schedules.isEmpty()) {
            throw invalidInput();
        }

        Set<SlotType> slotTypes = EnumSet.noneOf(SlotType.class);
        for (ScheduleRequest schedule : schedules) {
            if (!ALLOWED_OFFSET_MINUTES.contains(schedule.offsetMinutes())) {
                throw invalidInput();
            }

            boolean isBedtimeTiming = schedule.timingType() == TimingType.BEDTIME;
            boolean isBedtimeSlot = schedule.slotType() == SlotType.BEDTIME;

            if (isBedtimeTiming != isBedtimeSlot) {
                throw invalidInput();
            }
            if (!slotTypes.add(schedule.slotType())) {
                throw invalidInput();
            }

        }

        if (firstDoseSlot != null && !slotTypes.contains(firstDoseSlot)) {
            throw invalidInput();
        }
        if (durationType == DurationType.CUSTOM
            && (customDays == null || customDays < MIN_CUSTOM_DAYS || customDays > MAX_CUSTOM_DAYS)) {
            throw invalidInput();
        }

    }

    public LocalDate endDate(DurationType durationType, LocalDate startDate, Integer customDays) {
        return switch (durationType) {
            case TODAY -> startDate;
            case THREE_DAYS -> startDate.plusDays(2);
            case CUSTOM -> startDate.plusDays(customDays - 1);
            case CONTINUOUS, AS_NEEDED -> null;
        };
    }

    public List<AlarmTime> alarmTimes(DeviceUser deviceUser, List<ScheduleRequest> schedules) {
        return schedules.stream()
            .map(schedule -> new AlarmTime(schedule.slotType(),
                alarmTime(deviceUser, schedule.timingType(), schedule.slotType(), schedule.offsetMinutes())))
            .sorted(Comparator.comparing(AlarmTime::alarmTime))
            .toList();
    }

    public LocalTime alarmTime(DeviceUser deviceUser, TimingType timingType, SlotType slotType, int offsetMinutes) {
        LocalTime baseTime = baseTime(deviceUser, slotType);
        return timingType == TimingType.AFTER_MEAL
            ? baseTime.plusMinutes(offsetMinutes)
            : baseTime.minusMinutes(offsetMinutes);
    }

    // 오늘 만들 시간대: 첫 복용 시점 이전·이미 지난 시간대는 뺀다.
    // 첫 복용 시점이 지났으면 오늘 남은 다음 시간대부터
    public List<AlarmTime> todayAlarmTimes(DeviceUser deviceUser, List<ScheduleRequest> schedules,
                                           SlotType firstDoseSlot, LocalTime now) {
        List<AlarmTime> alarmTimes = alarmTimes(deviceUser, schedules);
        LocalTime firstDoseTime = alarmTimes.stream()
            .filter(alarmTime -> alarmTime.slotType() == firstDoseSlot)
            .map(AlarmTime::alarmTime)
            .findFirst()
            .orElse(LocalTime.MIN); // 첫 복용 시점이 없으면 아무것도 안 뺌

        return alarmTimes.stream()
            .filter(alarmTime -> !alarmTime.alarmTime().isBefore(firstDoseTime))
            .filter(alarmTime -> alarmTime.alarmTime().isAfter(now))
            .toList();
    }

    // 첫 알림 일시. 오늘 남은 게 없으면 내일 첫 시간대, 기간이 오늘로 끝나거나 시간대가 없으면 null
    public OffsetDateTime firstAlarmAt(DeviceUser deviceUser, List<ScheduleRequest> schedules,
                                       SlotType firstDoseSlot, LocalDate startDate, LocalDate endDate,
                                       LocalTime now) {
        List<AlarmTime> todayAlarmTimes = todayAlarmTimes(deviceUser, schedules, firstDoseSlot, now);
        if (!todayAlarmTimes.isEmpty()) {
            return toKst(startDate, todayAlarmTimes.getFirst().alarmTime());
        }

        LocalDate tomorrow = startDate.plusDays(1);
        List<AlarmTime> alarmTimes = alarmTimes(deviceUser, schedules);
        if (alarmTimes.isEmpty() || (endDate != null && tomorrow.isAfter(endDate))) {
            return null;
        }
        return toKst(tomorrow, alarmTimes.getFirst().alarmTime());
    }

    // 시간대에 맞는 식사·취침 시간. 없으면 온보딩 2단계를 안 한 것 → 409
    private LocalTime baseTime(DeviceUser deviceUser, SlotType slotType) {
        LocalTime baseTime = switch (slotType) {
            case BREAKFAST -> deviceUser.getBreakfastTime();
            case LUNCH -> deviceUser.getLunchTime();
            case DINNER -> deviceUser.getDinnerTime();
            case BEDTIME -> deviceUser.getBedTime();
        };
        if (baseTime == null) {
            throw new BusinessException(ErrorCode.ONBOARDING_STEP_INVALID);
        }
        return baseTime;
    }

    // 날짜 + 시각에 +09:00을 붙인다
    private OffsetDateTime toKst(LocalDate date, LocalTime time) {
        return date.atTime(time).atZone(ClockConfig.KST).toOffsetDateTime();
    }

    private BusinessException invalidInput() {
        return new BusinessException(ErrorCode.INVALID_INPUT);
    }


}
