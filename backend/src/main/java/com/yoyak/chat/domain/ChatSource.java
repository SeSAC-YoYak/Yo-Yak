package com.yoyak.chat.domain;

// 답변 출처 태그
public record ChatSource(
    String itemSeq,
    String itemName,
    String sourceName,
    String section
) {
}
