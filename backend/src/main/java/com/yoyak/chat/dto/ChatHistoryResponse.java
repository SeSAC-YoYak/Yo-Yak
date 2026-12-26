package com.yoyak.chat.dto;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.yoyak.chat.domain.ChatResponseType;
import com.yoyak.chat.domain.ChatRole;
import com.yoyak.chat.domain.ChatSource;
import com.yoyak.chat.domain.ChatTopic;

import java.time.OffsetDateTime;
import java.util.List;

// CHT-03 응답. messages는 시간 순
public record ChatHistoryResponse(
    Long sessionId,
    ChatTopic topic,
    List<Message> messages,
    boolean hasMore
) {

    // responseType·sources는 ASSISTANT 메시지에만 있다
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Message(
        Long messageId,
        ChatRole role,
        ChatResponseType responseType,
        String content,
        List<ChatSource> sources,
        OffsetDateTime createdAt
    ) {
    }
}
