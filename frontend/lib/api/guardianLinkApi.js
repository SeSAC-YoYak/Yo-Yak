import { apiClient } from "./client";

// GDN-04 내 보호자 연결 상태 → { asPatient, asGuardian }
// 설정(SCR-070)의 연결 상태 표시에 쓴다. 보호자 연결 화면(SCR-072)의 나머지 API는 보호자 담당이 추가한다.
export async function getMyGuardianLinks() {
  return apiClient.get("/api/v1/guardian/links/me");
}

// GDN-01 내 초대 코드 → { code, isFixed, expiresAt, canShareWithGuardian }
export async function getMyInviteCode() {
  return apiClient.get("/api/v1/me/invite-code");
}

// GDN-02 초대 코드 새로 만들기 (Should) → { code, isFixed, expiresAt }
export async function createInviteCode() {
  return apiClient.post("/api/v1/me/invite-code");
}

// GDN-03 보호자 연결 (받은 초대 코드 입력) → { linkId, patient: { name }, connectedAt }
export async function connectGuardianLink(inviteCode) {
  return apiClient.post("/api/v1/guardian/links", { inviteCode });
}

// GDN-05 보호자 연결 해제 → { linkId, linkStatus, disconnectedAt }
export async function disconnectGuardianLink(linkId) {
  return apiClient.delete(`/api/v1/guardian/links/${linkId}`);
}

// GDN-06 ○○ 님 복약 현황 → { patient, statusCard, weeklyAdherence, health, medications }
export async function getGuardianDashboard() {
  return apiClient.get("/api/v1/guardian/dashboard");
}

// GDN-07 알림 한 번 더 → { alarmId, deliverAt }
export async function nudgePatient(slotId) {
  return apiClient.post("/api/v1/guardian/nudge", { slotId });
}

// GDN-08 복약자 날짜별 약 복용 상세 (이번 주 일~토만) → { patient, date, summary, prevDate, nextDate, slots, ... }
export async function getGuardianDayRecord(date) {
  return apiClient.get(`/api/v1/guardian/records/${date}`);
}
