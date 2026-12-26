package com.yoyak.chat.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import java.time.OffsetDateTime;
import java.util.List;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.type.SqlTypes;

// 상담 메시지: 마스킹된 텍스트만 저장한다. 사진은 저장하지 않는다.
@Entity
@Table(
    name = "chat_message",
    indexes = {
        @Index(name = "ix_chat_message_chat_session_id", columnList = "chat_session_id"),
        @Index(name = "ix_chat_message_session", columnList = "chat_session_id, created_at")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ChatMessage {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "chat_session_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private ChatSession chatSession;

    @Enumerated(EnumType.STRING)
    @Column(name = "role", nullable = false, length = 10)
    private ChatRole role;

    @Column(name = "content", nullable = false, columnDefinition = "text")
    private String content;

    @Column(name = "intent", length = 40)
    private String intent;

    @Enumerated(EnumType.STRING)
    @Column(name = "response_type", length = 15)
    private ChatResponseType responseType;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "sources")
    private List<ChatSource> sources;

    @Column(name = "trace_id", length = 64)
    private String traceId;

    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    public static ChatMessage user(ChatSession chatSession, String maskedContent, String intent,
                                   OffsetDateTime createdAt) {
        ChatMessage chatMessage = new ChatMessage();
        chatMessage.chatSession = chatSession;
        chatMessage.role = ChatRole.USER;
        chatMessage.content = maskedContent;
        chatMessage.intent = intent;
        chatMessage.createdAt = createdAt;
        return chatMessage;
    }

    public static ChatMessage assistant(ChatSession chatSession, String content, ChatResponseType responseType,
                                        List<ChatSource> sources, String traceId, OffsetDateTime createdAt) {
        ChatMessage chatMessage = new ChatMessage();
        chatMessage.chatSession = chatSession;
        chatMessage.role = ChatRole.ASSISTANT;
        chatMessage.content = content;
        chatMessage.responseType = responseType;
        chatMessage.sources = sources;
        chatMessage.traceId = traceId;
        chatMessage.createdAt = createdAt;
        return chatMessage;
    }
}
