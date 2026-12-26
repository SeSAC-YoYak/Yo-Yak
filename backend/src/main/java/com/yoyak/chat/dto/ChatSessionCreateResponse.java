package com.yoyak.chat.dto;

import com.yoyak.chat.domain.ChatTopic;

import java.time.OffsetDateTime;

public record ChatSessionCreateResponse(
    Long sessionId,
    ChatTopic topic,
    String greeting,
    String scopeNotice,
    OffsetDateTime expiresAt
) {
}
