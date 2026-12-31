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
import org.assertj.core.api.ThrowableAssert.ThrowingCallable;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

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
    private final AtomicReference<String> receivedQuery = new AtomicReference<>();
    private final AtomicReference<String> receivedBody = new AtomicReference<>();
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

    @Test
    @DisplayName("REG-05: 특수문자가 든 검색어도 그대로 보내고 결과를 읽는다")
    void searchDrugs() {
        respond("/ai/v1/drugs/search", 200, """
            {"success":true,"message":"검색했어요.","data":{"query":"a+b&c%","isCorrected":true,"correctedQuery":"타이레놀",
             "results":[{"itemSeq":"1","itemName":"약","entpName":null,"etcOtc":"OTC","ingredientNames":["성분"],"similarity":0.82}]}}
            """);

        DrugSearchResult result = aiServerClient.searchDrugs("타이 a+b&c%", "OTC", 10);

        assertThat(receivedQuery.get()).isEqualTo("q=%ED%83%80%EC%9D%B4%20a%2Bb%26c%25&type=OTC&limit=10");
        assertThat(result.isCorrected()).isTrue();
        assertThat(result.results().getFirst().similarity()).isEqualTo(0.82);
    }

    @Test
    @DisplayName("REG-05: AI 서버의 INVALID_INPUT은 그대로 알린다")
    void searchDrugsInvalidInput() {
        respond("/ai/v1/drugs/search", 400, failBody("INVALID_INPUT"));

        assertErrorCode(() -> aiServerClient.searchDrugs("약", "OTC", 10), ErrorCode.INVALID_INPUT);
    }

    @Test
    @DisplayName("REG-01: 사진만 image 칸에 형식과 함께 보내고, 못 읽은 값은 null로 받는다")
    void recognizePrescription() {
        respond("/ai/v1/prescriptions/recognize", 200, """
            {"success":true,"message":"약 정보를 읽었어요.","data":{"dispensedDate":"2026-12-21","medications":[
             {"tempId":"m1","recognizedName":"가나정","nameStatus":"NOT_FOUND","itemSeq":null,"itemName":null,"candidates":[],
              "doseAmount":0.5,"doseUnit":"정","dailyFrequency":null,"totalDays":3,"timings":[]}]}}
            """);

        PrescriptionRecognitionResult result =
            aiServerClient.recognizePrescription(new byte[] {1, 2, 3}, MediaType.IMAGE_PNG);

        assertThat(receivedBody.get())
            .contains("name=\"image\"")
            .contains("Content-Type: image/png")
            .containsOnlyOnce("Content-Disposition");
        assertThat(result.dispensedDate()).isEqualTo("2026-12-21");
        assertThat(result.medications().getFirst().dailyFrequency()).isNull();
    }

    @Test
    @DisplayName("REG-01: 약을 못 읽은 것은 그대로, 정하지 않은 오류는 AI_UNAVAILABLE로 알린다")
    void recognizePrescriptionFailed() {
        respond("/ai/v1/prescriptions/recognize", 400, failBody("RECOGNITION_FAILED"));
        assertErrorCode(() -> aiServerClient.recognizePrescription(new byte[] {1}, MediaType.IMAGE_PNG),
            ErrorCode.RECOGNITION_FAILED);

        fakeAiServer.removeContext("/ai/v1/prescriptions/recognize");
        respond("/ai/v1/prescriptions/recognize", 400, failBody("INVALID_INPUT"));
        assertErrorCode(() -> aiServerClient.recognizePrescription(new byte[] {1}, MediaType.IMAGE_PNG),
            ErrorCode.AI_UNAVAILABLE);
    }

    @Test
    @DisplayName("REG-06: 약 정보에서 쓰는 값만 읽고, 모르는 칸과 null은 문제없이 받는다")
    void getDrugInfo() {
        respond("/ai/v1/drugs/202106092", 200, """
            {"success":true,"message":"조회했어요.","data":{"itemSeq":"202106092","itemName":"타이레놀정","entpName":null,
             "etcOtc":"OTC","atcCode":"N02BE01","ingredients":[{"mtralCode":"M1","durCodes":["D1"],"ingredientName":"아세트아미노펜",
             "activeAmount":500.0,"saltAmount":null,"itemNameAmount":500.0,"unit":"mg","perAmount":1.0,"perUnit":"정"}],
             "info":{"efficacy":"효능","usage":"1회 1~2정","caution":null,"interaction":null,"sideEffect":null},
             "source":{"sourceType":"EASY","sourceName":"e약은요","updatedDate":"2025-06-30"}}}
            """);

        DrugInfoResult result = aiServerClient.getDrugInfo("202106092");

        assertThat(result.ingredients().getFirst().itemNameAmount()).isEqualByComparingTo("500");
        assertThat(result.ingredients().getFirst().saltAmount()).isNull();
        assertThat(result.info().usage()).isEqualTo("1회 1~2정");
        assertThat(result.source().sourceName()).isEqualTo("e약은요");
    }

    @Test
    @DisplayName("REG-06: 허가 용법은 나이만 보내고, 맞는 범위가 없으면 applied가 null이다")
    void getDosageLimit() {
        respond("/ai/v1/drugs/202106092/dosage-limits", 200, """
            {"success":true,"message":"조회했어요.","data":{"itemSeq":"202106092","itemName":"타이레놀정",
             "applied":{"ageFrom":12,"ageTo":null,"doseMin":1.0,"doseMax":2.0,"doseUnit":"정","freqMin":3,"freqMax":4,
             "dailyMax":8.0,"dailyMaxUnit":"정","limitSource":"EASY_DOC","sourceText":"원문"},"limits":[],"ingredientDailyMax":[]}}
            """);
        respond("/ai/v1/drugs/198700405/dosage-limits", 200, """
            {"success":true,"message":"조회했어요.","data":{"applied":null,"limits":[],"ingredientDailyMax":[]}}
            """);

        DosageLimitResult.Range applied = aiServerClient.getDosageLimit("202106092", 72).applied();

        assertThat(receivedQuery.get()).isEqualTo("age=72");
        assertThat(applied.doseMax()).isEqualByComparingTo("2");
        assertThat(applied.freqMax()).isEqualTo(4);
        assertThat(aiServerClient.getDosageLimit("198700405", 72).applied()).isNull();
    }

    @Test
    @DisplayName("REG-06: 없는 약(404)은 그대로 알리고, 다른 404는 AI_UNAVAILABLE로 바꾼다")
    void drugNotFound() {
        respond("/ai/v1/drugs/999999999", 404, failBody("DRUG_NOT_FOUND"));
        respond("/ai/v1/drugs/888888888", 404, "{\"detail\":\"Not Found\"}");

        assertErrorCode(() -> aiServerClient.getDrugInfo("999999999"), ErrorCode.DRUG_NOT_FOUND);
        assertErrorCode(() -> aiServerClient.getDosageLimit("999999999", 72), ErrorCode.DRUG_NOT_FOUND);
        assertErrorCode(() -> aiServerClient.getDrugInfo("888888888"), ErrorCode.AI_UNAVAILABLE);
    }

    @Test
    @DisplayName("AI 서버가 JSON이 아닌 오류를 주면 AI_UNAVAILABLE로 바꾼다")
    void brokenResponse() {
        respond("/ai/v1/drugs/search", 200, "<html>");

        assertErrorCode(() -> aiServerClient.searchDrugs("약", "OTC", 10), ErrorCode.AI_UNAVAILABLE);
    }

    private static String failBody(String errorCode) {
        return "{\"success\":false,\"data\":null,\"message\":\"오류\",\"errorCode\":\"" + errorCode + "\"}";
    }

    private static void assertErrorCode(ThrowingCallable call, ErrorCode errorCode) {
        assertThatThrownBy(call).isInstanceOf(BusinessException.class).extracting("errorCode").isEqualTo(errorCode);
    }

    private void respondHealth(int status, String body) {
        respond("/ai/v1/health", status, body);
    }

    private void respond(String path, int status, String body) {
        fakeAiServer.createContext(path, exchange -> {
            receivedQuery.set(exchange.getRequestURI().getRawQuery());
            receivedBody.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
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
