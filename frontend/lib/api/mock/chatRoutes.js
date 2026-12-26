// 목 서버 라우트 (영역별). 형식: [method, "/api/v1/path/:param", handler]
// handler는 core.js의 withAccount(({ state, token, account, body, params }) => ok(...)) 로 만든다.
//
// 상담(CHT-01~05) 목 응답. 답변은 모두 "(예시)" 문구이고 실제 복약 안내가 아니다.
// 상태는 account.chat = { nextId, sessions: { [sessionId]: { topic, messages[] } }, actions: { [actionId]: {...} } }
// 시험용 낱말: "가슴"·"숨" → 119 안내 / "등록" → [약 추가하기] / "진단"·"용량" → 거절 / "모르" → 근거 없음
//              "오류" → 503 / "느리게" → 시간 초과 / 주제와 다른 낱말(예: 기록 주제에서 "같이") → 주제 바꾸기

import { INVALID_INPUT, MINUTE, fail, kstDateString, ok, saveAccount, withAccount } from "./core";

const TOPICS = ["MANAGE_MED", "RECORD_DOSE", "COMBINATION", "EXTRA_DOSE", "SYMPTOM", "OTHER"];
const ACTION_EXPIRE_MS = 10 * MINUTE;

const SESSION_NOT_FOUND = () => fail(404, "CHAT_SESSION_NOT_FOUND", "상담을 다시 시작해 주세요.");
const ACTION_NOT_FOUND = () => fail(404, "ACTION_NOT_FOUND", "내용을 찾을 수 없어요.");
const ACTION_ALREADY_DECIDED = () => fail(409, "ACTION_ALREADY_DECIDED", "이미 처리했어요.");

const EXAMPLE_SOURCE = {
  itemSeq: "000000000",
  itemName: "예시 약",
  sourceName: "식약처 허가정보 (예시)",
  section: "주의사항",
};

const GREETINGS = {
  MANAGE_MED: "바꾸거나 그만 먹을 약과 내용을 말씀해 주세요.",
  RECORD_DOSE: "언제 어떤 약을 드셨는지 말씀해 주세요.",
  COMBINATION: "같이 먹을 약 이름을 알려주세요.",
  EXTRA_DOSE: "더 드시려는 약 이름을 알려주세요.",
  SYMPTOM: "어디가 어떻게 불편한지 말씀해 주세요.",
  OTHER: "궁금한 점을 말씀해 주세요.",
};

// 주제와 다른 질문인지 보는 낱말 (예시)
const TOPIC_KEYWORDS = [
  ["같이", "COMBINATION"],
  ["더 먹", "EXTRA_DOSE"],
  ["먹었", "RECORD_DOSE"],
  ["아파", "SYMPTOM"],
];

function getChat(account) {
  return account.chat ?? { nextId: 1, sessions: {}, actions: {} };
}

function countMedications(account) {
  const ids = new Set();
  account.today?.slots.forEach((slot) => slot.items.forEach((item) => ids.add(item.medicationId)));
  account.today?.asNeededMedications.forEach((item) => ids.add(item.medicationId));
  return ids.size;
}

function nowIso() {
  return new Date().toISOString();
}

function isExpired(action) {
  return Date.now() - new Date(action.createdAt).getTime() >= ACTION_EXPIRE_MS;
}

function currentStatus(action) {
  return action.actionStatus === "PENDING" && isExpired(action) ? "EXPIRED" : action.actionStatus;
}

// ---- 확인 카드 예시 (payload 종류별 before·after, CHT-06) ----
function findRecordTarget(account) {
  const slots = account.today?.slots ?? [];
  return slots.find((slot) =>
    slot.items.some((item) => !["TAKEN", "NOT_TAKEN"].includes(item.doseStatus)),
  );
}

