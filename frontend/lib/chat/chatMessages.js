import { ACTION_EXPIRE_MS, ACTION_STATUS } from "./chatConstants";
import { cacheActionCard, getCachedActionCard } from "./chatSession";

/**
 * 화면에서 쓰는 메시지 모양으로 바꾼다.
 * { key, messageId, role, content, responseType, sources, cards, actionCard, createdAt, ... }
 */

function toTime(value) {
  const time = value ? new Date(value).getTime() : NaN;
  return Number.isNaN(time) ? Date.now() : time;
}

// CHT-02 reply → 답변 메시지
export function fromReply(reply) {
  const createdAt = Date.now();
  cacheActionCard(reply.actionCard, createdAt);
  return {
    key: `m${reply.messageId}`,
    messageId: reply.messageId,
    role: "ASSISTANT",
    responseType: reply.responseType,
    content: reply.content ?? "",
    sources: reply.sources ?? [],
    cards: reply.cards ?? [],
    actionCard: reply.actionCard ?? null,
    createdAt,
  };
}

/**
 * CHT-03 messages[] → 메시지 목록 + 카드 상태.
 * CHT-03 ASSISTANT 메시지에는 카드 상태(action)만 온다. 카드 내용은 같은 앱 안에서 받아 둔 것이 있을 때만 다시 보여준다.
 */
export function fromHistory(messages = []) {
  const actionStates = {};
  const items = messages.map((message) => {
    const base = {
      key: `m${message.messageId}`,
      messageId: message.messageId,
      role: message.role,
      content: message.content ?? "",
      createdAt: toTime(message.createdAt),
    };
    if (message.role !== "ASSISTANT") return base;

    const action = message.action ?? null;
    const cached = action ? getCachedActionCard(action.actionId) : null;
    const actionCard = message.actionCard ?? cached?.actionCard ?? null;
    if (action) {
      const status = action.actionStatus ?? ACTION_STATUS.PENDING;
      actionStates[action.actionId] = {
        status:
          status === ACTION_STATUS.PENDING && !actionCard ? ACTION_STATUS.UNAVAILABLE : status,
      };
    }
    return {
      ...base,
      responseType: message.responseType,
      sources: message.sources ?? [],
      cards: message.cards ?? [],
      actionCard: actionCard ?? (action ? { ...action, isSummaryOnly: true } : null),
      // 카드 만료(10분)는 카드를 만든 때 기준. 받아 둔 시각이 있으면 그것을 쓴다
      createdAt: cached?.createdAt ?? base.createdAt,
    };
  });
  return { items, actionStates };
}

// 정책정의서 4번: 만든 지 10분이 지난 카드는 만료 (12/14)
export function isActionExpired(message, now) {
  return now - message.createdAt >= ACTION_EXPIRE_MS;
}
