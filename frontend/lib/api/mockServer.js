/**
 * 개발용 목(mock) 서버. NEXT_PUBLIC_API_MOCK=true일 때만 쓴다.
 * 메인 서버가 없을 때 API 명세(docs/api)의 응답 형식대로 돌려준다.
 * 상태는 이 브라우저의 localStorage에만 저장한다. 메인 서버가 준비되면 끄고 실제 서버로 확인한다.
 *
 * 있는 것: DEV-01, ONB-01~03, ME-01~03, SET-01, TDY-01, SLT-01·02, DOS-01·02, ALM-01·02·04, GDN-04
 * 영역별 API는 lib/api/mock/*Routes.js에 추가한다 (공통 도우미는 lib/api/mock/core.js).
 *
 * 오늘 화면을 데이터가 있는 상태로 보려면 (약 등록 화면이 생기기 전까지)
 * 온보딩을 마친 뒤 브라우저 콘솔에서: yoyakMock.seedToday()  /  되돌리기: yoyakMock.clearToday()
 */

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
  saveState,
  withAccount,
} from "./mock/core";
import { CARE_ROUTES } from "./mock/careRoutes";
import { CHAT_ROUTES } from "./mock/chatRoutes";
import { MEDS_ROUTES } from "./mock/medsRoutes";

const MOCK_DELAY_MS = 300;

// ---- 오늘 화면 예시 데이터 (개발용, 실제 데이터 아님) ----
function buildTodayFixture() {
  const today = kstDateString();
  const yesterday = kstDateString(-1);
  const dose = (doseRecordId, overrides) => ({
    doseRecordId,
    doseAmount: 1,
    doseUnit: "정",
    timingType: "AFTER_MEAL",
    doseStatus: "SCHEDULED",
    ...overrides,
  });
  const rx = { medicationType: "PRESCRIPTION", prescriptionId: 1, prescriptionName: "예시 처방" };
  return {
    nextId: 100,
    slots: [
      {
        slotId: 1,
        slotType: "BREAKFAST",
        scheduledAt: kstIso(today, "08:30"),
        items: [
          dose(11, { ...rx, medicationId: 1, displayName: "예시정 A", doseStatus: "TAKEN" }),
          dose(12, { ...rx, medicationId: 2, displayName: "예시정 B", doseStatus: "TAKEN" }),
          dose(13, {
            medicationType: "SUPPLEMENT",
            medicationId: 5,
            displayName: "예시 영양제",
            doseUnit: "캡슐",
            doseStatus: "TAKEN",
          }),
        ],
      },
      {
        slotId: 2,
        slotType: "LUNCH",
        scheduledAt: kstIso(today, "13:00"),
        items: [dose(21, { medicationType: "OTC", medicationId: 3, displayName: "예시 일반약" })],
      },
      {
        slotId: 3,
        slotType: "DINNER",
        scheduledAt: kstIso(today, "19:00"),
        items: [
          dose(31, { ...rx, medicationId: 1, displayName: "예시정 A" }),
          dose(32, { ...rx, medicationId: 2, displayName: "예시정 B" }),
        ],
      },
    ],
    pastMissed: [
      {
        doseRecordId: 9,
        slotDate: yesterday,
        slotType: "DINNER",
        displayName: "예시 처방",
        doseStatus: "MISSED",
      },
    ],
    asNeededMedications: [{ medicationId: 4, displayName: "예시 진통제", takenTodayCount: 0 }],
    endedToday: [],
    // 지금 알림 중인 회차 하나 (점심)
    alarms: [{ alarmId: 501, slotId: 2, alarmStep: 1, responded: false }],
  };
}

