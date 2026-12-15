import { apiClient } from "./client";

// HLT-01 내 건강 정보 → { drugAllergies, foodAllergies, diseases, surgeries, isPregnant, isLactating, healthCheckedAt, guardianName }
export async function getMyHealth() {
  return apiClient.get("/api/v1/me/health");
}

// HLT-02 내 건강 정보 수정 (보낸 목록이 통째로 저장됨, 요청 구조는 ONB-03 health와 같음)
export async function updateMyHealth(health) {
  return apiClient.put("/api/v1/me/health", health);
}

// HLT-03 시술·수술 일정 목록 → { procedures }
export async function getProcedures() {
  return apiClient.get("/api/v1/procedures");
}

// HLT-04 시술·수술 일정 등록 → { procedureId }
export async function createProcedure(procedure) {
  return apiClient.post("/api/v1/procedures", procedure);
}

// HLT-05 응급 정보 카드 → { name, birthDate, allergies, medications, supplements, diseases, guardian }
export async function getEmergencyCard() {
  return apiClient.get("/api/v1/me/emergency-card");
}

// DRW-01 약 서랍 조회 (SCR-074에서 멈출 약을 고를 때 씀).
// 약 서랍 담당의 API 파일이 생기면 그 함수를 쓰고 여기서는 지운다.
export async function getMyMedicationsForHold() {
  return apiClient.get("/api/v1/medications");
}
