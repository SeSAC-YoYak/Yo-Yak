package com.yoyak.chat;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpServer;
import com.yoyak.chat.client.AiChatClient;
import com.yoyak.chat.domain.ChatResponseType;
import com.yoyak.chat.domain.ChatSource;
import com.yoyak.chat.domain.ChatTopic;
import com.yoyak.chat.dto.AiChatRequest;
import com.yoyak.chat.dto.AiChatResponse;
import com.yoyak.chat.dto.ChatImage;
import com.yoyak.common.client.AiServerClient;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.AppProperties;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

// 가짜 AI 서버로 CHT-06 요청 모양과 실패 처리를 확인한다
class AiChatClientTest {

    private static final String REPLY_BODY = """
            {"success":true,"message":"답변했어요.","data":{
              "maskedContent":"머리가 아파요","intent":"SYMPTOM_INQUIRY","responseType":"ANSWER",
              "content":"성분 안내예요.",
              "sources":[{"itemSeq":"202106092","itemName":"타이레놀정500","sourceName":"e약은요","section":"효능"}],
              "cards":[{"cardType":"CHECK_RESULT","title":"주의할 성분","warnings":null,
                        "rows":[{"label":"아세트아미노펜","value":"간 질환이 있으면 확인하세요.","level":"WARNING"}],
                        "topic":null,"data":null}],
              "actionCard":null,"traceId":"8b82c496965aacf3468b183af98d78af"}}
            """;
    private static final String UNAVAILABLE_BODY = """
            {"success":false,"data":null,"message":"잠시 후 다시 시도해 주세요.","errorCode":"AI_UNAVAILABLE"}
            """;

    private final AtomicReference<String> receivedBody = new AtomicReference<>();
    private final AtomicReference<String> receivedApiKey = new AtomicReference<>();
    private HttpServer fakeAiServer;
    private AiChatClient aiChatClient;

    @BeforeEach
    void setUp() throws IOException {
        fakeAiServer = HttpServer.create(new InetSocketAddress("localhost", 0), 0);
        fakeAiServer.start();
        String baseUrl = "http://localhost:" + fakeAiServer.getAddress().getPort();
        aiChatClient = new AiChatClient(new AiServerClient(new AppProperties(baseUrl, "test-internal-key", null)));
    }

    @AfterEach
    void tearDown() {
        fakeAiServer.stop(0);
    }

    @Test
    @DisplayName("CHT-06: payload를 camelCase JSON으로 보내고 답변·출처·카드를 읽는다")
    void chat() {
        respond(200, REPLY_BODY);

        AiChatResponse reply = aiChatClient.chat(request(), null);

        assertThat(receivedApiKey.get()).isEqualTo("test-internal-key");
        assertThat(receivedBody.get())
            .contains("name=\"payload\"", "\"sessionId\":120", "\"topic\":\"SYMPTOM\"", "\"content\":\"머리가 아파요\"",
                "\"birthDate\":\"1954-03-02\"", "\"now\":\"2026-12-24T13:20:00+09:00\"")
            .doesNotContain("name=\"image\"");
        assertThat(reply.responseType()).isEqualTo(ChatResponseType.ANSWER);
        assertThat(reply.sources()).extracting(ChatSource::sourceName).containsExactly("e약은요");
        assertThat(reply.cards().getFirst()).containsEntry("cardType", "CHECK_RESULT").containsKey("rows");
    }

    @Test
    @DisplayName("CHT-06: 사진은 image 파일로 보낸다")
    void chatWithImage() {
        respond(200, REPLY_BODY);

        aiChatClient.chat(request(), new ChatImage(new byte[] {1, 2, 3}, MediaType.IMAGE_PNG));

        assertThat(receivedBody.get())
            .contains("name=\"image\"", "filename=\"image\"", "Content-Type: image/png");
    }

    @Test
    @DisplayName("CHT-02: AI 서버가 503이면 AI_UNAVAILABLE")
    void aiUnavailable() {
        respond(503, UNAVAILABLE_BODY);

        assertThatThrownBy(() -> aiChatClient.chat(request(), null))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode")
            .isEqualTo(ErrorCode.AI_UNAVAILABLE);
    }

    @Test
    @DisplayName("CHT-02: AI 서버가 꺼져 있으면 AI_UNAVAILABLE")
    void aiServerDown() {
        fakeAiServer.stop(0);

        assertThatThrownBy(() -> aiChatClient.chat(request(), null))
            .isInstanceOf(BusinessException.class)
            .extracting("errorCode")
            .isEqualTo(ErrorCode.AI_UNAVAILABLE);
    }

    private static AiChatRequest request() {
        AiChatRequest.Profile profile = new AiChatRequest.Profile(
            LocalDate.of(1954, 3, 2), false, false, List.of(), List.of(), List.of());
        return new AiChatRequest(120L, ChatTopic.SYMPTOM, "머리가 아파요", List.of(),
            new AiChatRequest.Context(OffsetDateTime.parse("2026-12-24T13:20:00+09:00"), profile,
                List.of(), List.of(), List.of()));
    }

    private void respond(int status, String body) {
        fakeAiServer.createContext("/ai/v1/chat", exchange -> {
            receivedApiKey.set(exchange.getRequestHeaders().getFirst("X-Internal-Api-Key"));
            receivedBody.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            try (OutputStream responseBody = exchange.getResponseBody()) {
                responseBody.write(bytes);
            }
        });
    }
}
