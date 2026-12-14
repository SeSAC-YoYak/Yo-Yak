// 작성 중 등록(draftJson, REG-03 version 1) 만들기·읽기와 일정(schedules) 계산
import { MEAL_SLOTS, sortSchedules } from "./medsFormat";

export const DRAFT_VERSION = 1;

// REG-03 currentStep: 이어서 할 화면 ID
export const STEPS = {
  RX_CONFIRM: "SCR-012",
  OTC_SEARCH: "SCR-013",
  OTC_CONFIRM: "SCR-014",
  CHECK: "SCR-015",
  SCHEDULE: "SCR-016",
};

const STEP_PATHS = {
  [STEPS.RX_CONFIRM]: "/meds/new/rx/confirm",
  [STEPS.OTC_SEARCH]: "/meds/new/otc",
  [STEPS.OTC_CONFIRM]: "/meds/new/otc/confirm",
  [STEPS.CHECK]: "/meds/new/check",
  [STEPS.SCHEDULE]: "/meds/new/schedule",
};

// 앱 기본 식후 간격 (lib/alarmSchedule.js AFTER_MEAL_MINUTES와 같음)
const DEFAULT_OFFSET_MINUTES = 30;

// 작성 중 등록 → 이어서 할 화면 주소와 쿼리
export function getResumeTarget(draft) {
  const path = STEP_PATHS[draft?.currentStep] ?? STEP_PATHS[STEPS.OTC_SEARCH];
  if (draft?.currentStep === STEPS.OTC_CONFIRM && draft.draftJson?.search?.itemSeq) {
    return { path, extra: { itemSeq: draft.draftJson.search.itemSeq } };
  }
  return { path, extra: {} };
}

export function buildDraftJson({ envelope = null, search = null, schedule = null }) {
  return { version: DRAFT_VERSION, envelope, search, schedule };
}

// 하루 횟수 → 기본 끼니 (약봉투에 복용 시점이 없을 때만 씀)
export function defaultSlotsForFrequency(dailyFrequency) {
  if (dailyFrequency >= 3) return [...MEAL_SLOTS];
  if (dailyFrequency === 2) return ["BREAKFAST", "DINNER"];
  return ["BREAKFAST"];
}

export function defaultTimings(dailyFrequency, base = {}) {
  const timingType = base.timingType === "BEFORE_MEAL" ? "BEFORE_MEAL" : "AFTER_MEAL";
  const offsetMinutes = base.offsetMinutes ?? DEFAULT_OFFSET_MINUTES;
  const timings = defaultSlotsForFrequency(dailyFrequency).map((slotType) => ({
    timingType,
    slotType,
    offsetMinutes,
  }));
  if (dailyFrequency >= 4) {
    timings.push({ timingType: "BEDTIME", slotType: "BEDTIME", offsetMinutes: 0 });
  }
  return timings;
}

let tempIdSeed = 0;
export function createTempId() {
  tempIdSeed += 1;
  return `add-${Date.now().toString(36)}-${tempIdSeed}`;
}

/**
 * REG-01 인식 결과 → draftJson.envelope
 * 처방 이름은 사용자가 정한다 (빈 값에서 시작).
 * timings·candidates는 REG-03 형식 표에는 없지만, 복용 시간 화면(SCR-016) 기본값과
 * 이름 후보 표시에 필요해 함께 보관한다 (서버는 draftJson을 그대로 보관, REG-02).
 */
export function envelopeFromRecognition(data) {
  return {
    dispensedDate: data.dispensedDate ?? null,
    prescriptionName: "",
    medications: (data.medications ?? []).map((med) => ({
      tempId: med.tempId,
      recognizedName: med.recognizedName,
      nameStatus: med.nameStatus,
      // 그대로 찾은 약은 따로 확인할 필요가 없다
      nameConfirmed: med.nameStatus === "MATCHED",
      itemSeq: med.itemSeq ?? null,
      itemName: med.itemName ?? null,
      candidates: med.candidates ?? [],
      doseAmount: med.doseAmount ?? 1,
      doseUnit: med.doseUnit ?? "정",
      dailyFrequency: med.dailyFrequency ?? 1,
      totalDays: med.totalDays ?? null,
      timings: med.timings?.length
        ? med.timings
        : defaultTimings(med.dailyFrequency ?? 1, med.timings?.[0]),
    })),
  };
}

