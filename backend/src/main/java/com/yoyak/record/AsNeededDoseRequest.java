package com.yoyak.record;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

import java.math.BigDecimal;
import java.time.OffsetDateTime;

public record AsNeededDoseRequest (
    OffsetDateTime takenAt,
    @Positive
    @Digits(integer = 4, fraction = 2)
    BigDecimal doseAmount,
    @NotNull
    CheckedVia checkedVia
) {
    // 화면에서는 약 서랍과 오늘 화면만 이 API를 부른다
    @AssertTrue
    public boolean isCheckedViaAllowed() {
        return checkedVia == null || checkedVia == CheckedVia.DRAWER || checkedVia == CheckedVia.TODAY;
    }
}
