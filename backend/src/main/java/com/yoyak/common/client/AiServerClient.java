package com.yoyak.common.client;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.common.response.ApiResponse;
import com.yoyak.config.AppProperties;
import java.net.http.HttpClient;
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
    // AI 서버 주소가 응답하지 않을 때 OS 기본값만큼 기다리지 않도록 연결 대기 시간을 따로 둔다
    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(3);
    // 헬스 체크 응답 대기 시간
    private static final Duration HEALTH_READ_TIMEOUT = Duration.ofSeconds(5);

    private final HttpClient httpClient;
    private final AppProperties properties;
    // 새 AI 호출을 붙일 때는 createRestClient(읽기 제한 시간)로 전용 클라이언트를 만든다
    // 상담은 정책정의서 9번(10초, 사진 있는 메시지 20초)을 따른다
    private final RestClient healthClient;

    public AiServerClient(AppProperties properties) {
        this.properties = properties;
        this.httpClient = HttpClient.newBuilder()
            // 기본값은 HTTP/2 전환(Upgrade: h2c)을 시도하는데, AI 서버(uvicorn)는 이를 지원하지 않아 POST 본문이 비어 도착한다 (#71)
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(CONNECT_TIMEOUT)
            .build();
        this.healthClient = createRestClient(HEALTH_READ_TIMEOUT);
    }

    private RestClient createRestClient(Duration readTimeout) {
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory(httpClient);
        requestFactory.setReadTimeout(readTimeout);

        return RestClient.builder()
            .baseUrl(properties.aiServerUrl())
            .defaultHeader(INTERNAL_API_KEY_HEADER, properties.internalApiKey())
            .requestFactory(requestFactory)
            .build();
    }

    // SYS-01: 503이어도 같은 본문에 어떤 구성요소가 DOWN인지 들어 있어서 data를 읽는다
    public AiHealthResponse checkHealth() {
        try {
            return healthClient.get()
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
            // 실패 로그는 여기서 한 번만 남긴다. 연결 실패는 흔한 상황이라 스택 트레이스 대신 원인만 남긴다
            log.warn("AI 서버 호출 실패: path={}, reason={}", HEALTH_PATH, exception.getMessage());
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
            // 실패 로그는 checkHealth()에서 남겼다. 서버는 AI 서버 없이도 계속 켜 둔다
        }
    }
}

