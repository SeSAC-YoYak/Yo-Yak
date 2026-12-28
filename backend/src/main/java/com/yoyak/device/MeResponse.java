package com.yoyak.device;

import com.fasterxml.jackson.annotation.JsonFormat;
import java.time.LocalDate;
import java.time.LocalTime;

public record MeResponse (
    String name,
    LocalDate birthDate,
    String phone,
    Integer onboardingStep,
    boolean isOnboarded,
    boolean alarmEnabled,
    MealTimes mealTimes
) {

    public record MealTimes(
        @JsonFormat(pattern = "HH:mm") LocalTime breakfastTime,
        @JsonFormat(pattern = "HH:mm") LocalTime lunchTime,
        @JsonFormat(pattern = "HH:mm") LocalTime dinnerTime,
        @JsonFormat(pattern = "HH:mm") LocalTime bedTime
        ) {
    }

    public static MeResponse from(DeviceUser deviceUser) {
        MealTimes mealTimes = deviceUser.getBreakfastTime() == null ? null : new MealTimes(
            deviceUser.getBreakfastTime(), deviceUser.getLunchTime(),
            deviceUser.getDinnerTime(), deviceUser.getBedTime());

        return new MeResponse(
            deviceUser.getName(),
            deviceUser.getBirthDate(),
            deviceUser.getPhone(),
            deviceUser.getOnboardingStep(),
            deviceUser.getOnboardedAt() != null,
            deviceUser.isAlarmEnabled(),
            mealTimes);

    }

}
