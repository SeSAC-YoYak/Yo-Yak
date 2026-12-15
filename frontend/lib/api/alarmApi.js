import { apiClient } from "./client";

// ALM-01 받을 알림 (30초 폴링) → { alarms, pollIntervalSeconds }
export async function getPendingAlarms() {
  return apiClient.get("/api/v1/alarms/pending");
}

// ALM-02 미루기 → { alarmId, nextAlarmAt, nextAlarmStep }
export async function snoozeAlarm(alarmId) {
  return apiClient.post(`/api/v1/alarms/${alarmId}/snooze`);
}

// ALM-04 띄운 뒤 전달 완료 기록
export async function markAlarmDisplayed(alarmId) {
  return apiClient.post(`/api/v1/alarms/${alarmId}/displayed`);
}
