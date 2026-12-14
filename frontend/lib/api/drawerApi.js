import { apiClient } from "./client";

// 약 서랍 (SCR-040·041). '필요할 때만' 약 기록(DOS-02)은 todayApi.recordAsNeededDose(id, "DRAWER")를 쓴다.

// DRW-01 약 서랍 조회 (처방약·일반의약품·영양제, 경고 요약)
export async function getDrawer() {
  return apiClient.get("/api/v1/medications");
}

// DRW-02 약 상세 조회
export async function getMedicationDetail(medicationId) {
  return apiClient.get(`/api/v1/medications/${encodeURIComponent(medicationId)}`);
}

// DRW-03 영양제 탭 요약 (성분 합계·약 주의·원재료 알레르기)
export async function getSupplementSummary() {
  return apiClient.get("/api/v1/supplements/summary");
}

// DRW-04 지난 약 목록 (Should). type: PRESCRIPTION / OTC / SUPPLEMENT, 없으면 전체
export async function getPastMedications({ type, limit } = {}) {
  const search = new URLSearchParams();
  if (type) search.set("type", type);
  if (limit) search.set("limit", String(limit));
  const query = search.toString();
  return apiClient.get(`/api/v1/medications/past${query ? `?${query}` : ""}`);
}

// DRW-05 지난 약 다시 먹기 (Should). REG-07 확인 토큰이 있어야 한다.
export async function restartMedication(medicationId, body) {
  return apiClient.post(`/api/v1/medications/${encodeURIComponent(medicationId)}/restart`, body);
}
