package com.yoyak.chat.repository;

import com.yoyak.chat.domain.ChatMessage;
import org.springframework.data.domain.Limit;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ChatMessageRepository extends JpaRepository<ChatMessage, Long> {

    // beforeId보다 이전 메시지를 최신순으로 limit개
    List<ChatMessage> findByChatSessionIdAndIdLessThanOrderByIdDesc(Long chatSessionId, Long beforeId, Limit limit);
}
