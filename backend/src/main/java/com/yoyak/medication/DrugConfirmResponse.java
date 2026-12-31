package com.yoyak.medication;

import com.yoyak.common.client.DosageLimitResult;
import com.yoyak.common.client.DrugInfoResult;

import java.util.List;

public record DrugConfirmResponse(
    String itemSeq,
    String itemName,
    String etcOtc,
    List<DrugInfoResult.Ingredient> ingredients,
    String usageText,
    String usageSourceName,
    // null이면 허가 용법을 확인하지 못한 약이라 등록할 수 없다 (정책정의서 2번)
    DosageLimitResult.Range dosageLimit
) {
    public static DrugConfirmResponse of(DrugInfoResult drug, DosageLimitResult.Range dosageLimit) {
        String usageText = drug.info() == null ? null : drug.info().usage();
        String usageSourceName = usageText == null || drug.source() == null ? null : drug.source().sourceName();

        return new DrugConfirmResponse(
            drug.itemSeq(),
            drug.itemName(),
            drug.etcOtc(),
            drug.ingredients() == null ? List.of() : drug.ingredients(),
            usageText,
            usageSourceName,
            dosageLimit);
    }
}
