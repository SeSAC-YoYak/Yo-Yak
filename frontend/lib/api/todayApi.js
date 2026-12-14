import { apiClient } from "./client";

// TDY-01 오늘 화면
export async function getToday() {
  return apiClient.get("/api/v1/today");
}

// DOS-01 지난 미복용 정정. result: TAKEN(먹었어요) / NOT_TAKEN(못 먹었어요)
export async function correctDose(doseRecordId, result) {
  return apiClient.post(`/api/v1/doses/${doseRecordId}/correct`, { result });
}

// DOS-02 '필요할 때만' 약 먹은 것 기록. checkedVia: TODAY / DRAWER
export async function recordAsNeededDose(medicationId, checkedVia = "TODAY") {
  return apiClient.post(`/api/v1/medications/${medicationId}/doses`, { checkedVia });
}