function buildActionCard(account, topic, content) {
  const hhmm = new Date(Date.now() + 9 * 60 * MINUTE).toISOString().slice(11, 16);

  if (topic === "RECORD_DOSE" && /깜빡|못 먹/.test(content)) {
    const missed = account.today?.pastMissed?.[0];
    return {
      actionType: "CORRECT_DOSE",
      medicationId: null,
      title: "(예시) 어제 저녁 기록을 바꿀까요?",
      payload: {
        doseRecordIds: missed ? [missed.doseRecordId] : [],
        slotDate: missed?.slotDate ?? kstDateString(-1),
        before: { doseStatus: missed?.doseStatus ?? "MISSED" },
        after: { doseStatus: "NOT_TAKEN" },
      },
      warnings: [],
    };
  }
  if (topic === "RECORD_DOSE") {
    const slot = findRecordTarget(account);
    const items = slot?.items.filter((item) => item.doseStatus !== "TAKEN") ?? [];
    return {
      actionType: "RECORD_DOSE",
      medicationId: items[0]?.medicationId ?? null,
      title: `(예시) ${items.map((item) => item.displayName).join(", ") || "예시 약"}을 먹은 것으로 기록할까요?`,
      payload: {
        slotId: slot?.slotId ?? null,
        doseRecordIds: items.map((item) => item.doseRecordId),
        before: { doseStatus: items[0]?.doseStatus ?? "SCHEDULED" },
        after: { doseStatus: "TAKEN", takenAt: hhmm },
      },
      warnings: [],
    };
  }
  if (topic === "MANAGE_MED" && /그만|중단|안 먹/.test(content)) {
    return {
      actionType: "STOP_MEDICATION",
      medicationId: 1,
      title: "(예시) 예시 약을 중단으로 기록할까요?",
      payload: {
        before: { medicationStatus: "ACTIVE" },
        after: { medicationStatus: "STOPPED", stoppedAt: kstDateString(1) },
      },
      warnings: [],
    };
  }
  if (topic === "MANAGE_MED") {
    return {
      actionType: "UPDATE_MEDICATION",
      medicationId: 1,
      title: "(예시) 예시 약의 복용 시간을 바꿀까요?",
      payload: {
        before: { slotType: "DINNER", timingType: "AFTER_MEAL", doseAmount: 1, doseUnit: "정" },
        after: { slotType: "BREAKFAST", timingType: "AFTER_MEAL", doseAmount: 1, doseUnit: "정" },
      },
      warnings: [
        {
          warningType: "DAILY_MAX",
          title: "(예시) 경고 표시 자리",
          message: "카드에 보여줄 주의가 있으면 여기에 나와요.",
        },
      ],
    };
  }
  if (topic === "SYMPTOM" && /먹고|먹은 뒤|먹은 후/.test(content)) {
    // 최종 목업의 부작용 의심 기록 카드 (CHT-04 명세에는 없음)
    return {
      actionType: "REPORT_SIDE_EFFECT",
      medicationId: 1,
      title: "(예시) 진료 때 보여드릴 수 있게 기록해 둘까요?",
      payload: {
        after: {
          symptom: "예시 증상",
          occurredAt: "오늘 오전",
          relatedMedicationNames: ["예시 약"],
        },
      },
      warnings: [],
    };
  }
  return null;
}