// 서버에 저장된 envelope를 화면에서 쓰는 형태로 (빠진 필드 채움)
export function normalizeEnvelope(envelope) {
  return {
    dispensedDate: envelope?.dispensedDate ?? null,
    prescriptionName: envelope?.prescriptionName ?? "",
    medications: (envelope?.medications ?? []).map((med, index) => ({
      ...med,
      tempId: med.tempId ?? `m${index + 1}`,
      nameConfirmed: Boolean(med.nameConfirmed) || med.nameStatus === "MATCHED",
      candidates: med.candidates ?? [],
      timings: med.timings?.length ? med.timings : defaultTimings(med.dailyFrequency ?? 1),
    })),
  };
}

// SCR-012: 다음으로 갈 수 없는 이유 (없으면 null)
export function getEnvelopeBlockReason(envelope) {
  if (!envelope.medications.length) {
    return "등록할 약을 하나 이상 추가해 주세요";
  }
  if (envelope.medications.some((med) => med.nameStatus === "NOT_FOUND" || !med.itemSeq)) {
    return "'확인 필요' 약은 이름을 고친 뒤 등록할 수 있어요";
  }
  if (envelope.medications.some((med) => med.nameStatus === "CORRECTED" && !med.nameConfirmed)) {
    return "'이름 고침' 약을 먼저 확인해 주세요";
  }
  if (!envelope.prescriptionName.trim()) {
    return "처방 이름을 입력해 주세요";
  }
  return null;
}

// 등록 전 확인(REG-07)에 보낼 품목기준코드
export function getCandidateItemSeqs(source) {
  if (source.draftSource === "ENVELOPE") {
    return (source.envelope?.medications ?? []).map((med) => med.itemSeq).filter(Boolean);
  }
  return source.search?.itemSeq ? [source.search.itemSeq] : [];
}

function scheduleKey(schedule) {
  return `${schedule.timingType}-${schedule.slotType}-${schedule.offsetMinutes}`;
}

export function uniqueSchedules(schedules) {
  const map = new Map();
  schedules.forEach((schedule) => map.set(scheduleKey(schedule), schedule));
  return sortSchedules([...map.values()]);
}

export function isSameSchedules(a = [], b = []) {
  const keysA = uniqueSchedules(a).map(scheduleKey).join("|");
  const keysB = uniqueSchedules(b).map(scheduleKey).join("|");
  return keysA === keysB;
}

/**
 * 처방약 한 개의 복용 시점 (MED-02 medications[].schedules)
 * 화면 설계서 SCR-016: 처방약은 약봉투 용법이 기본값이고 약마다 먹는 끼니는 약봉투대로 알린다.
 * 사용자가 식후·식전·취침 전이나 간격을 바꾸면(isCustomized) 약마다 끼니는 두고 시점만 바꾼다.
 */
export function buildRxMedSchedules(med, choice) {
  if (choice.durationType === "AS_NEEDED") {
    return [];
  }
  if (!choice.isCustomized) {
    return uniqueSchedules(med.timings ?? []);
  }
  if (choice.timingType === "BEDTIME") {
    return [{ timingType: "BEDTIME", slotType: "BEDTIME", offsetMinutes: choice.offsetMinutes }];
  }
  const mealSlots = (med.timings ?? [])
    .map((timing) => timing.slotType)
    .filter((slotType) => slotType !== "BEDTIME");
  const slots = mealSlots.length ? mealSlots : defaultSlotsForFrequency(med.dailyFrequency);
  return uniqueSchedules(
    slots.map((slotType) => ({
      timingType: choice.timingType,
      slotType,
      offsetMinutes: choice.offsetMinutes,
    })),
  );
}

// 일반의약품(이름 검색·다시 먹기): 고른 끼니 그대로
export function buildSingleSchedules(choice) {
  if (choice.durationType === "AS_NEEDED" || !choice.timingType) {
    return [];
  }
  if (choice.timingType === "BEDTIME") {
    return [{ timingType: "BEDTIME", slotType: "BEDTIME", offsetMinutes: choice.offsetMinutes }];
  }
  return uniqueSchedules(
    choice.mealSlots.map((slotType) => ({
      timingType: choice.timingType,
      slotType,
      offsetMinutes: choice.offsetMinutes,
    })),
  );
}

// 처방약 묶음 전체 회차 (미리보기용)
export function buildRxUnionSchedules(medications, choice) {
  return uniqueSchedules(medications.flatMap((med) => buildRxMedSchedules(med, choice)));
}
