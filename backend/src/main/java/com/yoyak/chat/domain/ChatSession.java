package com.yoyak.chat.domain;

import com.yoyak.device.DeviceUser;
import jakarta.persistence.*;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

import java.time.OffsetDateTime;

// 상담 세션: 질문 주제 하나 = 세션 하나. 보호자는 볼 수 없다
@Entity
@Table(
    name = "chat_session",
    indexes = {
        @Index(name = "ix_chat_session_device_user_id", columnList = "device_user_id"),
        @Index(name = "ix_chat_session_expires", columnList = "expires_at")
    }
)
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ChatSession {

    // CHT-01: 상담 대화는 마지막 메시지부터 1년 보관 (확정 12/8)
    private static final int KEEP_YEARS = 1;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "device_user_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private DeviceUser deviceUser;

    @Enumerated(EnumType.STRING)
    @Column(name = "topic", nullable = false, length = 20)
    private ChatTopic topic;

    @Column(name = "started_at", nullable = false, updatable = false)
    private OffsetDateTime startedAt;

    @Column(name = "last_message_at")
    private OffsetDateTime lastMessageAt;

    @Column(name = "expires_at", nullable = false)
    private OffsetDateTime expiresAt;

    public static ChatSession start(DeviceUser deviceUser, ChatTopic topic, OffsetDateTime now) {
        ChatSession chatSession = new ChatSession();
        chatSession.deviceUser = deviceUser;
        chatSession.topic = topic;
        chatSession.startedAt = now;
        chatSession.expiresAt = now.plusYears(KEEP_YEARS);
        return chatSession;
    }

    // 메시지가 오갈 때마다 보관 기간을 다시 1년으로 늘린다
    public void touch(OffsetDateTime now) {
        this.lastMessageAt = now;
        this.expiresAt = now.plusYears(KEEP_YEARS);
    }

    public boolean isExpired(OffsetDateTime now) {
        return !expiresAt.isAfter(now);
    }

    public boolean isOwnedBy(Long deviceUserId) {
        return deviceUser.getId().equals(deviceUserId);
    }
}
