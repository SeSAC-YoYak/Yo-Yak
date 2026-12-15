import { apiClient } from "./client";

// ME-01 내 정보 → { name, birthDate, phone, onboardingStep, isOnboarded, mealTimes, alarmEnabled }
export async function getMe() {
  return apiClient.get("/api/v1/me");
}

// ME-02 휴대폰 번호 저장. 빈 문자열이면 삭제
export async function updateProfile(phone) {
  return apiClient.put("/api/v1/me/profile", { phone });
}

// ME-03 탈퇴 (내 데이터 모두 삭제). 성공하면 기기 토큰을 지우고 시작 화면으로
export async function deleteMe() {
  return apiClient.delete("/api/v1/me");
}

// SET-01 알림 켜기·끄기
export async function updateNotificationSettings(alarmEnabled) {
  return apiClient.patch("/api/v1/me/notification-settings", { alarmEnabled });
}
