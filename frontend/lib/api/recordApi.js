import { apiClient } from "./client";

// REC-01 월간 복용 기록 (month: "YYYY-MM", 없으면 이번 달) → { month, summary, days }
export async function getMonthlyRecords(month) {
  const query = month ? `?month=${encodeURIComponent(month)}` : "";
  return apiClient.get(`/api/v1/records${query}`);
}

// REC-02 날짜 상세 기록 (date: "YYYY-MM-DD") → { date, slots, supplements }
export async function getDayRecord(date) {
  return apiClient.get(`/api/v1/records/${date}`);
}
