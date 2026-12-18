package com.yoyak.device;

import com.fasterxml.jackson.annotation.JsonFormat;
import jakarta.validation.constraints.NotNull;

import java.time.LocalTime;

public record MealTimesRequest (

    @NotNull
    @JsonFormat(pattern = "HH:mm")
    LocalTime breakfastTime,
    @NotNull
    @JsonFormat(pattern = "HH:mm")
    LocalTime lunchTime,
    @NotNull
    @JsonFormat(pattern = "HH:mm")
    LocalTime dinnerTime,
    @NotNull
    @JsonFormat(pattern = "HH:mm")
    LocalTime bedTime
) {
}
