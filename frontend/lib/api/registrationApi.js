import { apiClient } from "./client";

// 약 등록 흐름 (SCR-010~017). 대신 등록이면 targetUserId에 부모님 ID, 본인 등록이면 null.

function toQuery(params) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  });
  const query = search.toString();
  return query ? `?${query}` : "";
}

// REG-01 약봉투 사진 인식. image는 기기에서 잘라 가린 사진(Blob)만 보낸다. 원본은 올리지 않는다.
export async function recognizePrescription({ image, targetUserId = null }) {
  const formData = new FormData();
  formData.append("image", image, "envelope.jpg");
  if (targetUserId) {
    formData.append("targetUserId", String(targetUserId));
  }
  return apiClient.post("/api/v1/prescriptions/recognize", formData);
}

// REG-02 작성 중 등록 조회 → { draft } (없으면 draft null)
export async function getRegistrationDraft(targetUserId = null) {
  return apiClient.get(`/api/v1/registration-drafts${toQuery({ targetUserId })}`);
}

// REG-03 작성 중 등록 저장 (작성자·대상 조합당 1건, 덮어씀) → { draftId, expiresAt }
export async function saveRegistrationDraft({
  targetUserId = null,
  draftSource,
  currentStep,
  draftJson,
}) {
  return apiClient.put("/api/v1/registration-drafts", {
    targetUserId,
    draftSource,
    currentStep,
    draftJson,
  });
}

// REG-04 임시 저장 취소
export async function deleteRegistrationDraft(draftId) {
  return apiClient.delete(`/api/v1/registration-drafts/${draftId}`);
}

// REG-05 의약품 이름 검색. type: OTC(이름 검색 등록) / ALL(약봉투 확인에서 처방약 교체)
export async function searchDrugs({ q, type = "OTC", limit }) {
  return apiClient.get(`/api/v1/drugs/search${toQuery({ q, type, limit })}`);
}

// REG-06 일반의약품 확인 (제품명·성분·허가 용법 범위)
export async function getDrugForRegistration(itemSeq, targetUserId = null) {
  return apiClient.get(`/api/v1/drugs/${encodeURIComponent(itemSeq)}${toQuery({ targetUserId })}`);
}

// REG-07 등록 전 확인 → SAF-01 결과 + safetyCheckToken(30분)
export async function checkSafety({ targetUserId = null, candidateItemSeqs }) {
  return apiClient.post("/api/v1/medications/safety-check", {
    targetUserId,
    candidateItemSeqs,
  });
}

// MED-01 알림 미리보기 (저장하지 않음)
export async function previewSchedule({
  targetUserId = null,
  schedules,
  durationType,
  customDays,
  firstDoseSlot,
}) {
  return apiClient.post("/api/v1/medications/preview", {
    targetUserId,
    schedules,
    durationType,
    customDays: customDays ?? null,
    firstDoseSlot: firstDoseSlot ?? null,
  });
}

// MED-02 약 등록 (마지막 저장). 성공하면 서버가 작성 중 등록(draftId)을 지운다.
export async function registerMedications(body) {
  return apiClient.post("/api/v1/medications", body);
}
