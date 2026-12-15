package com.yoyak.common.client;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.common.response.ApiResponse;
import com.yoyak.config.AppProperties;
import java.time.Duration;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpStatus;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

// 메인 서버 → AI 서버 호출
// git-convention 8.1: 서버 간 호출은 X-Internal-Api-Key 헤더에 INTERNAL_API_KEY 값을 넣고,
// AI 서버 실패(연결 안 됨·5xx·INTERNAL_KEY_INVALID)는 사용자에게 AI_UNAVAILABLE로 안내한다
@Slf4j
@Component
public class AiServerClient {

    private static final String INTERNAL_API_KEY_HEADER = "X-Internal-Api-Key";
    private static final String HEALTH_PATH = "/ai/v1/health";
    // 헬스 체크 응답 대기 시간
    private static final Duration HEALTH_READ_TIMEOUT = Duration.ofSeconds(5);

    private final RestClient restClient;

    public AiServerClient(AppProperties properties) {
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory();
        requestFactory.setReadTimeout(HEALTH_READ_TIMEOUT);

        this.restClient = RestClient.builder()
            .baseUrl(properties.aiServerUrl())
            .defaultHeader(INTERNAL_API_KEY_HEADER, properties.internalApiKey())
            .requestFactory(requestFactory)
            .build();
    }

    // SYS-01: 503이어도 같은 본문에 어떤 구성요소가 DOWN인지 들어 있어서 data를 읽는다
    public AiHealthResponse checkHealth() {
        try {
            return restClient.get()
                .uri(HEALTH_PATH)
                .exchange((request, response) -> {
                    boolean isHealthResponse = response.getStatusCode().isSameCodeAs(HttpStatus.OK)
                        || response.getStatusCode().isSameCodeAs(HttpStatus.SERVICE_UNAVAILABLE);
                    if (!isHealthResponse) {
                        throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
                    }
                    ApiResponse<AiHealthResponse> body =
                        response.bodyTo(new ParameterizedTypeReference<ApiResponse<AiHealthResponse>>() {
                        });
                    if (body == null || body.data() == null) {
                        throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
                    }
                    return body.data();
                });
        } catch (RestClientException exception) {
            log.error("AI 서버 호출 실패: path={}", HEALTH_PATH, exception);
            throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
        }
    }

    // SYS-01 호출 주체 "메인 서버 연결 확인". 서버가 켜진 뒤 한 번만 확인하고, 실패해도 서버는 그대로 둔다
    @EventListener(ApplicationReadyEvent.class)
    public void logAiServerHealth() {
        try {
            AiHealthResponse health = checkHealth();
            log.info("AI 서버 연결 확인: status={}, components={}", health.status(), health.components());
        } catch (BusinessException exception) {
            log.warn("AI 서버 연결 안 됨: path={}", HEALTH_PATH);
        }
    }
}

