package com.yoyak.chat.service;

import com.yoyak.chat.domain.ChatMessage;
import com.yoyak.chat.domain.ChatSession;
import com.yoyak.chat.domain.ChatTopic;
import com.yoyak.chat.dto.AiChatRequest;
import com.yoyak.chat.dto.AiChatResponse;
import com.yoyak.chat.dto.ChatHistoryResponse;
import com.yoyak.chat.dto.ChatSendResponse;
import com.yoyak.chat.dto.ChatSessionCreateResponse;
import com.yoyak.chat.repository.ChatContextReader;
import com.yoyak.chat.repository.ChatMessageRepository;
import com.yoyak.chat.repository.ChatSessionRepository;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceUserRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Limit;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

// 상담의 DB 읽기·쓰기. AI 서버를 기다리는 동안 DB 연결을 잡고 있지 않도록 ChatService와 나눴다
@Service
@RequiredArgsConstructor
public class ChatStore {

    // CHT-06 history: 최근 메시지 최대 10개
    private static final int HISTORY_SIZE = 10;

    private final ChatSessionRepository chatSessionRepository;
    private final ChatMessageRepository chatMessageRepository;
    private final ChatContextReader chatContextReader;
    private final DeviceUserRepository deviceUserRepository;

    @Transactional
    public ChatSessionCreateResponse startSession(Long deviceUserId, ChatTopic topic, OffsetDateTime now) {
        ChatSession chatSession = chatSessionRepository.save(
            ChatSession.start(deviceUserRepository.getReferenceById(deviceUserId), topic, now));
        String greeting = "드시는 약 %d개와 건강 정보를 알고 있어요. %s"
            .formatted(chatContextReader.countActiveMedications(deviceUserId), topic.getGuide());
        return new ChatSessionCreateResponse(
            chatSession.getId(),
            topic,
            greeting,
            "진단과 처방약 용량 조절은 답하지 않아요. 이름·연락처는 가리고 보내요.",
            chatSession.getExpiresAt());
    }

    @Transactional(readOnly = true)
    public AiChatRequest prepareRequest(Long deviceUserId, Long sessionId, String content, OffsetDateTime now) {
        ChatSession chatSession = findOwnSession(deviceUserId, sessionId, now);
        List<AiChatRequest.History> history = findRecentMessages(sessionId, Long.MAX_VALUE, HISTORY_SIZE).stream()
            .map(message -> new AiChatRequest.History(message.getRole(), message.getContent()))
            .toList();
        return new AiChatRequest(
            sessionId,
            chatSession.getTopic(),
            content,
            history,
            chatContextReader.read(chatSession.getDeviceUser(), now));
    }

    // CHT-02: 사용자 메시지는 원문이 아니라 AI 서버가 마스킹한 값만 저장한다
    @Transactional
    public ChatSendResponse saveReply(Long deviceUserId, Long sessionId, AiChatResponse reply, OffsetDateTime now) {
        ChatSession chatSession = findOwnSession(deviceUserId, sessionId, now);
        ChatMessage userMessage = chatMessageRepository.save(
            ChatMessage.user(chatSession, reply.maskedContent(), reply.intent(), now));
        ChatMessage assistantMessage = chatMessageRepository.save(ChatMessage.assistant(
            chatSession, reply.content(), reply.responseType(), reply.sources(), reply.traceId(), now));
        chatSession.touch(now);
        return new ChatSendResponse(userMessage.getId(), new ChatSendResponse.Reply(
            assistantMessage.getId(),
            reply.responseType(),
            reply.content(),
            reply.sources(),
            reply.cards(),
            null));
    }

    @Transactional(readOnly = true)
    public ChatHistoryResponse getMessages(Long deviceUserId, Long sessionId, Long beforeId, int limit,
                                           OffsetDateTime now) {
        ChatSession chatSession = findOwnSession(deviceUserId, sessionId, now);
        // 하나 더 읽어서 더 있는지 확인한다
        List<ChatMessage> messages =
            findRecentMessages(sessionId, beforeId == null ? Long.MAX_VALUE : beforeId, limit + 1);
        boolean hasMore = messages.size() > limit;
        List<ChatMessage> page = hasMore ? messages.subList(1, messages.size()) : messages;
        return new ChatHistoryResponse(
            sessionId,
            chatSession.getTopic(),
            page.stream().map(ChatStore::toHistoryMessage).toList(),
            hasMore);
    }

    // 없거나 보관 기간이 지났으면 404, 다른 사용자의 세션이면 403
    private ChatSession findOwnSession(Long deviceUserId, Long sessionId, OffsetDateTime now) {
        ChatSession chatSession = chatSessionRepository.findById(sessionId)
            .filter(session -> !session.isExpired(now))
            .orElseThrow(() -> new BusinessException(ErrorCode.CHAT_SESSION_NOT_FOUND));
        if (!chatSession.isOwnedBy(deviceUserId)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
        return chatSession;
    }

    // 최신순으로 size개를 골라 시간 순으로 뒤집는다
    private List<ChatMessage> findRecentMessages(Long sessionId, Long beforeId, int size) {
        List<ChatMessage> messages = new ArrayList<>(chatMessageRepository
            .findByChatSessionIdAndIdLessThanOrderByIdDesc(sessionId, beforeId, Limit.of(size)));
        Collections.reverse(messages);
        return messages;
    }

    private static ChatHistoryResponse.Message toHistoryMessage(ChatMessage message) {
        return new ChatHistoryResponse.Message(
            message.getId(),
            message.getRole(),
            message.getResponseType(),
            message.getContent(),
            message.getSources(),
            message.getCreatedAt().atZoneSameInstant(ClockConfig.KST).toOffsetDateTime());
    }
}
