package com.yoyak.common.client;

import java.math.BigDecimal;

public record DosageLimitResult(Range applied) {

    public record Range(
        BigDecimal doseMin,
        BigDecimal doseMax,
        String doseUnit,
        int freqMin,
        int freqMax,
        BigDecimal dailyMax,
        String dailyMaxUnit
    ) {

    }
}