function buildActiveAlarm(fixture) {
  const now = Date.now();
  const alarm = fixture.alarms.find((item) => !item.responded);
  if (alarm) {
    const slot = fixture.slots.find((item) => item.slotId === alarm.slotId);
    return {
      alarmId: alarm.alarmId,
      slotId: slot.slotId,
      slotType: slot.slotType,
      scheduledAt: slot.scheduledAt,
      alarmStep: alarm.alarmStep,
      nextAlarmAt: new Date(now + 15 * MINUTE).toISOString(),
      canSnooze: alarm.alarmStep < 4,
      slotState: "REMINDING",
    };
  }
  const upcoming = fixture.slots.find(
    (slot) =>
      new Date(slot.scheduledAt).getTime() > now &&
      slot.items.some((item) => item.doseStatus !== "TAKEN"),
  );
  return upcoming
    ? {
        alarmId: null,
        slotId: upcoming.slotId,
        slotType: upcoming.slotType,
        scheduledAt: upcoming.scheduledAt,
        alarmStep: 0,
        nextAlarmAt: upcoming.scheduledAt,
        canSnooze: true,
        slotState: "UPCOMING",
      }
    : null;
}

function countProgress(fixture, isSupplement) {
  const now = Date.now();
  const items = fixture.slots
    .filter((slot) => new Date(slot.scheduledAt).getTime() <= now)
    .flatMap((slot) => slot.items)
    .filter((item) => (item.medicationType === "SUPPLEMENT") === isSupplement);
  return { taken: items.filter((item) => item.doseStatus === "TAKEN").length, total: items.length };
}

