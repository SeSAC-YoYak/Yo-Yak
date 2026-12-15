import { apiClient } from "./client";

// 약관 버전 (ONB-01 termsVersion). 약관 내용이 바뀌면 올린다.
export const TERMS_VERSION = "v1";

// DEV-01 기기 계정 만들기 → { deviceToken, onboardingStep }
export async function createDevice() {
  return apiClient.post("/api/v1/devices");
}

// ONB-01 동의·기본 정보 → { onboardingStep: 1 }
export async function saveConsent({ consents, name, birthDate }) {
  return apiClient.post("/api/v1/onboarding/consent", {
    termsVersion: TERMS_VERSION,
    consents,
    name,
    birthDate,
  });
}

// ONB-02 식사·취침 시간 → { onboardingStep: 2, regeneratedSlotCount }
export async function saveMealTimes(mealTimes) {
  return apiClient.put("/api/v1/me/meal-times", mealTimes);
}

// ONB-03 온보딩 끝내기 (건너뛰기 포함) → { onboardedAt, hasMedication }
export async function completeOnboarding({ skipped, health }) {
  return apiClient.post("/api/v1/onboarding/complete", skipped ? { skipped } : { skipped, health });
}
