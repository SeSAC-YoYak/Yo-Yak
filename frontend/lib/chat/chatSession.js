/**
 * 지금 보고 있는 상담 세션을 기억한다.
 * - 세션 ID만 sessionStorage에 둔다 (새로 고침·탭 이동 뒤 CHT-03으로 다시 불러오기).
 *   상담 내용·건강 정보는 브라우저 저장소에 쓰지 않는다 (코드 컨벤션 8번: 상담 원문 저장 금지).
 * - 인사 문구와 확인 카드 내용(payload)은 메모리에만 둔다. CHT-03은 카드 상태만 주므로,
 *   앱을 닫지 않고 다른 탭에 다녀온 경우에만 카드 내용을 다시 보여줄 수 있다.
 */
const SESSION_KEY = "yoyak.chat.sessionId";

const sessionInfoCache = new Map();
const actionCardCache = new Map();

export function loadStoredSessionId() {
  try {
    const value = window.sessionStorage.getItem(SESSION_KEY);
    return value ? Number(value) : null;
  } catch {
    return null;
  }
}

export function storeSessionId(sessionId) {
  try {
    window.sessionStorage.setItem(SESSION_KEY, String(sessionId));
  } catch {
    // 저장소를 못 쓰면 새로 고침 때 상담 홈부터 다시 시작한다
  }
}

export function clearStoredSession() {
  try {
    window.sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // 위와 같음
  }
  sessionInfoCache.clear();
  actionCardCache.clear();
}

export function cacheSessionInfo(sessionId, info) {
  sessionInfoCache.set(sessionId, info);
}

export function getCachedSessionInfo(sessionId) {
  return sessionInfoCache.get(sessionId) ?? null;
}

export function cacheActionCard(actionCard, createdAt) {
  if (actionCard?.actionId) {
    actionCardCache.set(actionCard.actionId, { actionCard, createdAt });
  }
}

export function getCachedActionCard(actionId) {
  return actionCardCache.get(actionId) ?? null;
}
