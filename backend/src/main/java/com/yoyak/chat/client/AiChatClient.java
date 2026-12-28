package com.yoyak.chat.client;

import com.yoyak.chat.dto.AiChatRequest;
import com.yoyak.chat.dto.AiChatResponse;
import com.yoyak.chat.dto.ChatImage;
import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.common.response.ApiResponse;
import java.time.Duration;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

// CHT-06 상담 답변 생성 호출 (메인 서버 → AI 서버)
@Slf4j
@Component
public class AiChatClient {

    private static final String CHAT_PATH = "/ai/v1/chat";
    // 정책정의서 9번 '상담 응답 시간': 10초, 사진이 있는 메시지는 20초 (12/9 결정)
    private static final Duration CHAT_TIMEOUT = Duration.ofSeconds(10);
    private static final Duration CHAT_WITH_IMAGE_TIMEOUT = Duration.ofSeconds(20);

    private final RestClient chatClient;
    private final RestClient chatWithImageClient;

    public AiChatClient(AiServerClient aiServerClient) {
        this.chatClient = aiServerClient.createRestClient(CHAT_TIMEOUT);
        this.chatWithImageClient = aiServerClient.createRestClient(CHAT_WITH_IMAGE_TIMEOUT);
    }

    public AiChatResponse chat(AiChatRequest request, ChatImage image) {
        RestClient client = image == null ? chatClient : chatWithImageClient;
        try {
            ApiResponse<AiChatResponse> body = client.post()
                .uri(CHAT_PATH)
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(toParts(request, image))
                .retrieve()
                .body(new ParameterizedTypeReference<ApiResponse<AiChatResponse>>() {
                });
            if (body == null || body.data() == null) {
                throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
            }
            return body.data();
        } catch (RestClientException exception) {
            // 코드 컨벤션 8번: 예외 메시지에는 응답 본문이 섞일 수 있어 종류만 남긴다
            log.warn("AI 상담 호출 실패: sessionId={}, type={}",
                request.sessionId(), exception.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
        }
    }

    private static MultiValueMap<String, Object> toParts(AiChatRequest request, ChatImage image) {
        HttpHeaders jsonHeaders = new HttpHeaders();
        jsonHeaders.setContentType(MediaType.APPLICATION_JSON);

        MultiValueMap<String, Object> parts = new LinkedMultiValueMap<>();
        parts.add("payload", new HttpEntity<>(request, jsonHeaders));
        if (image != null) {
            HttpHeaders imageHeaders = new HttpHeaders();
            imageHeaders.setContentType(image.contentType());
            parts.add("image", new HttpEntity<>(new ImageResource(image.bytes()), imageHeaders));
        }
        return parts;
    }

    // 파일 이름이 있어야 AI 서버가 파일로 받는다. 원래 이름에는 개인정보가 있을 수 있어 고정 이름을 쓴다
    private static final class ImageResource extends ByteArrayResource {

        private ImageResource(byte[] bytes) {
            super(bytes);
        }

        @Override
        public String getFilename() {
            return "image";
        }
    }
}
