package com.yoyak.chat.dto;

import com.yoyak.chat.domain.ChatTopic;
import jakarta.validation.constraints.NotNull;

public record ChatSessionCreateRequest(@NotNull ChatTopic topic) {
}
