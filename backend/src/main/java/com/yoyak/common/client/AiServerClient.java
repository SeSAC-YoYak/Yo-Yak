package com.yoyak.common.client;

import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.common.response.ApiResponse;
import com.yoyak.config.AppProperties;
import java.net.http.HttpClient;
import java.time.Duration;
import java.util.Set;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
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
    private static final String DRUG_SEARCH_PATH = "/ai/v1/drugs/search";
    private static final String DRUG_INFO_PATH = "/ai/v1/drugs/{itemSeq}";
    private static final String DOSAGE_LIMIT_PATH = "/ai/v1/drugs/{itemSeq}/dosage-limits";
    private static final String RECOGNITION_PATH = "/ai/v1/prescriptions/recognize";
    // AI 서버 주소가 응답하지 않을 때 OS 기본값만큼 기다리지 않도록 연결 대기 시간을 따로 둔다
    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(3);
    // 헬스 체크 응답 대기 시간
    private static final Duration HEALTH_READ_TIMEOUT = Duration.ofSeconds(5);
    private static final Duration DRUG_SEARCH_READ_TIMEOUT = Duration.ofSeconds(10);
    // DRG-01·DRG-02는 DB 조회만 한다. REG-06이 둘을 차례로 부르므로 짧게 둔다
    private static final Duration DRUG_INFO_READ_TIMEOUT = Duration.ofSeconds(5);
    // REG-01: AI 서버의 OpenAI 제한 20초 + 사진 정리·DB 대조 시간
    private static final Duration RECOGNITION_READ_TIMEOUT = Duration.ofSeconds(25);

    private final HttpClient httpClient;
    private final AppProperties properties;
    // 새 AI 호출을 붙일 때는 createRestClient(읽기 제한 시간)로 전용 클라이언트를 만든다
    // 상담은 정책정의서 9번(10초, 사진 있는 메시지 20초)을 따른다
    private final RestClient healthClient;
    private final RestClient drugSearchClient;
    private final RestClient drugInfoClient;
    private final RestClient recognitionClient;

    public AiServerClient(AppProperties properties) {
        this.properties = properties;
        this.httpClient = HttpClient.newBuilder()
            // 기본값은 HTTP/2 전환(Upgrade: h2c)을 시도하는데, AI 서버(uvicorn)는 이를 지원하지 않아 POST 본문이 비어 도착한다 (#71)
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(CONNECT_TIMEOUT)
            .build();
        this.healthClient = createRestClient(HEALTH_READ_TIMEOUT);
        this.drugSearchClient = createRestClient(DRUG_SEARCH_READ_TIMEOUT);
        this.drugInfoClient = createRestClient(DRUG_INFO_READ_TIMEOUT);
        this.recognitionClient = createRestClient(RECOGNITION_READ_TIMEOUT);
    }

    public RestClient createRestClient(Duration readTimeout) {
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

    public DrugSearchResult searchDrugs(String query, String type, int limit) {
        RestClient.RequestHeadersSpec<?> request = drugSearchClient.get()
            .uri(DRUG_SEARCH_PATH + "?q={q}&type={type}&limit={limit}", query, type, limit);

        return exchange(request, DRUG_SEARCH_PATH, Set.of(ErrorCode.INVALID_INPUT),
            new ParameterizedTypeReference<ApiResponse<DrugSearchResult>>() {
            });
    }

    // REG-06 → DRG-01
    public DrugInfoResult getDrugInfo(String itemSeq) {
        RestClient.RequestHeadersSpec<?> request = drugInfoClient.get()
            .uri(DRUG_INFO_PATH, itemSeq);

        return exchange(request, DRUG_INFO_PATH, Set.of(ErrorCode.DRUG_NOT_FOUND),
            new ParameterizedTypeReference<ApiResponse<DrugInfoResult>>() {
            });
    }

    // REG-06 → DRG-02
    public DosageLimitResult getDosageLimit(String itemSeq, int age) {
        RestClient.RequestHeadersSpec<?> request = drugInfoClient.get()
            .uri(DOSAGE_LIMIT_PATH + "?age={age}", itemSeq, age);

        return exchange(request, DOSAGE_LIMIT_PATH, Set.of(ErrorCode.DRUG_NOT_FOUND),
            new ParameterizedTypeReference<ApiResponse<DosageLimitResult>>() {
            });
    }

    // REG-01 → REG-09. AI 서버는 image 말고 다른 칸이 있으면 거절하므로 사진만 보낸다
    public PrescriptionRecognitionResult recognizePrescription(byte[] image, MediaType mediaType) {
        ByteArrayResource resource = new ByteArrayResource(image) {
            // 파일 이름이 없으면 multipart에서 파일로 인식되지 않는다. 사용자의 원래 파일 이름은 보내지 않는다
            @Override
            public String getFilename() {
                return "envelope";
            }
        };
        HttpHeaders partHeaders = new HttpHeaders();
        partHeaders.setContentType(mediaType);
        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("image", new HttpEntity<>(resource, partHeaders));

        RestClient.RequestHeadersSpec<?> request = recognitionClient.post()
            .uri(RECOGNITION_PATH)
            .contentType(MediaType.MULTIPART_FORM_DATA)
            .body(body);

        return exchange(request, RECOGNITION_PATH, Set.of(ErrorCode.INVALID_IMAGE, ErrorCode.RECOGNITION_FAILED),
            new ParameterizedTypeReference<ApiResponse<PrescriptionRecognitionResult>>() {
            });
    }

    // 200이면 data를 돌려준다. 400·404는 passThrough에 있는 오류만 그대로 알리고, 나머지는 모두 AI_UNAVAILABLE로 바꾼다
    private <T> T exchange(RestClient.RequestHeadersSpec<?> request, String path, Set<ErrorCode> passThrough,
                           ParameterizedTypeReference<ApiResponse<T>> responseType) {
        try {
            return request.exchange((httpRequest, response) -> {
                if (response.getStatusCode().isSameCodeAs(HttpStatus.OK)) {
                    ApiResponse<T> body = response.bodyTo(responseType);
                    if (body == null || body.data() == null) {
                        log.warn("AI 서버 응답에 data가 없음: path={}", path);
                        throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
                    }
                    return body.data();
                }
                if (response.getStatusCode().isSameCodeAs(HttpStatus.BAD_REQUEST)
                    || response.getStatusCode().isSameCodeAs(HttpStatus.NOT_FOUND)) {
                    ApiResponse<Void> body = response.bodyTo(new ParameterizedTypeReference<ApiResponse<Void>>() {
                    });
                    for (ErrorCode errorCode : passThrough) {
                        if (body != null && errorCode.name().equals(body.errorCode())) {
                            throw new BusinessException(errorCode);
                        }
                    }
                }
                log.warn("AI 서버 오류 응답: path={}, status={}", path, response.getStatusCode().value());
                throw new BusinessException(ErrorCode.AI_UNAVAILABLE);
            });
        } catch (RestClientException exception) {
            // 예외 메시지에는 검색어가 든 주소가 들어갈 수 있어 종류만 남긴다
            log.warn("AI 서버 호출 실패: path={}, type={}", path, exception.getClass().getSimpleName());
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

