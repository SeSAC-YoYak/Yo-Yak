package com.yoyak.common.client;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpServer;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.AppProperties;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

// 이 PC처럼 Python이 없어도 6번(AI 서버 호출)을 확인할 수 있게, Java에 들어 있는 HttpServer로 가짜 AI 서버를 띄운다
class AiServerClientTest {

    private static final String TEST_INTERNAL_API_KEY = "test-internal-key";
    private static final String UP_BODY = """
            {"success":true,"message":"정상이에요.",
             "data":{"status":"UP","components":{"postgres":"UP","neo4j":"UP","openaiKey":"CONFIGURED"},"version":"0.1.0"}}
            """;
    private static final String DOWN_BODY = """
            {"success":false,"message":"잠시 후 다시 시도해 주세요.","errorCode":"AI_UNAVAILABLE",
             "data":{"status":"DOWN","components":{"postgres":"UP","neo4j":"DOWN","openaiKey":"CONFIGURED"},"version":"0.1.0"}}
            """;
    private static final String KEY_INVALID_BODY = """
            {"success":false,"data":null,"message":"잠시 후 다시 시도해 주세요.","errorCode":"INTERNAL_KEY_INVALID"}
            """;

    private final AtomicReference<String> receivedApiKey = new AtomicReference<>();
    private final AtomicReference<String> receivedUpgrade = new AtomicReference<>();
    private HttpServer fakeAiServer;
    private AiServerClient aiServerClient;

    @BeforeEach
    void setUp() throws IOException {
        fakeAiServer = HttpServer.create(new InetSocketAddress("localhost", 0), 0);
        fakeAiServer.start();
        String baseUrl = "http://localhost:" + fakeAiServer.getAddress().getPort();
        aiServerClient = new AiServerClient(new AppProperties(baseUrl, TEST_INTERNAL_API_KEY, null));
    }

    @AfterEach
    void tearDown() {
        fakeAiServer.stop(0);
    }

    @Test
    @DisplayName("200이면 data를 읽고, X-Internal-Api-Key 헤더를 보낸다")
    void healthUp() {
        respondHealth(200, UP_BODY);

        AiHealthResponse health = aiServerClient.checkHealth();

        assertThat(health.status()).isEqualTo("UP");
        assertThat(health.components().neo4j()).isEqualTo("UP");
        assertThat(health.components().openaiKey()).isEqualTo("CONFIGURED");
        assertThat(receivedApiKey.get()).isEqualTo(TEST_INTERNAL_API_KEY);
    }

    @Test
    @DisplayName("#71: HTTP/2 전환(Upgrade: h2c)을 요청하지 않는다. uvicorn에서는 POST 본문이 비어 도착한다")
    void doesNotRequestHttp2Upgrade() {
        respondHealth(200, UP_BODY);

        aiServerClient.checkHealth();

        assertThat(receivedUpgrade.get()).isNull();
    }

    @Test
    @DisplayName("SYS-01: 503이어도 같은 본문에서 어떤 구성요소가 DOWN인지 읽는다")
    void healthDown() {
        respondHealth(503, DOWN_BODY);

        AiHealthResponse health = aiServerClient.checkHealth();

        assertThat(health.status()).isEqualTo("DOWN");
        assertThat(health.components().neo4j()).isEqualTo("DOWN");
    }

    @Test
    @DisplayName("git-convention 8.1: INTERNAL_KEY_INVALID(401)는 AI_UNAVAILABLE로 바꾼다")
    void internalKeyInvalid() {
        respondHealth(401, KEY_INVALID_BODY);

        assertThatThrownBy(() -> aiServerClient.checkHealth())
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode")
            .isEqualTo(ErrorCode.AI_UNAVAILABLE);
    }

    @Test
    @DisplayName("git-convention 8.1: AI 서버가 꺼져 있으면 AI_UNAVAILABLE로 바꾼다")
    void aiServerDown() {
        fakeAiServer.stop(0);

        assertThatThrownBy(() -> aiServerClient.checkHealth())
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode")
            .isEqualTo(ErrorCode.AI_UNAVAILABLE);
    }

    private void respondHealth(int status, String body) {
        fakeAiServer.createContext("/ai/v1/health", exchange -> {
            receivedApiKey.set(exchange.getRequestHeaders().getFirst("X-Internal-Api-Key"));
            receivedUpgrade.set(exchange.getRequestHeaders().getFirst("Upgrade"));
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            try (OutputStream responseBody = exchange.getResponseBody()) {
                responseBody.write(bytes);
            }
        });
    }
}
