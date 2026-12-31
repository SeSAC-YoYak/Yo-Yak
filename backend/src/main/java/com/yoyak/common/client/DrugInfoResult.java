package com.yoyak.common.client;

import java.math.BigDecimal;
import java.util.List;

public record DrugInfoResult(
    String itemSeq,
    String itemName,
    String etcOtc,
    List<Ingredient> ingredients,
    Info info,
    Source source
) {
    public record Ingredient(
        String mtralCode,
        String ingredientName,
        BigDecimal activeAmount,
        BigDecimal saltAmount,
        BigDecimal itemNameAmount,
        String unit,
        BigDecimal perAmount,
        String perUnit
    ) {

    }

    public record Info(String usage) {

    }
    public record Source(String sourceName) {

    }
}
