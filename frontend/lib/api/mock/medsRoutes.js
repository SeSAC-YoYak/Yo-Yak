// 목 서버 라우트: 약 등록(REG-01~07, MED-01·02)과 약 서랍(DRW-01~05). 형식: [method, "/api/v1/path/:param", handler]
// 상태는 account.meds { nextId, draft, prescriptions, medications }에 둔다. 예시 데이터 이름은 개발용("예시정 A")이다.
// 등록한 약은 오늘 화면 목(account.today)에도 넣어서 오늘·체크리스트·'필요할 때만' 기록(DOS-02)까지 이어서 볼 수 있다.
//
// 알아둘 점: 목 서버는 쿼리 문자열을 핸들러에 넘기지 않는다(mockServer.js). 그래서
// REG-05 검색은 검색어와 상관없이 예시 약 전체를, REG-02는 대상과 상관없이 마지막 작성 중 등록을 돌려준다.

import { addMinutes } from "@/lib/alarmSchedule";
import { formatTimings } from "@/lib/meds/medsFormat";
import {
  DEVICE_TOKEN_KEY,
  INVALID_INPUT,
  MINUTE,
  fail,
  getAccount,
  kstDateString,
  kstIso,
  loadState,
  ok,
  saveAccount,
  withAccount,
} from "./core";

const HOUR = 60 * MINUTE;
const DRAFT_TTL_MS = HOUR; // 정책정의서: 작성 중 등록은 마지막 저장부터 1시간
const SAFETY_TOKEN_TTL_MS = 30 * MINUTE; // REG-07: 확인 토큰 30분
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const NOTICE = "참고 정보예요. 최종 판단은 약사에게 확인하세요.";
const SLOT_ORDER = ["BREAKFAST", "LUNCH", "DINNER", "BEDTIME"];
const DEFAULT_MEAL_TIMES = {
  breakfastTime: "08:00",
  lunchTime: "12:30",
  dinnerTime: "18:30",
  bedTime: "22:00",
};
const MEAL_TIME_KEYS = {
  BREAKFAST: "breakfastTime",
  LUNCH: "lunchTime",
  DINNER: "dinnerTime",
  BEDTIME: "bedTime",
};
const PERMIT_SOURCE = "식약처 의약품 제품 허가정보";
const EASY_SOURCE = "식약처 의약품개요정보(e약은요)";

// ---- 예시 의약품 (개발용, 실제 약 아님) ----
const DRUGS = {
  200000101: {
    itemName: "예시정A10밀리그램(예시성분가)",
    etcOtc: "ETC",
    ingredients: [{ ingredientName: "예시성분 가", amount: 10, unit: "mg" }],
    efficacy: "예시 효능 문구예요. (개발용 데이터)",
    caution: "예시 주의사항 문구예요. (개발용 데이터)",
    // 약 상세 '함께 먹는 약'의 서버 장애 상태(null) 확인용
    withOtherUnavailable: true,
  },
  200000102: {
    itemName: "예시정B5밀리그램(예시성분나)",
    etcOtc: "ETC",
    ingredients: [{ ingredientName: "예시성분 나", amount: 5, unit: "mg" }],
    efficacy: "예시 효능 문구예요. (개발용 데이터)",
    caution: "예시 주의사항 문구예요. (개발용 데이터)",
    alcohol: "음주를 피하라는 예시 문구예요. (개발용 데이터)",
  },
  200000103: {
    itemName: "예시정C500밀리그램(예시성분라)",
    etcOtc: "ETC",
    ingredients: [{ ingredientName: "예시성분 라", amount: 500, unit: "mg" }],
    efficacy: "예시 효능 문구예요. (개발용 데이터)",
    caution: null,
    // 음주 주의를 확인했지만 문장이 없는 상태(hasCaution false) 확인용
    alcoholChecked: true,
  },
  200000201: {
    itemName: "예시해열정500밀리그램(예시성분다)",
    etcOtc: "OTC",
    ingredients: [{ ingredientName: "예시성분 다", amount: 500, unit: "mg" }],
    usageText: "성인 1회 1~2정씩 1일 3~4회 복용하는 예시 문구예요.",
    dosageLimit: {
      doseMin: 1,
      doseMax: 2,
      doseUnit: "정",
      freqMin: 1,
      freqMax: 4,
      dailyMax: 8,
      dailyMaxUnit: "정",
    },
    efficacy: "예시 효능 문구예요. (개발용 데이터)",
    caution: "하루 최대 용량을 넘지 말라는 예시 문구예요. (개발용 데이터)",
    alcohol: "복용 중 음주하지 말라는 예시 문구예요. (개발용 데이터)",
  },
  200000202: {
    itemName: "예시감기정(예시성분다·예시성분마)",
    etcOtc: "OTC",
    ingredients: [
      { ingredientName: "예시성분 다", amount: 300, unit: "mg" },
      { ingredientName: "예시성분 마", amount: 2, unit: "mg" },
    ],
    usageText: "성인 1회 1정 1일 3회 식후 복용하는 예시 문구예요.",
    dosageLimit: {
      doseMin: 1,
      doseMax: 1,
      doseUnit: "정",
      freqMin: 1,
      freqMax: 3,
      dailyMax: 3,
      dailyMaxUnit: "정",
    },
    efficacy: "예시 효능 문구예요. (개발용 데이터)",
    caution: "예시 주의사항 문구예요. (개발용 데이터)",
  },
  // 허가 용법 범위를 확인하지 못한 일반의약품 예시 (등록 불가, 12/9 결정)
  200000203: {
    itemName: "예시소화정(예시성분바)",
    etcOtc: "OTC",
    ingredients: [{ ingredientName: "예시성분 바", amount: 100, unit: "mg" }],
    usageText: null,
    dosageLimit: null,
    efficacy: null,
    caution: null,
  },
  // 성분 연결이 없어 안전 확인을 하지 못하는 예시 (등록 불가, 12/11 결정)
  200000204: {
    itemName: "예시연고(성분 정보 없음)",
    etcOtc: "OTC",
    ingredients: [],
    usageText: "1일 수회 바르는 예시 문구예요.",
    dosageLimit: {
      doseMin: 1,
      doseMax: 1,
      doseUnit: "회",
      freqMin: 1,
      freqMax: 4,
      dailyMax: null,
      dailyMaxUnit: null,
    },
    efficacy: null,
    caution: null,
  },
};

