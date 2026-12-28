package com.yoyak.chat.controller;

import com.yoyak.chat.service.ChatService;
import com.yoyak.chat.dto.*;
import com.yoyak.common.response.ApiResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/v1/chat/sessions")
@RequiredArgsConstructor
public class ChatController {

    private final ChatService chatService;

    // CHT-01
    @PostMapping
    public ResponseEntity<ApiResponse<ChatSessionCreateResponse>> startSession(
        @AuthenticationPrincipal Long deviceUserId,
        @Valid @RequestBody ChatSessionCreateRequest request) {

        return ResponseEntity.status(HttpStatus.CREATED)
            .body(ApiResponse.success(
                chatService.startSession(deviceUserId, request.topic()), "상담을 시작했어요."));
    }

    // CHT-02. 사진이 없어도 multipart로 받는다
    @PostMapping("/{sessionId}/messages")
    public ApiResponse<ChatSendResponse> sendMessage(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable Long sessionId,
        @RequestParam @NotBlank @Size(max = 500) String content,
        @RequestParam(required = false) MultipartFile image) {

        return ApiResponse.success(
            chatService.sendMessage(deviceUserId, sessionId, content, ChatImage.from(image)), "답변했어요.");
    }

    // CHT-03
    @GetMapping("/{sessionId}/messages")
    public ApiResponse<ChatHistoryResponse> getMessages(
        @AuthenticationPrincipal Long deviceUserId,
        @PathVariable Long sessionId,
        @RequestParam(required = false) Long beforeId,
        @RequestParam(defaultValue = "30") @Min(1) @Max(100) int limit) {

        return ApiResponse.success(
            chatService.getMessages(deviceUserId, sessionId, beforeId, limit), "조회했어요.");
    }
}