// ---- 답변 예시 ----
function buildReply(account, session, content, hasImage) {
  const photoNote = hasImage ? "\n(예시) 사진에서 약 이름을 읽었다고 가정한 답변이에요." : "";

  if (/가슴|숨/.test(content)) {
    return {
      responseType: "EMERGENCY",
      content: "(예시) 응급 상황일 수 있어요. 이럴 때는 약 정보를 안내하지 않아요.",
      sources: [],
      cards: [{ cardType: "EMERGENCY" }],
    };
  }
  if (/등록/.test(content)) {
    return {
      responseType: "REFUSAL",
      content:
        "상담에서는 새 약을 등록하지 않아요. 약 추가하기에서 약봉투 사진이나 이름 검색으로 등록해 주세요.",
      sources: [],
      cards: [{ cardType: "ADD_MEDICATION" }],
    };
  }
  if (/진단|무슨 병|용량|줄여/.test(content)) {
    return {
      responseType: "REFUSAL",
      content:
        "(예시) 진단과 처방약 용량 조절은 제가 판단할 수 없어요. 의사·약사에게 물어봐 주세요.",
      sources: [],
      cards: [],
    };
  }
  const otherTopic = TOPIC_KEYWORDS.find(
    ([keyword, topic]) => content.includes(keyword) && topic !== session.topic,
  )?.[1];
  if (otherTopic && session.topic !== "OTHER" && session.topic !== "MANAGE_MED") {
    return {
      responseType: "OFF_TOPIC",
      content: "이 질문은 다른 주제에서 물어볼 수 있어요. 주제를 바꿔서 다시 물어봐 주세요.",
      sources: [],
      cards: [{ cardType: "TOPIC_SWITCH", topic: otherTopic }],
    };
  }
  if (/모르/.test(content)) {
    return { responseType: "NO_EVIDENCE", content: "", sources: [], cards: [] };
  }

  const actionCard = buildActionCard(account, session.topic, content);
  if (actionCard) {
    return {
      responseType: "ACTION_CARD",
      content: `바꿀 내용을 확인해 주세요.${photoNote}`,
      sources: [],
      cards: [],
      actionCard,
    };
  }

  if (session.topic === "COMBINATION") {
    return {
      responseType: "ANSWER",
      content: `(예시 답변) 지금 드시는 약과 비교해 본 결과를 보여주는 자리예요. 참고 정보이니 약사에게 확인해 주세요.${photoNote}`,
      sources: [EXAMPLE_SOURCE],
      cards: [
        {
          cardType: "CHECK_RESULT",
          warnings: [
            {
              warningType: "DUPLICATE_INGREDIENT",
              title: "(예시) 같은 성분이 있어요",
              message: "확인 결과 카드가 이렇게 보여요.",
            },
          ],
        },
      ],
    };
  }
  if (session.topic === "SYMPTOM") {
    // AI 서버 to_card(ai/app/graph/nodes/symptom.py)와 같은 모양: warnings 대신 title·rows
    return {
      responseType: "ANSWER",
      content: `(예시 답변) 증상에 맞는 일반의약품 성분을 보여주는 자리예요. 참고 정보이니 약사에게 확인해 주세요.${photoNote}`,
      sources: [EXAMPLE_SOURCE],
      cards: [
        {
          cardType: "CHECK_RESULT",
          title: "주의할 성분",
          rows: [
            {
              label: "(예시) 성분 가",
              value: "성분별 주의할 점이 이렇게 보여요.",
              level: "WARNING",
            },
          ],
        },
      ],
    };
  }
  return {
    responseType: "ANSWER",
    content: `(예시 답변) '${content}'에 대한 답변이 출처와 함께 이 자리에 나와요. 참고 정보이니 약사에게 확인해 주세요.${photoNote}`,
    sources: [EXAMPLE_SOURCE],
    cards: [],
  };
}

function readContent(body) {
  if (body instanceof FormData) {
    return { content: String(body.get("content") ?? ""), image: body.get("image") };
  }
  return { content: String(body?.content ?? ""), image: null };
}

function toHistoryMessage(message, chat) {
  if (message.role !== "ASSISTANT") return message;
  const action = message.actionId ? chat.actions[message.actionId] : null;
  const { actionId, ...rest } = message;
  return {
    ...rest,
    action: action
      ? { actionId, actionType: action.actionType, actionStatus: currentStatus(action) }
      : undefined,
  };
}

function applyRecordDose(account, action, edits) {
  const fixture = account.today;
  if (!fixture) return { account, result: { doseRecordIds: [], medicationIds: [] } };
  const ids = action.payload.doseRecordIds ?? [];
  const items = fixture.slots
    .flatMap((slot) => slot.items)
    .filter((item) => ids.includes(item.doseRecordId));
  if (items.some((item) => item.doseStatus === "MISSED")) return { error: ACTION_NOT_FOUND() };
  if (items.length > 0 && items.every((item) => item.doseStatus === "TAKEN")) {
    return { error: fail(409, "ALREADY_RECORDED", "이미 기록했어요.") };
  }
  const takenAt = edits?.takenAt ?? action.payload.after.takenAt;
  const slots = fixture.slots.map((slot) => ({
    ...slot,
    items: slot.items.map((item) =>
      ids.includes(item.doseRecordId)
        ? { ...item, doseStatus: "TAKEN", takenAt: `${kstDateString()}T${takenAt}:00+09:00` }
        : item,
    ),
  }));
  return {
    account: { ...account, today: { ...fixture, slots } },
    result: { doseRecordIds: ids, medicationIds: [] },
  };
}

