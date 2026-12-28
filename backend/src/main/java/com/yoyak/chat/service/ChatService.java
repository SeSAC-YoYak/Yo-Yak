package com.yoyak.chat.service;

import java.time.Clock;
import java.time.OffsetDateTime;
import java.time.temporal.ChronoUnit;

import com.yoyak.chat.client.AiChatClient;
import com.yoyak.chat.domain.ChatTopic;
import com.yoyak.chat.dto.*;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

// 상담 흐름: 맥락 읽기 → AI 서버 호출 → 저장 (CHT-01~03)
// @Transactional을 붙이지 않는다. 붙이면 AI 서버를 기다리는 최대 20초 동안 DB 연결을 잡는다
@Slf4j
@Service
@RequiredArgsConstructor
public class ChatService {

    private final ChatStore chatStore;
    private final AiChatClient aiChatClient;
    private final Clock clock;

    public ChatSessionCreateResponse startSession(Long deviceUserId, ChatTopic topic) {
        return chatStore.startSession(deviceUserId, topic, now());
    }

    // AI 서버가 실패하면(503) 여기서 예외가 나가 아무것도 저장하지 않는다 (CHT-02)
    public ChatSendResponse sendMessage(Long deviceUserId, Long sessionId, String content, ChatImage image) {
        AiChatRequest request = chatStore.prepareRequest(deviceUserId, sessionId, content.strip(), now());
        AiChatResponse reply = aiChatClient.chat(request, image);
        ChatSendResponse response = chatStore.saveReply(deviceUserId, sessionId, reply, now());
        log.info("상담 답변 저장: sessionId={}, messageId={}, responseType={}",
            sessionId, response.reply().messageId(), reply.responseType());
        return response;
    }

    public ChatHistoryResponse getMessages(Long deviceUserId, Long sessionId, Long beforeId, int limit) {
        return chatStore.getMessages(deviceUserId, sessionId, beforeId, limit, now());
    }

    private OffsetDateTime now() {
        return OffsetDateTime.now(clock).truncatedTo(ChronoUnit.SECONDS);
    }
}