// ---- 도우미 ----
function getMeds(account) {
  return {
    nextId: 1001,
    draft: null,
    prescriptions: [],
    medications: [],
    ...(account.meds ?? {}),
  };
}

function saveMeds(state, token, account, meds, extra = {}) {
  saveAccount(state, token, { ...account, ...extra, meds });
}

function takeId(meds) {
  const id = meds.nextId;
  meds.nextId += 1;
  return id;
}

function nowKstHm() {
  return new Date(Date.now() + 9 * HOUR).toISOString().slice(11, 16);
}

function addDays(ymd, days) {
  const date = new Date(`${ymd}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function diffDays(fromYmd, toYmd) {
  return Math.round(
    (Date.parse(`${toYmd}T00:00:00Z`) - Date.parse(`${fromYmd}T00:00:00Z`)) / (24 * HOUR),
  );
}

function kstIsoFromMs(ms) {
  return new Date(ms + 9 * HOUR)
    .toISOString()
    .replace("Z", "+09:00")
    .replace(/\.\d{3}/, "");
}

function rejectProxy(targetUserId) {
  // 목에서는 보호자 연결이 없다 (GDN-04 목: asGuardian null)
  return targetUserId ? fail(403, "GUARDIAN_NOT_CONNECTED", "접근 권한이 없습니다.") : null;
}

function alarmTimeOf(schedule, mealTimes) {
  const base =
    mealTimes[MEAL_TIME_KEYS[schedule.slotType]] ??
    DEFAULT_MEAL_TIMES[MEAL_TIME_KEYS[schedule.slotType]];
  const offset = schedule.offsetMinutes ?? 0;
  return schedule.timingType === "AFTER_MEAL"
    ? addMinutes(base, offset)
    : addMinutes(base, -offset);
}

function isValidSchedules(schedules = []) {
  return schedules.every(
    (schedule) =>
      SLOT_ORDER.includes(schedule.slotType) &&
      [0, 30, 60].includes(schedule.offsetMinutes) &&
      (schedule.slotType === "BEDTIME") === (schedule.timingType === "BEDTIME") &&
      ["AFTER_MEAL", "BEFORE_MEAL", "BEDTIME"].includes(schedule.timingType),
  );
}

function computeEndDate(durationType, customDays, startDate) {
  if (durationType === "TODAY") return startDate;
  if (durationType === "THREE_DAYS") return addDays(startDate, 2);
  if (durationType === "CUSTOM") return addDays(startDate, customDays - 1);
  return null;
}

function computeFirstAlarmAt(schedules, mealTimes, firstDoseSlot) {
  if (!schedules.length) return null;
  const today = kstDateString();
  const startIndex = firstDoseSlot ? SLOT_ORDER.indexOf(firstDoseSlot) : 0;
  const times = schedules
    .map((schedule) => ({
      index: SLOT_ORDER.indexOf(schedule.slotType),
      time: alarmTimeOf(schedule, mealTimes),
    }))
    .sort((a, b) => a.time.localeCompare(b.time));
  const now = nowKstHm();
  const todayNext = times.find((item) => item.index >= startIndex && item.time > now);
  if (todayNext) return kstIso(today, todayNext.time);
  return kstIso(addDays(today, 1), times[0].time);
}

function buildDoseText(med) {
  const dose = `1회 ${med.doseAmount}${med.doseUnit ?? ""}`;
  if (med.durationType === "AS_NEEDED") return `${dose} · 필요할 때만`;
  return [
    dose,
    med.dailyFrequency ? `하루 ${med.dailyFrequency}번` : null,
    formatTimings(med.schedules),
  ]
    .filter(Boolean)
    .join(" · ");
}

function encodeToken(payload) {
  return `mock-safety.${btoa(encodeURIComponent(JSON.stringify(payload)))}`;
}

function decodeToken(token) {
  try {
    return JSON.parse(decodeURIComponent(atob(token.replace("mock-safety.", ""))));
  } catch {
    return null;
  }
}

const SAFETY_REQUIRED = () => fail(400, "SAFETY_CHECK_REQUIRED", "등록 전 확인을 다시 해 주세요.");

function verifyToken(token, targetUserId, itemSeqs) {
  const payload = token ? decodeToken(token) : null;
  if (!payload) return false;
  const sameTarget = (payload.targetUserId ?? null) === (targetUserId ?? null);
  const sameItems = payload.itemSeqs.join(",") === [...itemSeqs].sort().join(",");
  return sameTarget && sameItems && Date.now() - payload.issuedAt < SAFETY_TOKEN_TTL_MS;
}

function isPast(med, today) {
  return med.status === "STOPPED" || (med.endDate && med.endDate < today);
}

function activeMeds(meds) {
  const today = kstDateString();
  return meds.medications.filter((med) => med.status === "ACTIVE" && !isPast(med, today));
}

// 같은 성분 겹침 (SAF-02 duplicateIngredient 흉내)
function findDuplicates(medications) {
  const byIngredient = new Map();
  medications.forEach((med) => {
    (DRUGS[med.itemSeq]?.ingredients ?? []).forEach(({ ingredientName }) => {
      if (!byIngredient.has(ingredientName)) byIngredient.set(ingredientName, []);
      byIngredient.get(ingredientName).push(med);
    });
  });
  return [...byIngredient.entries()]
    .filter(([, list]) => new Set(list.map((med) => med.itemSeq)).size > 1)
    .map(([ingredientName, list]) => ({ ingredientName, medications: list }));
}

function warningTypesOf(med, duplicates) {
  const types = [];
  if (duplicates.some((group) => group.medications.includes(med)))
    types.push("DUPLICATE_INGREDIENT");
  if (DRUGS[med.itemSeq]?.alcohol) types.push("ALCOHOL");
  return types;
}

function toDrawerCard(med, duplicates, today) {
  const remainingDays = med.endDate ? Math.max(0, diffDays(today, med.endDate)) : null;
  const totalDays = med.endDate ? diffDays(med.startDate, med.endDate) + 1 : null;
  return {
    medicationId: med.medicationId,
    displayName: med.displayName,
    doseText: buildDoseText(med),
    durationType: med.durationType,
    endDate: med.endDate,
    remainingDays,
    totalDays,
    isAsNeeded: med.durationType === "AS_NEEDED",
    isRegisteredByGuardian: Boolean(med.isRegisteredByGuardian),
    warningTypes: warningTypesOf(med, duplicates),
  };
}

// 등록한 약을 오늘 화면 목에 넣는다 (TDY-01·SLT-01·DOS-02 목이 account.today를 쓴다)
function addToToday(account, medications) {
  const today = kstDateString();
  const mealTimes = account.mealTimes ?? DEFAULT_MEAL_TIMES;
  const fixture = account.today ?? {
    nextId: 5000,
    slots: [],
    pastMissed: [],
    asNeededMedications: [],
    endedToday: [],
    alarms: [],
  };
  medications.forEach((med) => {
    if (med.durationType === "AS_NEEDED") {
      fixture.asNeededMedications.push({
        medicationId: med.medicationId,
        displayName: med.displayName,
        takenTodayCount: 0,
      });
      return;
    }
    // MED-02: 첫 복용 시점 이전 시간대는 오늘 회차를 만들지 않는다
    const startIndex = med.firstDoseSlot ? SLOT_ORDER.indexOf(med.firstDoseSlot) : 0;
    med.schedules.forEach((schedule) => {
      if (SLOT_ORDER.indexOf(schedule.slotType) < startIndex) return;
      let slot = fixture.slots.find(
        (item) => item.slotType === schedule.slotType && item.scheduledAt.startsWith(today),
      );
      if (!slot) {
        fixture.nextId += 1;
        slot = {
          slotId: fixture.nextId,
          slotType: schedule.slotType,
          scheduledAt: kstIso(today, alarmTimeOf(schedule, mealTimes)),
          items: [],
        };
        fixture.slots.push(slot);
      }
      fixture.nextId += 1;
      slot.items.push({
        doseRecordId: fixture.nextId,
        medicationId: med.medicationId,
        medicationType: med.medicationType,
        prescriptionId: med.prescriptionId ?? undefined,
        prescriptionName: med.prescriptionName ?? undefined,
        displayName: med.displayName,
        doseAmount: med.doseAmount,
        doseUnit: med.doseUnit,
        timingType: schedule.timingType,
        doseStatus: "SCHEDULED",
      });
    });
  });
  fixture.slots.sort((a, b) => a.scheduledAt.localeCompare(b.scheduledAt));
  return fixture;
}

// MED-02·DRW-05 공통 검사 (허가 용법·약 구분)
function validateMedication(med) {
  const drug = DRUGS[med.itemSeq];
  if (!med.itemSeq || !drug) {
    return fail(
      400,
      "DRUG_NOT_CONFIRMED",
      "의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요.",
    );
  }
  if (med.medicationType === "OTC") {
    if (drug.etcOtc === "ETC") {
      return fail(400, "DRUG_TYPE_MISMATCH", "일반의약품만 이름으로 등록할 수 있어요.");
    }
    if (!drug.dosageLimit) {
      return fail(
        400,
        "DOSAGE_LIMIT_UNAVAILABLE",
        "허가 용법을 확인하지 못해 등록할 수 없어요. 약사에게 확인해 주세요.",
      );
    }
    const limit = drug.dosageLimit;
    const isOver =
      med.doseAmount > limit.doseMax ||
      (med.dailyFrequency ?? 0) > limit.freqMax ||
      (limit.dailyMax && med.doseAmount * (med.dailyFrequency ?? 1) > limit.dailyMax);
    if (isOver) {
      return fail(
        400,
        "DOSAGE_LIMIT_EXCEEDED",
        "허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요.",
      );
    }
  }
  if (!(med.doseAmount > 0) || !isValidSchedules(med.schedules)) return INVALID_INPUT();
  if (med.durationType === "CUSTOM" && !(med.customDays >= 1 && med.customDays <= 90)) {
    return INVALID_INPUT();
  }
  return null;
}

function buildStoredMedication(meds, med, extra) {
  const startDate = kstDateString();
  return {
    medicationId: takeId(meds),
    medicationType: med.medicationType,
    itemSeq: med.itemSeq,
    displayName: med.displayName || DRUGS[med.itemSeq].itemName,
    recognizedName: med.recognizedName ?? null,
    doseAmount: med.doseAmount,
    doseUnit: med.doseUnit,
    dailyFrequency: med.dailyFrequency ?? null,
    totalDays: med.totalDays ?? null,
    durationType: med.durationType,
    customDays: med.customDays ?? null,
    firstDoseSlot: med.firstDoseSlot ?? null,
    schedules: med.durationType === "AS_NEEDED" ? [] : (med.schedules ?? []),
    startDate,
    endDate: computeEndDate(med.durationType, med.customDays, startDate),
    status: "ACTIVE",
    isRegisteredByGuardian: false,
    ...extra,
  };
}

// 약봉투 인식 예시 결과 (REG-01): 그대로 찾음 / 이름 고침 / 확인 필요 하나씩
function buildRecognition(draftId) {
  const afterMeal = (slotType) => ({ timingType: "AFTER_MEAL", slotType, offsetMinutes: 30 });
  return {
    draftId,
    dispensedDate: kstDateString(),
    medications: [
      {
        tempId: "m1",
        recognizedName: "예시정A10mg",
        nameStatus: "MATCHED",
        itemSeq: "200000101",
        itemName: DRUGS[200000101].itemName,
        candidates: [
          { itemSeq: "200000101", itemName: DRUGS[200000101].itemName, similarity: 0.97 },
        ],
        doseAmount: 1,
        doseUnit: "정",
        dailyFrequency: 1,
        totalDays: 7,
        timings: [afterMeal("BREAKFAST")],
      },
      {
        tempId: "m2",
        recognizedName: "예시청B5mg",
        nameStatus: "CORRECTED",
        itemSeq: "200000102",
        itemName: DRUGS[200000102].itemName,
        candidates: [
          { itemSeq: "200000102", itemName: DRUGS[200000102].itemName, similarity: 0.88 },
        ],
        doseAmount: 1,
        doseUnit: "정",
        dailyFrequency: 2,
        totalDays: 7,
        timings: [afterMeal("BREAKFAST"), afterMeal("DINNER")],
      },
      {
        tempId: "m3",
        recognizedName: "예시정씨500",
        nameStatus: "NOT_FOUND",
        itemSeq: null,
        itemName: null,
        candidates: [
          { itemSeq: "200000103", itemName: DRUGS[200000103].itemName, similarity: 0.71 },
        ],
        doseAmount: 1,
        doseUnit: "정",
        dailyFrequency: 2,
        totalDays: 7,
        timings: [afterMeal("BREAKFAST"), afterMeal("DINNER")],
      },
    ],
  };
}

const DRAFT_STEPS = ["SCR-012", "SCR-013", "SCR-014", "SCR-015", "SCR-016"];

export const MEDS_ROUTES = [
  // REG-01 약봉투 사진 인식 (사진은 저장하지 않고, 인식 결과 텍스트만 작성 중 등록으로)
  [
    "POST",
    "/api/v1/prescriptions/recognize",
    withAccount(({ state, token, account, body }) => {
      const image =
        typeof FormData !== "undefined" && body instanceof FormData ? body.get("image") : null;
      const targetUserId = body instanceof FormData ? body.get("targetUserId") : null;
      const denied = rejectProxy(targetUserId);
      if (denied) return denied;
      if (
        !image ||
        !["image/jpeg", "image/png"].includes(image.type) ||
        image.size > MAX_IMAGE_BYTES
      ) {
        return fail(400, "INVALID_IMAGE", "사진 파일(JPG, PNG)만 올릴 수 있어요.");
      }
      const meds = getMeds(account);
      const draftId = meds.draft?.draftId ?? takeId(meds);
      const data = buildRecognition(draftId);
      const now = Date.now();
      meds.draft = {
        draftId,
        targetUserId: null,
        targetUserName: null,
        draftSource: "ENVELOPE",
        currentStep: "SCR-012",
        draftJson: {
          version: 1,
          envelope: { ...data, prescriptionName: "" },
          search: null,
          schedule: null,
        },
        updatedAt: kstIsoFromMs(now),
        expiresAt: kstIsoFromMs(now + DRAFT_TTL_MS),
      };
      saveMeds(state, token, account, meds);
      return ok(data, "약 정보를 읽었어요.");
    }),
  ],

  // REG-02 작성 중 등록 조회
  [
    "GET",
    "/api/v1/registration-drafts",
    withAccount(({ account }) => {
      const draft = getMeds(account).draft;
      const isAlive = draft && Date.parse(draft.expiresAt) > Date.now();
      return ok({ draft: isAlive ? draft : null }, "조회했어요.");
    }),
  ],

  // REG-03 작성 중 등록 저장 (있으면 덮어쓰고 만료를 1시간 뒤로)
  [
    "PUT",
    "/api/v1/registration-drafts",
    withAccount(({ state, token, account, body }) => {
      const denied = rejectProxy(body?.targetUserId);
      if (denied) return denied;
      const isValid =
        body?.draftJson?.version === 1 &&
        ["ENVELOPE", "SEARCH"].includes(body.draftSource) &&
        DRAFT_STEPS.includes(body.currentStep) &&
        JSON.stringify(body.draftJson).length <= 100 * 1024;
      if (!isValid) return INVALID_INPUT();
      const meds = getMeds(account);
      const now = Date.now();
      const draftId = meds.draft?.draftId ?? takeId(meds);
      meds.draft = {
        draftId,
        targetUserId: null,
        targetUserName: null,
        draftSource: body.draftSource,
        currentStep: body.currentStep,
        draftJson: body.draftJson,
        updatedAt: kstIsoFromMs(now),
        expiresAt: kstIsoFromMs(now + DRAFT_TTL_MS),
      };
      saveMeds(state, token, account, meds);
      return ok({ draftId, expiresAt: meds.draft.expiresAt }, "저장했어요.");
    }),
  ],

  // REG-04 임시 저장 취소
  [
    "DELETE",
    "/api/v1/registration-drafts/:draftId",
    withAccount(({ state, token, account, params }) => {
      const meds = getMeds(account);
      if (!meds.draft || meds.draft.draftId !== Number(params.draftId)) {
        return fail(404, "DRAFT_NOT_FOUND", "임시 저장된 내용이 없어요.");
      }
      meds.draft = null;
      saveMeds(state, token, account, meds);
      return ok(null, "임시 저장을 지웠어요.");
    }),
  ],

  // REG-05 의약품 이름 검색 (목: 검색어가 약 이름에 들어 있으면 그 약만, 없으면 예시 약 전체)
  [
    "GET",
    "/api/v1/drugs/search",
    withAccount(({ params }) => {
      const query = (params?.query?.q ?? "").trim();
      const entries = Object.entries(DRUGS);
      const matched = query ? entries.filter(([, drug]) => drug.itemName.includes(query)) : [];
      return ok(
        {
          query: query || null,
          isCorrected: false,
          correctedQuery: null,
          results: (matched.length ? matched : entries).map(([itemSeq, drug], index) => ({
            itemSeq,
            itemName: drug.itemName,
            entpName: "예시제약",
            etcOtc: drug.etcOtc,
            ingredientNames: drug.ingredients.map((item) => item.ingredientName),
            similarity: Math.max(0.5, 0.95 - index * 0.05),
          })),
        },
        "검색했어요.",
      );
    }),
  ],

  // REG-06 일반의약품 확인 (허가 용법)
  [
    "GET",
    "/api/v1/drugs/:itemSeq",
    withAccount(({ params }) => {
      const drug = DRUGS[params.itemSeq];
      if (!drug) {
        return fail(
          404,
          "DRUG_NOT_FOUND",
          "의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요.",
        );
      }
      return ok(
        {
          itemSeq: params.itemSeq,
          itemName: drug.itemName,
          etcOtc: drug.etcOtc,
          ingredients: drug.ingredients.map(({ amount, ...ingredient }) => ({
            ...ingredient,
            itemNameAmount: amount,
          })),
          usageText: drug.usageText ?? null,
          usageSourceName: drug.usageText ? EASY_SOURCE : null,
          dosageLimit: drug.dosageLimit ?? null,
        },
        "조회했어요.",
      );
    }),
  ],

  // REG-07 등록 전 확인 (목: 같은 성분 겹침만 확인)
  [
    "POST",
    "/api/v1/medications/safety-check",
    withAccount(({ account, body }) => {
      const denied = rejectProxy(body?.targetUserId);
      if (denied) return denied;
      const candidates = body?.candidateItemSeqs ?? [];
      if (!candidates.length) return INVALID_INPUT();
      const current = activeMeds(getMeds(account)).filter(
        (med) => med.medicationType !== "SUPPLEMENT",
      );
      const uncheckedItems = [];
      const results = candidates.map((itemSeq) => {
        const drug = DRUGS[itemSeq];
        if (!drug || !drug.ingredients.length) {
          uncheckedItems.push({ itemSeq, reason: drug ? "NO_INGREDIENT_DATA" : "DRUG_NOT_FOUND" });
          return { itemSeq, itemName: drug?.itemName ?? itemSeq, checked: false, warnings: [] };
        }
        const others = [
          ...current.map((med) => ({ itemSeq: med.itemSeq, itemName: med.displayName })),
          ...candidates
            .filter((seq) => seq !== itemSeq && DRUGS[seq])
            .map((seq) => ({ itemSeq: seq, itemName: DRUGS[seq].itemName })),
        ];
        const warnings = [];
        drug.ingredients.forEach(({ ingredientName }) => {
          const related = others.find((other) =>
            DRUGS[other.itemSeq]?.ingredients.some(
              (item) => item.ingredientName === ingredientName,
            ),
          );
          if (related) {
            warnings.push({
              warningType: "DUPLICATE_INGREDIENT",
              title: "같은 성분이 있어요",
              message: `${related.itemName}과(와) 같은 성분(${ingredientName})이 들어 있어요. 약사에게 확인하세요.`,
              relatedItemSeq: related.itemSeq,
              relatedItemName: related.itemName,
              ingredientNames: [ingredientName],
              evidence: { sourceType: "PERMIT_INGREDIENT", sourceName: PERMIT_SOURCE, text: null },
            });
          }
        });
        return { itemSeq, itemName: drug.itemName, checked: true, warnings };
      });
      const issuedAt = Date.now();
      const hasToken = uncheckedItems.length === 0;
      return ok(
        {
          hasWarning: results.some((result) => result.warnings.length > 0),
          results,
          uncheckedItems,
          notice: NOTICE,
          safetyCheckToken: hasToken
            ? encodeToken({
                targetUserId: body.targetUserId ?? null,
                itemSeqs: [...candidates].sort(),
                issuedAt,
              })
            : null,
          tokenExpiresAt: hasToken ? kstIsoFromMs(issuedAt + SAFETY_TOKEN_TTL_MS) : null,
        },
        "확인을 마쳤어요.",
      );
    }),
  ],

  // MED-01 알림 미리보기
  [
    "POST",
    "/api/v1/medications/preview",
    withAccount(({ account, body }) => {
      const denied = rejectProxy(body?.targetUserId);
      if (denied) return denied;
      const schedules = body?.schedules ?? [];
      const { durationType, customDays, firstDoseSlot } = body ?? {};
      const isValid =
        ["TODAY", "THREE_DAYS", "CUSTOM", "CONTINUOUS", "AS_NEEDED"].includes(durationType) &&
        isValidSchedules(schedules) &&
        (durationType !== "CUSTOM" || (customDays >= 1 && customDays <= 90));
      if (!isValid) return INVALID_INPUT();
      const mealTimes = account.mealTimes ?? DEFAULT_MEAL_TIMES;
      const startDate = kstDateString();
      const isAsNeeded = durationType === "AS_NEEDED";
      const alarmTimes = isAsNeeded
        ? []
        : [...schedules]
            .sort((a, b) => SLOT_ORDER.indexOf(a.slotType) - SLOT_ORDER.indexOf(b.slotType))
            .map((schedule) => ({
              slotType: schedule.slotType,
              alarmTime: alarmTimeOf(schedule, mealTimes),
            }));
      return ok(
        {
          alarmTimes,
          firstAlarmAt: isAsNeeded
            ? null
            : computeFirstAlarmAt(schedules, mealTimes, firstDoseSlot),
          startDate,
          endDate: computeEndDate(durationType, customDays, startDate),
        },
        isAsNeeded ? "알림 없이 서랍에 넣어둘게요." : "이렇게 알려드릴게요.",
      );
    }),
  ],

  // MED-02 약 등록
  [
    "POST",
    "/api/v1/medications",
    withAccount(({ state, token, account, body }) => {
      const denied = rejectProxy(body?.targetUserId);
      if (denied) return denied;
      const medications = body?.medications ?? [];
      if (
        !medications.length ||
        !["ENVELOPE", "SEARCH", "CHAT"].includes(body.registrationChannel)
      ) {
        return INVALID_INPUT();
      }
      if (
        !verifyToken(
          body.safetyCheckToken,
          body.targetUserId,
          medications.map((med) => med.itemSeq),
        )
      ) {
        return SAFETY_REQUIRED();
      }
      const hasPrescription = medications.some((med) => med.medicationType === "PRESCRIPTION");
      if (hasPrescription && !body.prescription?.prescriptionName?.trim()) return INVALID_INPUT();
      for (const med of medications) {
        const error = validateMedication(med);
        if (error) return error;
      }

      const meds = getMeds(account);
      let prescription = null;
      if (hasPrescription) {
        prescription = {
          prescriptionId: takeId(meds),
          prescriptionName: body.prescription.prescriptionName.trim(),
          dispensedDate: body.prescription.dispensedDate ?? null,
        };
        meds.prescriptions.push(prescription);
      }
      const stored = medications.map((med) =>
        buildStoredMedication(meds, med, {
          registrationChannel: body.registrationChannel,
          prescriptionId:
            med.medicationType === "PRESCRIPTION" ? prescription.prescriptionId : null,
          prescriptionName:
            med.medicationType === "PRESCRIPTION" ? prescription.prescriptionName : null,
          dispensedDate: med.medicationType === "PRESCRIPTION" ? prescription.dispensedDate : null,
        }),
      );
      meds.medications.push(...stored);
      // MED-02: 성공하면 작성 중 등록을 지운다
      meds.draft = null;
      const mealTimes = account.mealTimes ?? DEFAULT_MEAL_TIMES;
      const firstAlarmAt =
        stored
          .map((med) => computeFirstAlarmAt(med.schedules, mealTimes, med.firstDoseSlot))
          .filter(Boolean)
          .sort()[0] ?? null;
      saveMeds(state, token, account, meds, { today: addToToday(account, stored) });
      return ok(
        {
          targetUserId: body.targetUserId ?? null,
          prescriptionId: prescription?.prescriptionId ?? null,
          medicationIds: stored.map((med) => med.medicationId),
          firstAlarmAt,
          isProxyRegistration: false,
        },
        "약을 등록했어요.",
        201,
      );
    }),
  ],

  // DRW-01 약 서랍 조회
  [
    "GET",
    "/api/v1/medications",
    withAccount(({ account }) => {
      const today = kstDateString();
      const active = activeMeds(getMeds(account));
      const drugMeds = active.filter((med) => med.medicationType !== "SUPPLEMENT");
      const duplicates = findDuplicates(drugMeds);
      const alcoholMeds = drugMeds.filter((med) => DRUGS[med.itemSeq]?.alcohol);
      const groups = new Map();
      active
        .filter((med) => med.medicationType === "PRESCRIPTION")
        .forEach((med) => {
          if (!groups.has(med.prescriptionId)) {
            groups.set(med.prescriptionId, {
              prescriptionId: med.prescriptionId,
              prescriptionName: med.prescriptionName,
              dispensedDate: med.dispensedDate ?? null,
              medications: [],
            });
          }
          groups.get(med.prescriptionId).medications.push(toDrawerCard(med, duplicates, today));
        });
      const otc = active
        .filter((med) => med.medicationType === "OTC")
        .map((med) => toDrawerCard(med, duplicates, today));
      const supplements = active
        .filter((med) => med.medicationType === "SUPPLEMENT")
        .map((med) => ({
          medicationId: med.medicationId,
          displayName: med.displayName,
          doseText: buildDoseText(med),
          isRegisteredByGuardian: Boolean(med.isRegisteredByGuardian),
        }));
      const prescriptionCount = active.filter(
        (med) => med.medicationType === "PRESCRIPTION",
      ).length;
      return ok(
        {
          counts: {
            prescription: prescriptionCount,
            otc: otc.length,
            supplement: supplements.length,
          },
          warningSummary: {
            duplicateIngredientCount: duplicates.length,
            alcoholCautionCount: alcoholMeds.length,
            alcoholMedicationNames: alcoholMeds.map((med) => med.displayName),
            contraindicationCount: 0,
          },
          warningUnavailable: false,
          prescriptions: [...groups.values()],
          otc,
          supplements,
        },
        "조회했어요.",
      );
    }),
  ],

  // DRW-04 지난 약 목록 (":medicationId"보다 먼저 둔다)
  [
    "GET",
    "/api/v1/medications/past",
    withAccount(({ account }) => {
      const today = kstDateString();
      const past = getMeds(account)
        .medications.filter((med) => isPast(med, today))
        .map((med) => ({
          medicationId: med.medicationId,
          displayName: med.displayName,
          medicationType: med.medicationType,
          prescriptionName: med.prescriptionName ?? null,
          medicationStatus: med.status === "STOPPED" ? "STOPPED" : "COMPLETED",
          endedDate: med.stoppedDate ?? med.endDate,
          doseText: buildDoseText(med),
          canRestart: med.medicationType !== "SUPPLEMENT",
          // 확인 필요: DRW-04 명세에 없는 필드. 다시 먹기(REG-07·DRW-05)에 필요해 목에서는 함께 준다
          itemSeq: med.itemSeq,
          doseAmount: med.doseAmount,
          doseUnit: med.doseUnit,
          dailyFrequency: med.dailyFrequency,
        }))
        .sort((a, b) => (b.endedDate ?? "").localeCompare(a.endedDate ?? ""));
      return ok({ medications: past }, "조회했어요.");
    }),
  ],

  // DRW-02 약 상세
  [
    "GET",
    "/api/v1/medications/:medicationId",
    withAccount(({ account, params }) => {
      const meds = getMeds(account);
      const med = meds.medications.find(
        (item) => item.medicationId === Number(params.medicationId),
      );
      if (!med) return fail(404, "MEDICATION_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      const today = kstDateString();
      const drug = DRUGS[med.itemSeq] ?? {};
      const card = toDrawerCard(med, [], today);
      const duplicates = findDuplicates(
        activeMeds(meds).filter((item) => item.medicationType !== "SUPPLEMENT"),
      );
      const withOtherMedications = duplicates
        .filter((group) => group.medications.some((item) => item.medicationId === med.medicationId))
        .flatMap((group) =>
          group.medications
            .filter((item) => item.medicationId !== med.medicationId)
            .map((item) => ({
              warningType: "DUPLICATE_INGREDIENT",
              relatedMedicationId: item.medicationId,
              relatedName: item.displayName,
              detail: group.ingredientName,
            })),
        );
      const sourceName = med.medicationType === "OTC" ? EASY_SOURCE : PERMIT_SOURCE;
      return ok(
        {
          medicationId: med.medicationId,
          medicationType: med.medicationType,
          displayName: med.displayName,
          prescriptionName: med.prescriptionName ?? null,
          registrationChannel: med.registrationChannel,
          isRegisteredByGuardian: Boolean(med.isRegisteredByGuardian),
          dispensedDate: med.dispensedDate ?? null,
          totalDays: card.totalDays,
          doseText: buildDoseText(med),
          startDate: med.startDate,
          endDate: med.endDate,
          remainingDays: card.remainingDays,
          info:
            drug.efficacy || drug.caution
              ? { efficacy: drug.efficacy ?? null, caution: drug.caution ?? null, sourceName }
              : null,
          // 실제 서버처럼 기본은 확인하지 못함(null). 문장이 있으면 true, 확인했지만 없으면 false
          alcoholCaution: drug.alcohol
            ? { hasCaution: true, sentence: drug.alcohol, sourceName }
            : drug.alcoholChecked
              ? { hasCaution: false, sentence: null, sourceName: null }
              : null,
          withOtherMedications: drug.withOtherUnavailable ? null : withOtherMedications,
        },
        "조회했어요.",
      );
    }),
  ],

  // DRW-03 영양제 탭 요약 (목: 영양제 등록은 화면만이라 항상 비어 있음)
  [
    "GET",
    "/api/v1/supplements/summary",
    withAccount(() =>
      ok(
        {
          nutrientTotals: [],
          drugCautions: [],
          rawMaterialAllergies: [],
          unparsedProducts: [],
          notice: NOTICE,
        },
        "확인을 마쳤어요.",
      ),
    ),
  ],

  // DRW-05 지난 약 다시 먹기 (새 약 행을 만든다)
  [
    "POST",
    "/api/v1/medications/:medicationId/restart",
    withAccount(({ state, token, account, body, params }) => {
      const meds = getMeds(account);
      const previous = meds.medications.find(
        (item) => item.medicationId === Number(params.medicationId),
      );
      if (!previous) return fail(404, "MEDICATION_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      if (!isPast(previous, kstDateString()) || previous.medicationType === "SUPPLEMENT") {
        return fail(409, "NOT_PAST_MEDICATION", "지금 먹고 있는 약이에요.");
      }
      if (!verifyToken(body?.safetyCheckToken, null, [previous.itemSeq])) return SAFETY_REQUIRED();
      const input = {
        ...body,
        medicationType: previous.medicationType,
        itemSeq: previous.itemSeq,
        displayName: previous.displayName,
      };
      const error = validateMedication(input);
      if (error) return error;
      const stored = buildStoredMedication(meds, input, {
        registrationChannel: previous.registrationChannel,
        prescriptionId: previous.prescriptionId ?? null,
        prescriptionName: previous.prescriptionName ?? null,
        dispensedDate: previous.dispensedDate ?? null,
        restartedFromId: previous.medicationId,
      });
      meds.medications.push(stored);
      const firstAlarmAt = computeFirstAlarmAt(
        stored.schedules,
        account.mealTimes ?? DEFAULT_MEAL_TIMES,
        null,
      );
      saveMeds(state, token, account, meds, { today: addToToday(account, [stored]) });
      return ok(
        { medicationId: stored.medicationId, restartedFromId: previous.medicationId, firstAlarmAt },
        "다시 등록했어요.",
        201,
      );
    }),
  ],
];

// 콘솔 도우미 (개발용): 등록한 약 중 하나를 '기간 끝남'으로 바꿔 지난 약·다시 먹기를 볼 때
// yoyakMeds.endFirstMedication() → 새로 고침
if (typeof window !== "undefined") {
  window.yoyakMeds = {
    endFirstMedication: () => {
      const state = loadState();
      const token = window.localStorage.getItem(DEVICE_TOKEN_KEY);
      const account = getAccount(state, token);
      const meds = account ? getMeds(account) : null;
      const target = meds?.medications.find((med) => med.status === "ACTIVE");
      if (!target) {
        console.warn("[mock] 등록한 약이 없어요. 약을 먼저 등록해 주세요.");
        return;
      }
      target.status = "STOPPED";
      target.stoppedDate = kstDateString();
      saveAccount(state, token, { ...account, meds });
      console.info(
        `[mock] '${target.displayName}'을(를) 중단한 약으로 바꿨어요. 새로 고쳐 주세요.`,
      );
    },
  };
}
