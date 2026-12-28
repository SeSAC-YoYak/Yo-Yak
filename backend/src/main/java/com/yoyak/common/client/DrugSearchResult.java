package com.yoyak.common.client;

import java.util.List;

public record DrugSearchResult (
    String query,
    boolean isCorrected,
    String correctedQuery,
    List<Item> results
) {
    public record Item(
        String itemSeq,
        String itemName,
        String entpName,
        String etcOtc,
        List<String> ingredientNames,
        double similarity
    ) {
    }
}
