package com.yoyak.chat.dto;

import com.yoyak.chat.domain.ChatResponseType;
import com.yoyak.chat.domain.ChatSource;

import java.util.List;
import java.util.Map;

// CHT-06 응답 data. actionCard는 확인 카드를 붙일 때 추가한다
public record AiChatResponse(
    String maskedContent,
    String intent,
    ChatResponseType responseType,
    String content,
    List<ChatSource> sources,
    List<Map<String, Object>> cards,
    String traceId
) {
}
