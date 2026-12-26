package com.yoyak.chat;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.hasSize;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.mockito.BDDMockito.then;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.yoyak.chat.client.AiChatClient;
import com.yoyak.chat.domain.*;
import com.yoyak.chat.dto.AiChatRequest;
import com.yoyak.chat.dto.AiChatResponse;
import com.yoyak.chat.repository.ChatMessageRepository;
import com.yoyak.chat.repository.ChatSessionRepository;
import com.yoyak.common.auth.DeviceTokenAuthenticationFilter;
import com.yoyak.common.exception.BusinessException;
import com.yoyak.common.exception.ErrorCode;
import com.yoyak.config.ClockConfig;
import com.yoyak.device.DeviceTokenProvider;
import com.yoyak.device.DeviceUser;
import com.yoyak.device.DeviceUserRepository;
import com.yoyak.medication.DurationType;
import com.yoyak.medication.Medication;
import com.yoyak.medication.MedicationRepository;
import com.yoyak.medication.MedicationSchedule;
import com.yoyak.medication.MedicationScheduleRepository;
import com.yoyak.medication.MedicationType;
import com.yoyak.medication.RegistrationChannel;
import com.yoyak.medication.SlotType;
import com.yoyak.medication.TimingType;
import jakarta.persistence.EntityManager;
import jakarta.servlet.Filter;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.domain.Limit;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

// 상담 API(CHT-01~03). AI 서버는 가짜로 바꾸고 저장·권한·응답 모양을 확인한다
@SpringBootTest
@Transactional
class ChatApiTest {

    private static final String TOKEN = "chat-api-user-token";
    private static final String OTHER_TOKEN = "chat-api-other-token";
    // 로컬 시드: 타이레놀정500(OTC)
    private static final String OTC_ITEM_SEQ = "202106092";

    @Autowired
    private WebApplicationContext context;

    @Autowired
    @Qualifier("springSecurityFilterChain")
    private Filter springSecurityFilterChain;

    @Autowired
    private DeviceUserRepository deviceUserRepository;

    @Autowired
    private DeviceTokenProvider deviceTokenProvider;

    @Autowired
    private MedicationRepository medicationRepository;

    @Autowired
    private MedicationScheduleRepository medicationScheduleRepository;

    @Autowired
    private ChatSessionRepository chatSessionRepository;

    @Autowired
    private ChatMessageRepository chatMessageRepository;

    @Autowired
    private EntityManager entityManager;

    @MockitoBean
    private AiChatClient aiChatClient;

