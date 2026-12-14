import { apiClient } from "./client";

// SLT-01 복용 체크리스트
export async function getSlot(slotId) {
  return apiClient.get(`/api/v1/slots/${slotId}`);
}

// SLT-02 복용 체크 (식사 여부 포함). alarmId는 알림에서 들어왔을 때만
export async function takeSlot(slotId, { alarmId, mealTaken, doseRecordIds }) {
  return apiClient.post(`/api/v1/slots/${slotId}/take`, {
    ...(alarmId ? { alarmId } : {}),
    mealTaken,
    doseRecordIds,
  });
}