const BASE_ROUTES = [
  // DEV-01 기기 계정 만들기
  [
    "POST",
    "/api/v1/devices",
    (state) => {
      const deviceToken = crypto.randomUUID();
      saveAccount(state, deviceToken, {
        onboardingStep: 0,
        isOnboarded: false,
        alarmEnabled: true,
      });
      return ok({ deviceToken, onboardingStep: 0 }, "시작할게요.", 201);
    },
  ],

  // ONB-01 동의·기본 정보
  [
    "POST",
    "/api/v1/onboarding/consent",
    withAccount(({ state, token, account, body }) => {
      const { consents = {}, name, birthDate } = body ?? {};
      if (!consents.terms || !consents.privacy || !consents.sensitive) {
        return fail(400, "CONSENT_REQUIRED", "필수 항목에 동의해 주세요.");
      }
      if (!name || !birthDate) return INVALID_INPUT();
      const onboardingStep = Math.max(account.onboardingStep, 1);
      saveAccount(state, token, { ...account, name, birthDate, consents, onboardingStep });
      return ok({ onboardingStep }, "저장했어요.");
    }),
  ],

  // ONB-02 식사·취침 시간 (설정에서도 같은 API)
  [
    "PUT",
    "/api/v1/me/meal-times",
    withAccount(({ state, token, account, body }) => {
      const keys = ["breakfastTime", "lunchTime", "dinnerTime", "bedTime"];
      if (!keys.every((key) => body?.[key])) return INVALID_INPUT();
      const onboardingStep = Math.max(account.onboardingStep, 2);
      saveAccount(state, token, { ...account, mealTimes: body, onboardingStep });
      return ok({ onboardingStep, regeneratedSlotCount: 0 }, "저장했어요.");
    }),
  ],

  // ONB-03 온보딩 끝내기
  [
    "POST",
    "/api/v1/onboarding/complete",
    withAccount(({ state, token, account, body }) => {
      if (account.onboardingStep < 2) {
        return fail(409, "ONBOARDING_STEP_INVALID", "처음부터 다시 시작해 주세요.");
      }
      const onboardedAt = new Date().toISOString();
      saveAccount(state, token, {
        ...account,
        health: body?.skipped ? null : body?.health,
        onboardingStep: 3,
        isOnboarded: true,
        onboardedAt,
      });
      return ok({ onboardedAt, hasMedication: Boolean(account.today) }, "준비가 끝났어요.");
    }),
  ],

  // ME-01 내 정보
  [
    "GET",
    "/api/v1/me",
    withAccount(({ account }) =>
      ok(
        {
          name: account.name ?? null,
          birthDate: account.birthDate ?? null,
          phone: account.phone ?? null,
          onboardingStep: account.onboardingStep,
          isOnboarded: account.isOnboarded,
          mealTimes: account.mealTimes ?? null,
          alarmEnabled: account.alarmEnabled ?? true,
        },
        "조회했어요.",
      ),
    ),
  ],

  // ME-02 휴대폰 번호
  [
    "PUT",
    "/api/v1/me/profile",
    withAccount(({ state, token, account, body }) => {
      const phone = (body?.phone ?? "").trim();
      if (phone && !/^\d{2,3}-?\d{3,4}-?\d{4}$/.test(phone)) return INVALID_INPUT();
      saveAccount(state, token, { ...account, phone: phone || null });
      return ok({ phone: phone || null }, "저장했어요.");
    }),
  ],

  // ME-03 탈퇴
  [
    "DELETE",
    "/api/v1/me",
    withAccount(({ state, token }) => {
      const accounts = { ...state.accounts };
      delete accounts[token];
      saveState({ ...state, accounts });
      return ok(null, "모든 데이터를 지웠어요.");
    }),
  ],

  // SET-01 알림 켜기·끄기
  [
    "PATCH",
    "/api/v1/me/notification-settings",
    withAccount(({ state, token, account, body }) => {
      if (typeof body?.alarmEnabled !== "boolean") return INVALID_INPUT();
      saveAccount(state, token, { ...account, alarmEnabled: body.alarmEnabled });
      return ok(
        { alarmEnabled: body.alarmEnabled },
        body.alarmEnabled ? "알림을 켰어요." : "알림을 껐어요.",
      );
    }),
  ],

  // GDN-04 내 보호자 연결 상태 (연결은 careRoutes의 GDN-03·05가 account.care에 저장)
  [
    "GET",
    "/api/v1/guardian/links/me",
    withAccount(({ account }) => {
      const { myGuardian, guardianOf } = account.care ?? {};
      return ok(
        {
          asPatient: myGuardian
            ? {
                linkId: myGuardian.linkId,
                guardianName: myGuardian.name,
                connectedAt: myGuardian.connectedAt ?? null,
              }
            : null,
          asGuardian: guardianOf
            ? {
                linkId: guardianOf.linkId,
                patientName: guardianOf.patientName,
                connectedAt: guardianOf.connectedAt,
              }
            : null,
        },
        "조회했어요.",
      );
    }),
  ],

  // TDY-01 오늘 화면
  [
    "GET",
    "/api/v1/today",
    withAccount(({ account }) => {
      const fixture = account.today;
      if (!fixture) {
        return ok(
          {
            date: kstDateString(),
            hasMedication: false,
            remainingCount: 0,
            progress: { medication: { taken: 0, total: 0 }, supplement: { taken: 0, total: 0 } },
            activeAlarm: null,
            pastMissed: [],
            slots: [],
            asNeededMedications: [],
            endedToday: [],
          },
          "조회했어요.",
        );
      }
      const remainingCount = fixture.slots
        .flatMap((slot) => slot.items)
        .filter(
          (item) => item.medicationType !== "SUPPLEMENT" && item.doseStatus !== "TAKEN",
        ).length;
      return ok(
        {
          date: kstDateString(),
          hasMedication: true,
          remainingCount,
          progress: {
            medication: countProgress(fixture, false),
            supplement: countProgress(fixture, true),
          },
          activeAlarm: account.alarmEnabled === false ? null : buildActiveAlarm(fixture),
          pastMissed: fixture.pastMissed,
          slots: fixture.slots,
          asNeededMedications: fixture.asNeededMedications,
          endedToday: fixture.endedToday,
        },
        "조회했어요.",
      );
    }),
  ],

  // SLT-01 복용 체크리스트
  [
    "GET",
    "/api/v1/slots/:slotId",
    withAccount(({ account, params }) => {
      const slot = account.today?.slots.find((item) => item.slotId === Number(params.slotId));
      if (!slot) return fail(404, "SLOT_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      const alarm = account.today.alarms.find((item) => item.slotId === slot.slotId);
      const prescriptionGroups = new Map();
      const groups = [];
      slot.items.forEach((item) => {
        const entry = { ...item };
        if (item.medicationType === "PRESCRIPTION") {
          if (!prescriptionGroups.has(item.prescriptionId)) {
            const group = {
              groupType: "PRESCRIPTION",
              prescriptionId: item.prescriptionId,
              prescriptionName: item.prescriptionName,
              items: [],
            };
            prescriptionGroups.set(item.prescriptionId, group);
            groups.push(group);
          }
          prescriptionGroups.get(item.prescriptionId).items.push(entry);
        } else {
          groups.push({ groupType: item.medicationType, items: [entry] });
        }
      });
      return ok(
        {
          slotId: slot.slotId,
          slotType: slot.slotType,
          scheduledAt: slot.scheduledAt,
          alarmStep: alarm?.alarmStep ?? 0,
          hasAfterMeal: slot.items.some((item) => item.timingType === "AFTER_MEAL"),
          hasBeforeMeal: slot.items.some((item) => item.timingType === "BEFORE_MEAL"),
          groups,
        },
        "조회했어요.",
      );
    }),
  ],

  // SLT-02 복용 체크
  [
    "POST",
    "/api/v1/slots/:slotId/take",
    withAccount(({ state, token, account, body, params }) => {
      const fixture = account.today;
      const slot = fixture?.slots.find((item) => item.slotId === Number(params.slotId));
      if (!slot) return fail(404, "SLOT_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      const ids = body?.doseRecordIds ?? [];
      if (!ids.length) return INVALID_INPUT();
      const targets = slot.items.filter((item) => ids.includes(item.doseRecordId));
      if (targets.length !== ids.length) return INVALID_INPUT();
      const already = targets.filter((item) => item.doseStatus === "TAKEN");
      if (already.length === targets.length)
        return fail(409, "ALREADY_RECORDED", "이미 기록했어요.");
      targets.forEach((item) => {
        item.doseStatus = "TAKEN";
      });
      const remainingCount = slot.items.filter(
        (item) => item.medicationType !== "SUPPLEMENT" && item.doseStatus !== "TAKEN",
      ).length;
      fixture.alarms.forEach((alarm) => {
        if (alarm.slotId === slot.slotId && remainingCount === 0) alarm.responded = true;
      });
      saveAccount(state, token, { ...account, today: fixture });
      return ok(
        {
          takenCount: targets.length - already.length,
          remainingCount,
          nextAlarmAt: remainingCount ? new Date(Date.now() + 15 * MINUTE).toISOString() : null,
          mealWarning: !body.mealTaken && targets.some((item) => item.timingType === "AFTER_MEAL"),
          alreadyRecordedIds: already.map((item) => item.doseRecordId),
        },
        "기록했어요.",
      );
    }),
  ],

  // DOS-01 지난 미복용 정정
  [
    "POST",
    "/api/v1/doses/:doseRecordId/correct",
    withAccount(({ state, token, account, body, params }) => {
      if (!["TAKEN", "NOT_TAKEN"].includes(body?.result)) return INVALID_INPUT();
      const fixture = account.today;
      const index = fixture?.pastMissed.findIndex(
        (item) => item.doseRecordId === Number(params.doseRecordId),
      );
      if (index === undefined || index < 0)
        return fail(404, "DOSE_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      fixture.pastMissed[index] = { ...fixture.pastMissed[index], doseStatus: body.result };
      saveAccount(state, token, { ...account, today: fixture });
      return ok(
        {
          doseRecordId: Number(params.doseRecordId),
          doseStatus: body.result,
          checkedVia: "PAST_CARD",
        },
        "기록했어요.",
      );
    }),
  ],

  // DOS-02 필요할 때만 약 기록
  [
    "POST",
    "/api/v1/medications/:medicationId/doses",
    withAccount(({ state, token, account, params }) => {
      const fixture = account.today;
      const medication = fixture?.asNeededMedications.find(
        (item) => item.medicationId === Number(params.medicationId),
      );
      if (!medication) return fail(404, "MEDICATION_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      medication.takenTodayCount += 1;
      fixture.nextId += 1;
      saveAccount(state, token, { ...account, today: fixture });
      return ok(
        { doseRecordId: fixture.nextId, takenTodayCount: medication.takenTodayCount },
        "기록했어요.",
        201,
      );
    }),
  ],

  // ALM-01 받을 알림
  [
    "GET",
    "/api/v1/alarms/pending",
    withAccount(({ account }) => {
      const fixture = account.today;
      const alarms =
        account.alarmEnabled === false || !fixture
          ? []
          : fixture.alarms
              .filter((alarm) => !alarm.responded)
              .map((alarm) => {
                const slot = fixture.slots.find((item) => item.slotId === alarm.slotId);
                return {
                  alarmId: alarm.alarmId,
                  alarmType: "DOSE",
                  slotId: slot.slotId,
                  slotType: slot.slotType,
                  scheduledAt: slot.scheduledAt,
                  alarmStep: alarm.alarmStep,
                  canSnooze: alarm.alarmStep < 4,
                  nextAlarmAt: new Date(Date.now() + 15 * MINUTE).toISOString(),
                  guardianNotified: false,
                  uncheckedCount: slot.items.filter((item) => item.doseStatus !== "TAKEN").length,
                  senderName: null,
                  patientName: null,
                };
              });
      return ok({ alarms, pollIntervalSeconds: 30 }, "조회했어요.");
    }),
  ],

  // ALM-02 미루기
  [
    "POST",
    "/api/v1/alarms/:alarmId/snooze",
    withAccount(({ state, token, account, params }) => {
      const alarm = account.today?.alarms.find((item) => item.alarmId === Number(params.alarmId));
      if (!alarm) return fail(404, "ALARM_NOT_FOUND", "알림을 찾을 수 없어요.");
      if (alarm.responded) return fail(409, "ALREADY_RESPONDED", "이미 기록했어요.");
      if (alarm.alarmStep >= 4) {
        return fail(400, "SNOOZE_NOT_ALLOWED", "마지막 알림이라 더 미룰 수 없어요.");
      }
      alarm.responded = true;
      const nextAlarmAt = new Date(Date.now() + 15 * MINUTE).toISOString();
      saveAccount(state, token, account);
      return ok(
        { alarmId: alarm.alarmId, nextAlarmAt, nextAlarmStep: alarm.alarmStep + 1 },
        "다시 알려드릴게요.",
      );
    }),
  ],

  // ALM-04 띄운 뒤 전달 기록
  ["POST", "/api/v1/alarms/:alarmId/displayed", withAccount(() => ok(null, "기록했어요."))],
];

// 영역별 라우트: 약 등록·약 서랍(medsRoutes), 상담(chatRoutes), 기록·보호자·건강 정보(careRoutes)
const ROUTES = [...BASE_ROUTES, ...MEDS_ROUTES, ...CHAT_ROUTES, ...CARE_ROUTES];

function matchRoute(method, path) {
  const pathname = path.split("?")[0];
  for (const [routeMethod, pattern, handler] of ROUTES) {
    if (routeMethod !== method) continue;
    const routeParts = pattern.split("/");
    const pathParts = pathname.split("/");
    if (routeParts.length !== pathParts.length) continue;
    const params = {};
    const isMatch = routeParts.every((part, index) => {
      if (part.startsWith(":")) {
        params[part.slice(1)] = pathParts[index];
        return true;
      }
      return part === pathParts[index];
    });
    if (isMatch) return { handler, params };
  }
  return null;
}

export async function handleMockRequest(method, path, body, token) {
  await new Promise((resolve) => setTimeout(resolve, MOCK_DELAY_MS));
  const matched = matchRoute(method, path);
  if (!matched) {
    console.warn(`[mock] 목 응답이 없는 API예요: ${method} ${path} (lib/api/mockServer.js에 추가)`);
    return fail(404, "NOT_FOUND", "잠시 후 다시 시도해 주세요.");
  }
  // 쿼리 문자열(?month= 등)은 params.query로 넘긴다
  const query = Object.fromEntries(new URLSearchParams(path.split("?")[1] ?? ""));
  return matched.handler(loadState(), token, body, { ...matched.params, query });
}

// 콘솔 도우미 (개발용)
function updateCurrentAccount(update) {
  const token = window.localStorage.getItem(DEVICE_TOKEN_KEY);
  const state = loadState();
  const account = getAccount(state, token);
  if (!account) {
    console.warn("[mock] 기기 토큰이 없어요. 온보딩을 먼저 마쳐 주세요.");
    return;
  }
  saveAccount(state, token, update(account));
  console.info("[mock] 바꿨어요. 화면을 새로 고쳐 주세요.");
}

if (typeof window !== "undefined") {
  window.yoyakMock = {
    seedToday: () =>
      updateCurrentAccount((account) => ({ ...account, today: buildTodayFixture() })),
    clearToday: () =>
      updateCurrentAccount((account) => {
        const next = { ...account };
        delete next.today;
        return next;
      }),
  };
}