    private MockMvc mockMvc;
    private DeviceUser user;

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .addFilters(springSecurityFilterChain)
            .defaultResponseCharacterEncoding(StandardCharsets.UTF_8)
            .build();
        user = saveUser(TOKEN);
        saveUser(OTHER_TOKEN);
        Medication medication = medicationRepository.save(Medication.builder()
            .deviceUser(user)
            .medicationType(MedicationType.OTC)
            .itemSeq(OTC_ITEM_SEQ)
            .displayName("타이레놀정500")
            .doseAmount(BigDecimal.ONE)
            .doseUnit("정")
            .dailyFrequency(1)
            .durationType(DurationType.CONTINUOUS)
            .startDate(LocalDate.of(2026, 12, 20))
            .registrationChannel(RegistrationChannel.SEARCH)
            .registeredBy(user)
            .build());
        medicationScheduleRepository.save(
            MedicationSchedule.create(medication, TimingType.AFTER_MEAL, SlotType.LUNCH, 30));
    }

    @Test
    @DisplayName("CHT-01 인사 문구에 먹는 약 개수와 주제별 안내가 들어간다")
    void startSession() throws Exception {
        mockMvc.perform(post("/api/v1/chat/sessions")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"topic\":\"COMBINATION\"}"))
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.message").value("상담을 시작했어요."))
            .andExpect(jsonPath("$.data.sessionId").isNumber())
            .andExpect(jsonPath("$.data.topic").value("COMBINATION"))
            .andExpect(jsonPath("$.data.greeting")
                .value("드시는 약 1개와 건강 정보를 알고 있어요. 같이 먹을 약 이름을 알려주세요."));
    }

    @Test
    @DisplayName("CHT-01 없는 주제는 400 INVALID_INPUT")
    void startSessionWithUnknownTopic() throws Exception {
        mockMvc.perform(post("/api/v1/chat/sessions")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"topic\":\"WEATHER\"}"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
    }

    @Test
    @DisplayName("CHT-02 약·복용 시간을 맥락으로 보내고, 원문이 아니라 마스킹된 문장만 저장한다")
    void sendMessage() throws Exception {
        ChatSession session = saveSession(user, now());
        given(aiChatClient.chat(any(), any())).willReturn(reply("[이름]인데 머리가 아파요"));

        send(TOKEN, session.getId(), "홍길동인데 머리가 아파요")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("답변했어요."))
            .andExpect(jsonPath("$.data.userMessageId").isNumber())
            .andExpect(jsonPath("$.data.reply.responseType").value("ANSWER"))
            .andExpect(jsonPath("$.data.reply.sources[0].sourceName").value("e약은요"))
            .andExpect(jsonPath("$.data.reply.cards[0].title").value("주의할 성분"))
            .andExpect(jsonPath("$.data.reply.actionCard").isEmpty());

        ArgumentCaptor<AiChatRequest> captor = ArgumentCaptor.forClass(AiChatRequest.class);
        then(aiChatClient).should().chat(captor.capture(), any());
        AiChatRequest.MedicationContext medication = captor.getValue().context().medications().getFirst();
        assertThat(medication.itemSeq()).isEqualTo(OTC_ITEM_SEQ);
        assertThat(medication.schedules()).extracting(AiChatRequest.ScheduleContext::slotType)
            .containsExactly(SlotType.LUNCH);

        entityManager.flush();
        entityManager.clear();
        assertThat(messagesOf(session)).extracting(ChatMessage::getContent)
            .containsExactly("답변이에요.", "[이름]인데 머리가 아파요");
        assertThat(messagesOf(session).getFirst().getSources()).extracting(ChatSource::sourceName)
            .containsExactly("e약은요");
    }

    @Test
    @DisplayName("CHT-02 두 번째 메시지에는 앞 대화를 시간 순으로 붙인다")
    void sendMessageWithHistory() throws Exception {
        ChatSession session = saveSession(user, now());
        given(aiChatClient.chat(any(), any())).willReturn(reply("첫 질문"));

        send(TOKEN, session.getId(), "첫 질문");
        send(TOKEN, session.getId(), "둘째 질문");

        ArgumentCaptor<AiChatRequest> captor = ArgumentCaptor.forClass(AiChatRequest.class);
        then(aiChatClient).should(times(2)).chat(captor.capture(), any());
        assertThat(captor.getValue().history()).containsExactly(
            new AiChatRequest.History(ChatRole.USER, "첫 질문"),
            new AiChatRequest.History(ChatRole.ASSISTANT, "답변이에요."));
    }

    @Test
    @DisplayName("CHT-02 AI 서버가 실패하면 503이고 사용자 메시지도 저장하지 않는다")
    void sendMessageWhenAiFails() throws Exception {
        ChatSession session = saveSession(user, now());
        given(aiChatClient.chat(any(), any())).willThrow(new BusinessException(ErrorCode.AI_UNAVAILABLE));

        send(TOKEN, session.getId(), "머리가 아파요")
            .andExpect(status().isServiceUnavailable())
            .andExpect(jsonPath("$.errorCode").value("AI_UNAVAILABLE"));

        assertThat(messagesOf(session)).isEmpty();
    }

    @Test
    @DisplayName("CHT-02 빈 내용과 500자 초과는 400 INVALID_INPUT")
    void sendInvalidContent() throws Exception {
        ChatSession session = saveSession(user, now());

        send(TOKEN, session.getId(), " ").andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
        send(TOKEN, session.getId(), "가".repeat(501)).andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_INPUT"));
        then(aiChatClient).should(never()).chat(any(), any());
    }

    @Test
    @DisplayName("CHT-02 JPG·PNG가 아니면 400 INVALID_IMAGE")
    void sendInvalidImage() throws Exception {
        ChatSession session = saveSession(user, now());

        mockMvc.perform(multipart("/api/v1/chat/sessions/{id}/messages", session.getId())
                .file(new MockMultipartFile("image", "a.gif", "image/gif", new byte[] {1}))
                .param("content", "이 약 뭐예요?")
                .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, TOKEN))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.errorCode").value("INVALID_IMAGE"));
    }

    @Test
    @DisplayName("CHT-02·03 다른 사용자의 세션은 403, 없거나 보관 기간이 지난 세션은 404")
    void sessionAccess() throws Exception {
        ChatSession session = saveSession(user, now());
        ChatSession expired = saveSession(user, now().minusYears(1).minusDays(1));

        send(OTHER_TOKEN, session.getId(), "안녕하세요").andExpect(status().isForbidden())
            .andExpect(jsonPath("$.errorCode").value("FORBIDDEN"));
        history(OTHER_TOKEN, session.getId(), "").andExpect(status().isForbidden());
        history(TOKEN, 0L, "").andExpect(status().isNotFound())
            .andExpect(jsonPath("$.errorCode").value("CHAT_SESSION_NOT_FOUND"))
            .andExpect(jsonPath("$.message").value("상담을 다시 시작해 주세요."));
        history(TOKEN, expired.getId(), "").andExpect(status().isNotFound());
    }

    @Test
    @DisplayName("CHT-03 시간 순으로 돌려주고, limit보다 많으면 hasMore, beforeId로 이전 메시지를 읽는다")
    void getMessages() throws Exception {
        ChatSession session = saveSession(user, now());
        ChatMessage first = chatMessageRepository.save(ChatMessage.user(session, "하나", "GENERAL", now()));
        ChatMessage second = chatMessageRepository.save(ChatMessage.assistant(
            session, "둘", ChatResponseType.ANSWER, List.of(), null, now()));
        ChatMessage third = chatMessageRepository.save(ChatMessage.user(session, "셋", "GENERAL", now()));

        history(TOKEN, session.getId(), "?limit=2")
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.topic").value("SYMPTOM"))
            .andExpect(jsonPath("$.data.messages", hasSize(2)))
            .andExpect(jsonPath("$.data.messages[0].messageId").value(second.getId()))
            .andExpect(jsonPath("$.data.messages[0].responseType").value("ANSWER"))
            .andExpect(jsonPath("$.data.messages[1].messageId").value(third.getId()))
            .andExpect(jsonPath("$.data.messages[1].responseType").doesNotExist())
            .andExpect(jsonPath("$.data.hasMore").value(true));

        history(TOKEN, session.getId(), "?limit=2&beforeId=" + second.getId())
            .andExpect(jsonPath("$.data.messages", hasSize(1)))
            .andExpect(jsonPath("$.data.messages[0].messageId").value(first.getId()))
            .andExpect(jsonPath("$.data.hasMore").value(false));

        history(TOKEN, session.getId(), "?limit=101").andExpect(status().isBadRequest());
    }

    private DeviceUser saveUser(String token) {
        return deviceUserRepository.save(DeviceUser.create(deviceTokenProvider.hash(token)));
    }

    private ChatSession saveSession(DeviceUser owner, OffsetDateTime startedAt) {
        return chatSessionRepository.save(ChatSession.start(owner, ChatTopic.SYMPTOM, startedAt));
    }

    private List<ChatMessage> messagesOf(ChatSession session) {
        return chatMessageRepository.findByChatSessionIdAndIdLessThanOrderByIdDesc(
            session.getId(), Long.MAX_VALUE, Limit.unlimited());
    }

    private ResultActions send(String token, Long sessionId, String content) throws Exception {
        return mockMvc.perform(multipart("/api/v1/chat/sessions/{id}/messages", sessionId)
            .param("content", content)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token));
    }

    private ResultActions history(String token, Long sessionId, String query) throws Exception {
        return mockMvc.perform(get("/api/v1/chat/sessions/" + sessionId + "/messages" + query)
            .header(DeviceTokenAuthenticationFilter.DEVICE_TOKEN_HEADER, token));
    }

    private static OffsetDateTime now() {
        return OffsetDateTime.now(ClockConfig.KST);
    }

    private static AiChatResponse reply(String maskedContent) {
        return new AiChatResponse(maskedContent, "SYMPTOM_INQUIRY", ChatResponseType.ANSWER, "답변이에요.",
            List.of(new ChatSource(OTC_ITEM_SEQ, "타이레놀정500", "e약은요", "효능")),
            List.of(Map.of("cardType", "CHECK_RESULT", "title", "주의할 성분")),
            null);
    }
}