function applyCorrectDose(account, action, edits) {
  const fixture = account.today;
  const ids = action.payload.doseRecordIds ?? [];
  if (!fixture || ids.length === 0)
    return { account, result: { doseRecordIds: [], medicationIds: [] } };
  const doseStatus = edits?.doseStatus ?? action.payload.after.doseStatus;
  return {
    account: {
      ...account,
      today: {
        ...fixture,
        pastMissed: fixture.pastMissed.filter((item) => !ids.includes(item.doseRecordId)),
      },
    },
    result: { doseRecordIds: ids, medicationIds: [], doseStatus },
  };
}

export const CHAT_ROUTES = [
  // CHT-01 상담 시작
  [
    "POST",
    "/api/v1/chat/sessions",
    withAccount(({ state, token, account, body }) => {
      if (!TOPICS.includes(body?.topic)) return INVALID_INPUT();
      const chat = getChat(account);
      const sessionId = chat.nextId;
      // 새 세션을 시작하면 이전 세션의 확인 카드는 만료 (CHT-04 '확인 필요' 예시 처리)
      const actions = Object.fromEntries(
        Object.entries(chat.actions).map(([id, action]) => [
          id,
          action.actionStatus === "PENDING" ? { ...action, actionStatus: "EXPIRED" } : action,
        ]),
      );
      const nextChat = {
        nextId: sessionId + 1,
        sessions: { ...chat.sessions, [sessionId]: { topic: body.topic, messages: [] } },
        actions,
      };
      saveAccount(state, token, { ...account, chat: nextChat });
      return ok(
        {
          sessionId,
          topic: body.topic,
          greeting: `드시는 약 ${countMedications(account)}개와 건강 정보를 알고 있어요. ${GREETINGS[body.topic]}`,
          scopeNotice: "진단과 처방약 용량 조절은 답하지 않아요. 이름·연락처는 가리고 보내요.",
          expiresAt: new Date(Date.now() + 365 * 24 * 60 * MINUTE).toISOString(),
        },
        "상담을 시작했어요.",
        201,
      );
    }),
  ],

  // CHT-02 메시지 보내기
  [
    "POST",
    "/api/v1/chat/sessions/:sessionId/messages",
    withAccount(async ({ state, token, account, body, params }) => {
      const chat = getChat(account);
      const session = chat.sessions[params.sessionId];
      if (!session) return SESSION_NOT_FOUND();
      const { content, image } = readContent(body);
      const trimmed = content.trim();
      if (trimmed.length < 1 || trimmed.length > 500) return INVALID_INPUT();
      if (image && typeof image === "object" && !["image/jpeg", "image/png"].includes(image.type)) {
        return fail(400, "INVALID_IMAGE", "사진 파일(JPG, PNG)만 올릴 수 있어요.");
      }
      if (/오류/.test(trimmed)) return fail(503, "AI_UNAVAILABLE", "잠시 후 다시 시도해 주세요.");
      if (/느리게/.test(trimmed)) {
        await new Promise((resolve) => setTimeout(resolve, 25000));
        return fail(503, "AI_UNAVAILABLE", "잠시 후 다시 시도해 주세요.");
      }

      const reply = buildReply(account, session, trimmed, Boolean(image));
      let nextId = chat.nextId;
      const userMessageId = nextId++;
      const messageId = nextId++;
      let actions = chat.actions;
      let actionCard = null;
      if (reply.actionCard) {
        const actionId = nextId++;
        // 같은 세션에서 새 카드가 나오면 이전 카드는 만료 (CHT-04, 12/14)
        actions = Object.fromEntries(
          Object.entries(actions).map(([id, action]) => [
            id,
            action.sessionId === Number(params.sessionId) && action.actionStatus === "PENDING"
              ? { ...action, actionStatus: "EXPIRED" }
              : action,
          ]),
        );
        actionCard = { actionId, ...reply.actionCard };
        actions = {
          ...actions,
          [actionId]: {
            ...actionCard,
            sessionId: Number(params.sessionId),
            actionStatus: "PENDING",
            createdAt: nowIso(),
          },
        };
      }
      const createdAt = nowIso();
      const nextSession = {
        ...session,
        messages: [
          ...session.messages,
          { messageId: userMessageId, role: "USER", content: trimmed, createdAt },
          {
            messageId,
            role: "ASSISTANT",
            responseType: reply.responseType,
            content: reply.content,
            sources: reply.sources,
            cards: reply.cards,
            actionId: actionCard?.actionId,
            createdAt,
          },
        ],
      };
      saveAccount(state, token, {
        ...account,
        chat: {
          nextId,
          sessions: { ...chat.sessions, [params.sessionId]: nextSession },
          actions,
        },
      });
      return ok(
        {
          userMessageId,
          reply: {
            messageId,
            responseType: reply.responseType,
            content: reply.content,
            sources: reply.sources,
            cards: reply.cards,
            actionCard,
          },
        },
        "답변했어요.",
      );
    }),
  ],

  // CHT-03 상담 내역 조회
  [
    "GET",
    "/api/v1/chat/sessions/:sessionId/messages",
    withAccount(({ account, params }) => {
      const chat = getChat(account);
      const session = chat.sessions[params.sessionId];
      if (!session) return SESSION_NOT_FOUND();
      // 목 서버 라우터는 쿼리를 넘기지 않아 최근 30개만 돌려준다
      const limit = 30;
      const messages = session.messages.slice(-limit).map((item) => toHistoryMessage(item, chat));
      return ok(
        {
          sessionId: Number(params.sessionId),
          topic: session.topic,
          messages,
          hasMore: session.messages.length > limit,
        },
        "조회했어요.",
      );
    }),
  ],

  // CHT-04 확인 카드 확인
  [
    "POST",
    "/api/v1/chat/actions/:actionId/confirm",
    withAccount(({ state, token, account, body, params }) => {
      const chat = getChat(account);
      const action = chat.actions[params.actionId];
      if (!action) return ACTION_NOT_FOUND();
      if (currentStatus(action) !== "PENDING") return ACTION_ALREADY_DECIDED();
      const edits = body?.edits ?? null;
      if (edits?.doseAmount !== undefined && !(edits.doseAmount > 0 && edits.doseAmount <= 3)) {
        // 예시: 1회 3정을 넘으면 허가 용법 초과로 본다
        return fail(
          400,
          "DOSAGE_LIMIT_EXCEEDED",
          "허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요.",
        );
      }

      let nextAccount = account;
      let result = {
        doseRecordIds: [],
        medicationIds: action.medicationId ? [action.medicationId] : [],
      };
      if (action.actionType === "RECORD_DOSE" || action.actionType === "CORRECT_DOSE") {
        const applied =
          action.actionType === "RECORD_DOSE"
            ? applyRecordDose(account, action, edits)
            : applyCorrectDose(account, action, edits);
        if (applied.error) return applied.error;
        nextAccount = applied.account;
        result = applied.result;
      }

      const confirmed = { ...action, actionStatus: "CONFIRMED", edits };
      saveAccount(state, token, {
        ...nextAccount,
        chat: { ...chat, actions: { ...chat.actions, [params.actionId]: confirmed } },
      });
      return ok(
        {
          actionId: Number(params.actionId),
          actionType: action.actionType,
          actionStatus: "CONFIRMED",
          result,
        },
        action.actionType === "RECORD_DOSE" ? "기록했어요." : "저장했어요.",
      );
    }),
  ],

  // CHT-05 확인 카드 거절
  [
    "POST",
    "/api/v1/chat/actions/:actionId/reject",
    withAccount(({ state, token, account, params }) => {
      const chat = getChat(account);
      const action = chat.actions[params.actionId];
      if (!action) return ACTION_NOT_FOUND();
      if (currentStatus(action) !== "PENDING") return ACTION_ALREADY_DECIDED();
      saveAccount(state, token, {
        ...account,
        chat: {
          ...chat,
          actions: { ...chat.actions, [params.actionId]: { ...action, actionStatus: "REJECTED" } },
        },
      });
      return ok(
        { actionId: Number(params.actionId), actionStatus: "REJECTED" },
        "저장하지 않았어요.",
      );
    }),
  ],
];
