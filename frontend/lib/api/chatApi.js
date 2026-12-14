import { ApiError, GENERIC_ERROR_MESSAGE, apiClient } from "./client";
import { CHAT_IMAGE_TIMEOUT_MS, CHAT_TIMEOUT_MS } from "@/lib/chat/chatConstants";

// AI 약 상담 (SCR-030). 프론트는 메인 서버만 부른다 (CHT-06 /ai/v1/chat은 메인 서버가 부름).

// CHT-01 상담 시작 (질문 주제 선택)
export async function startChatSession(topic) {
  return apiClient.post("/api/v1/chat/sessions", { topic });
}

function withTimeout(promise, timeoutMs) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(
      () => reject(new ApiError(GENERIC_ERROR_MESSAGE, { status: 0, errorCode: "AI_UNAVAILABLE" })),
      timeoutMs,
    );
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

// CHT-02 상담 메시지 보내기 (multipart: content, image 선택)
// 10초(사진이 있으면 20초) 안에 답이 없으면 실패로 본다 (정책정의서 9번).
export async function sendChatMessage(sessionId, { content, image }) {
  const formData = new FormData();
  formData.append("content", content);
  if (image) {
    formData.append("image", image);
  }
  return withTimeout(
    apiClient.post(`/api/v1/chat/sessions/${sessionId}/messages`, formData),
    image ? CHAT_IMAGE_TIMEOUT_MS : CHAT_TIMEOUT_MS,
  );
}

// CHT-03 상담 내역 조회
export async function getChatMessages(sessionId, { beforeId, limit } = {}) {
  const query = new URLSearchParams();
  if (beforeId) query.set("beforeId", String(beforeId));
  if (limit) query.set("limit", String(limit));
  const queryString = query.toString();
  return apiClient.get(
    `/api/v1/chat/sessions/${sessionId}/messages${queryString ? `?${queryString}` : ""}`,
  );
}

// CHT-04 확인 카드 확인 (저장 반영). body: { edits, durationType, customDays, takenNow } 중 필요한 것만
export async function confirmChatAction(actionId, body = {}) {
  return apiClient.post(`/api/v1/chat/actions/${actionId}/confirm`, body);
}

// CHT-05 확인 카드 거절
export async function rejectChatAction(actionId) {
  return apiClient.post(`/api/v1/chat/actions/${actionId}/reject`);
}
