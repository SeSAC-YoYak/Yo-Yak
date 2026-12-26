package com.yoyak.chat.dto;

import com.yoyak.chat.domain.ChatResponseType;
import com.yoyak.chat.domain.ChatSource;

import java.util.List;
import java.util.Map;

// CHT-02 응답
public record ChatSendResponse(Long userMessageId, Reply reply) {

    // cards는 AI 서버가 준 것을 그대로 넘긴다
    // actionCard는 확인 카드를 붙일 때 채운다. 지금은 항상 null
    public record Reply(
        Long messageId,
        ChatResponseType responseType,
        String content,
        List<ChatSource> sources,
        List<Map<String, Object>> cards,
        Map<String, Object> actionCard
    ) {
    }
}
