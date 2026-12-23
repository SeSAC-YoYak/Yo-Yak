// 목 서버 라우트 (영역별). 형식: [method, "/api/v1/path/:param", handler]
// handler는 core.js의 withAccount(({ state, token, account, body, params }) => ok(...)) 로 만든다.
//
// 복용 기록(REC-01·02)·보호자(GDN-01~03, 05~08)·건강 정보(HLT-01~05). 모두 개발용 예시 데이터다.
// - 이 영역의 목 상태는 account.care에 둔다. 건강 정보는 온보딩(ONB-03)과 같은 account.health를 쓴다.
// - GDN-04(연결 상태)는 mockServer.js 기본 라우트가 항상 '연결 없음'을 돌려준다 (여기서 다시 정의하지 않음).
//   그래서 목에서는 기록 탭 버튼·보호자 연결 화면의 '연결됨'이 보이지 않는다.
//   보호자 화면(SCR-060·061)은 GDN-03에 예시 코드 DEMO2026을 넣으면 account.care.guardianOf가 생겨 볼 수 있다.
//   (주소 /guardian 으로 바로 들어가 확인)
// - 목 서버는 쿼리 문자열을 handler에 넘기지 않아 REC-01은 항상 이번 달을 돌려준다.
import {
  INVALID_INPUT,
  MINUTE,
  fail,
  kstDateString,
  kstIso,
  ok,
  saveAccount,
  withAccount,
} from "./core";
import { DISEASE_CHIPS } from "@/lib/constants/healthChips";

const DAY_MS = 24 * 60 * MINUTE;
const YMD_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const DAY_OF_WEEK = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];

// GDN-03 시연용 코드: 연결 성공 / 상대가 공유에 동의하지 않음
const DEMO_INVITE_CODE = "DEMO2026";
const NO_SHARE_INVITE_CODE = "NOSHARE1";
const DEMO_PATIENT = { patientId: 9001, name: "예시 복약자", phone: "010-0000-0000" };

const FOOD_NAMES = {
  CRAB: "게",
  SHRIMP: "새우",
  OYSTER: "굴",
  SOY: "대두",
  MILK: "우유",
  PEANUT: "땅콩",
  WHEAT: "밀",
};

// 예시 회차 (보호자 화면·기록 화면 공통)
const EXAMPLE_SLOTS = [
  { slotType: "BREAKFAST", time: "08:30", medications: ["예시 처방 (예시정 A · 예시정 B)"] },
  { slotType: "LUNCH", time: "13:00", medications: ["예시 일반약"] },
  { slotType: "DINNER", time: "19:00", medications: ["예시 처방 (예시정 A · 예시정 B)"] },
];

function getCare(account) {
  return account.care ?? {};
}

function saveCare(state, token, account, patch) {
  saveAccount(state, token, { ...account, care: { ...getCare(account), ...patch } });
}

function weekdayOf(ymd) {
  return new Date(`${ymd}T00:00:00Z`).getUTCDay();
}

function addDays(ymd, days) {
  return new Date(Date.parse(`${ymd}T00:00:00Z`) + days * DAY_MS).toISOString().slice(0, 10);
}

function isValidYmd(value) {
  return YMD_PATTERN.test(value ?? "") && !Number.isNaN(Date.parse(`${value}T00:00:00Z`));
}

function addMinutes(iso, minutes) {
  return new Date(Date.parse(iso) + minutes * MINUTE).toISOString();
}

// ---- 보호자 화면용 예시 회차 ----
function exampleSlotStatus(date, index, today) {
  if (date > today) return "SCHEDULED";
  const day = Number(date.slice(8));
  if (date < today) {
    if (day % 4 === 0 && index === 2) return "MISSED";
    if (day % 5 === 0 && index === 1) return "NOT_TAKEN";
    return "TAKEN";
  }
  const minutesSince = (Date.now() - Date.parse(kstIso(date, EXAMPLE_SLOTS[index].time))) / MINUTE;
  if (minutesSince < 0) return "SCHEDULED";
  if (index === 0) return "TAKEN";
  // 정책정의서 3번: 첫 알림 뒤 75분까지 체크가 없으면 MISSED
  return minutesSince < 75 ? "REMINDING" : "MISSED";
}

function buildGuardianSlots(date, today) {
  return EXAMPLE_SLOTS.map((slot, index) => {
    const scheduledAt = kstIso(date, slot.time);
    const status = exampleSlotStatus(date, index, today);
    return {
      slotId: Number(date.replaceAll("-", "")) * 10 + index,
      slotType: slot.slotType,
      scheduledAt,
      medications: slot.medications,
      status,
      takenAt: status === "TAKEN" ? addMinutes(scheduledAt, 11) : null,
      recordedVia: status === "TAKEN" ? "ALARM" : null,
      takenAfterMissed: false,
    };
  });
}

function summarizeGuardianDay(slots, isToday) {
  const now = Date.now();
  return {
    taken: slots.filter((slot) => slot.status === "TAKEN").length,
    elapsed: slots.filter((slot) => Date.parse(slot.scheduledAt) <= now).length,
    scheduled: slots.length,
    remaining: isToday
      ? slots.filter((slot) => ["SCHEDULED", "REMINDING"].includes(slot.status)).length
      : 0,
  };
}

function buildStatusCard(todaySlots, nudges) {
  const pick = (slot, status, message) => {
    const isWarn = ["UNCHECKED_30M", "MISSED"].includes(status);
    return {
      status,
      slotId: slot.slotId,
      slotType: slot.slotType,
      scheduledAt: slot.scheduledAt,
      alarmStep: status === "MISSED" ? 4 : status === "UNCHECKED_30M" ? 3 : 1,
      uncheckedMedications: isWarn ? slot.medications : [],
      message,
      canNudge: isWarn,
      lastNudgedAt: nudges?.[slot.slotId] ?? null,
    };
  };
  const reminding = todaySlots.find((slot) => slot.status === "REMINDING");
  if (reminding) {
    const minutesSince = (Date.now() - Date.parse(reminding.scheduledAt)) / MINUTE;
    return minutesSince >= 30
      ? pick(reminding, "UNCHECKED_30M", "알림을 보냈는데 아직 답이 없어요")
      : pick(reminding, "CHECKING", "알림이 갔어요. 30분이 지나도 안 드시면 알려드릴게요.");
  }
  const missed = [...todaySlots].reverse().find((slot) => slot.status === "MISSED");
  if (missed) {
    return pick(missed, "MISSED", "마지막 알림 뒤에도 안 드셔서 미복용으로 기록했어요");
  }
  const next = todaySlots.find((slot) => slot.status === "SCHEDULED");
  if (next) {
    return pick(next, "NEXT_ALARM", "지금까지 오늘 약을 잘 드셨어요.");
  }
  const last = todaySlots[todaySlots.length - 1];
  return last
    ? pick(last, "TAKEN", "오늘 약을 모두 드셨어요.")
    : { status: "NONE", uncheckedMedications: [], canNudge: false, message: null };
}

function weekStartOf(today) {
  return addDays(today, -weekdayOf(today));
}

// ---- 복용 기록(본인) 예시 ----
function exampleDayStatus(date, today) {
  if (date > today) return null;
  // 2026년 11월 전은 기록이 없는 달로 둔다 (빈 상태 확인용)
  if (date < "2026-11-01") return "NO_RECORD";
  const day = Number(date.slice(8));
  if (day % 9 === 0) return "NO_RECORD";
  if (day % 11 === 5) return "NOT_TAKEN";
  if (day % 7 === 3) return "PARTIAL_MISSED";
  return "ALL_TAKEN";
}

function buildRecordItem(displayName, doseStatus, scheduledAt) {
  return {
    displayName,
    doseStatus,
    takenAt: doseStatus === "TAKEN" ? addMinutes(scheduledAt, 12) : null,
    checkedVia: doseStatus === "TAKEN" ? "CHECKLIST" : null,
  };
}

function buildExampleDayRecord(date, status) {
  if (!status || status === "NO_RECORD") return { date, slots: [], supplements: [] };
  const breakfastAt = kstIso(date, "08:30");
  const dinnerAt = kstIso(date, "19:00");
  const dinnerStatus = status === "ALL_TAKEN" ? "TAKEN" : "MISSED";
  const breakfastStatus = status === "NOT_TAKEN" ? "MISSED" : "TAKEN";
  return {
    date,
    slots: [
      {
        slotType: "BREAKFAST",
        scheduledAt: breakfastAt,
        medicationCount: 2,
        maxAlarmStep: breakfastStatus === "TAKEN" ? 1 : 4,
        items: [
          buildRecordItem("예시정 A", breakfastStatus, breakfastAt),
          buildRecordItem("예시정 B", breakfastStatus, breakfastAt),
        ],
      },
      {
        slotType: "DINNER",
        scheduledAt: dinnerAt,
        medicationCount: 2,
        maxAlarmStep: dinnerStatus === "TAKEN" ? 1 : 4,
        items: [
          buildRecordItem(
            "예시정 A",
            status === "PARTIAL_MISSED" ? "TAKEN" : dinnerStatus,
            dinnerAt,
          ),
          buildRecordItem("예시정 B", dinnerStatus, dinnerAt),
        ],
      },
    ],
    supplements: [
      {
        ...pickSupplement(
          buildRecordItem("예시 영양제", status === "NOT_TAKEN" ? "MISSED" : "TAKEN", breakfastAt),
        ),
        plannedCount: 1,
        takenCount: status === "NOT_TAKEN" ? 0 : 1,
      },
      // 일부 놓친 날: 하루 2번 영양제를 아침 1번만 먹음 (REC-02 takenCount/plannedCount)
      ...(status === "PARTIAL_MISSED"
        ? [{ displayName: "예시 칼슘", doseStatus: "MISSED", takenAt: breakfastAt, takenCount: 1, plannedCount: 2 }]
        : []),
    ],
  };
}

function pickSupplement({ displayName, doseStatus, takenAt }) {
  return { displayName, doseStatus, takenAt };
}

// 오늘 화면 예시(yoyakMock.seedToday)가 있으면 오늘 기록은 그 데이터로 만든다
function buildTodayRecordFromFixture(date, fixture) {
  const slots = fixture.slots
    .map((slot) => {
      const medicationItems = slot.items.filter((item) => item.medicationType !== "SUPPLEMENT");
      const alarm = fixture.alarms.find((item) => item.slotId === slot.slotId);
      return {
        slotType: slot.slotType,
        scheduledAt: slot.scheduledAt,
        medicationCount: medicationItems.length,
        maxAlarmStep: alarm?.alarmStep ?? (Date.parse(slot.scheduledAt) <= Date.now() ? 1 : 0),
        items: medicationItems.map((item) =>
          buildRecordItem(item.displayName, item.doseStatus, slot.scheduledAt),
        ),
      };
    })
    .filter((slot) => slot.items.length > 0);
  const supplements = fixture.slots.flatMap((slot) =>
    slot.items
      .filter((item) => item.medicationType === "SUPPLEMENT")
      .map((item) => ({
        displayName: item.displayName,
        doseStatus: item.doseStatus,
        takenAt: item.doseStatus === "TAKEN" ? addMinutes(slot.scheduledAt, 10) : null,
        takenCount: item.doseStatus === "TAKEN" ? 1 : 0,
        plannedCount: 1,
      })),
  );
  return { date, slots, supplements };
}

// ---- 건강 정보 ----
function buildHealthResponse(account) {
  const health = account.health ?? {};
  const care = getCare(account);
  const diseaseNames = Object.fromEntries(DISEASE_CHIPS.map((chip) => [chip.code, chip.label]));
  return {
    drugAllergies: (health.drugAllergies ?? []).map((allergy, index) => ({
      allergyId: index + 1,
      ...allergy,
    })),
    foodAllergies: (health.foodAllergenCodes ?? []).map((code, index) => ({
      allergyId: 100 + index,
      allergenGroupCode: code,
      name: FOOD_NAMES[code] ?? code,
    })),
    diseases: (health.diseaseCodes ?? []).map((code) => ({
      diseaseCode: code,
      name: diseaseNames[code] ?? code,
    })),
    surgeries: (health.surgeries ?? []).map((surgery, index) => ({
      surgeryId: index + 1,
      surgeryName: surgery.surgeryName,
      surgeryDate: surgery.surgeryDate ?? null,
    })),
    isPregnant: health.isPregnant ?? null,
    isLactating: health.isLactating ?? null,
    healthCheckedAt: care.healthCheckedAt ?? account.onboardedAt ?? null,
    // GDN-04 목이 항상 연결 없음이라 보호자 이름도 기본 null. 직접 넣으려면 account.care.myGuardian = { name, phone }
    guardianName: care.myGuardian?.name ?? null,
  };
}

function exampleMedications(account) {
  const fixture = account.today;
  if (!fixture) return { medications: [], supplements: [] };
  const seen = new Map();
  fixture.slots
    .flatMap((slot) => slot.items)
    .forEach((item) => {
      if (!seen.has(item.medicationId)) seen.set(item.medicationId, item);
    });
  const items = [...seen.values()];
  return {
    medications: items
      .filter((item) => item.medicationType !== "SUPPLEMENT")
      .map((item) => ({
        medicationId: item.medicationId,
        displayName: item.displayName,
        doseText: `1회 ${item.doseAmount}${item.doseUnit}`,
      })),
    supplements: items
      .filter((item) => item.medicationType === "SUPPLEMENT")
      .map((item) => ({ medicationId: item.medicationId, displayName: item.displayName })),
  };
}

function requireGuardian(account) {
  return getCare(account).guardianOf
    ? null
    : fail(403, "GUARDIAN_NOT_CONNECTED", "접근 권한이 없습니다.");
}

export const CARE_ROUTES = [
  // REC-01 월간 복용 기록 (?month=YYYY-MM, 없으면 이번 달. 지난 달은 말일까지, 이번 달은 오늘까지)
  [
    "GET",
    "/api/v1/records",
    withAccount(({ params }) => {
      const today = kstDateString();
      const currentMonth = today.slice(0, 7);
      const month = params?.query?.month ?? currentMonth;
      const [year, monthNumber] = month.split("-").map(Number);
      const daysInMonth = new Date(year, monthNumber, 0).getDate();
      const lastDay =
        month === currentMonth ? Number(today.slice(8)) : month < currentMonth ? daysInMonth : 0;
      const days = Array.from({ length: lastDay }, (_, index) => {
        const date = `${month}-${String(index + 1).padStart(2, "0")}`;
        return { date, status: exampleDayStatus(date, today) };
      });
      const scored = days.filter((day) => day.status !== "NO_RECORD");
      const score = { ALL_TAKEN: 1, PARTIAL_MISSED: 0.5, NOT_TAKEN: 0 };
      const medicationRate = scored.length
        ? Math.round(
            (scored.reduce((sum, day) => sum + score[day.status], 0) / scored.length) * 100,
          ) / 100
        : null;
      return ok(
        {
          month,
          summary: { medicationRate, supplementRate: scored.length ? 0.78 : null },
          days,
        },
        "조회했어요.",
      );
    }),
  ],

  // REC-02 날짜 상세 기록
  [
    "GET",
    "/api/v1/records/:date",
    withAccount(({ account, params }) => {
      const { date } = params;
      if (!isValidYmd(date)) return INVALID_INPUT();
      const today = kstDateString();
      if (date === today && account.today) {
        return ok(buildTodayRecordFromFixture(date, account.today), "조회했어요.");
      }
      return ok(buildExampleDayRecord(date, exampleDayStatus(date, today)), "조회했어요.");
    }),
  ],

  // GDN-01 내 초대 코드 (목: 기기 토큰으로 만든 고정 코드)
  [
    "GET",
    "/api/v1/me/invite-code",
    withAccount(({ token, account }) => {
      const care = getCare(account);
      const invite = care.inviteCode ?? {
        code: token
          .replace(/[^a-zA-Z0-9]/g, "")
          .slice(0, 8)
          .toUpperCase(),
        isFixed: true,
        expiresAt: null,
      };
      return ok(
        { ...invite, canShareWithGuardian: account.consents?.guardianShare !== false },
        "조회했어요.",
      );
    }),
  ],

  // GDN-02 초대 코드 새로 만들기 (Should)
  [
    "POST",
    "/api/v1/me/invite-code",
    withAccount(({ state, token, account }) => {
      const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
      const code = Array.from(
        { length: 8 },
        () => alphabet[Math.floor(Math.random() * alphabet.length)],
      ).join("");
      const expiresAt = kstIso(kstDateString(7), "23:59");
      const inviteCode = { code, isFixed: false, expiresAt };
      saveCare(state, token, account, { inviteCode });
      return ok(inviteCode, "새 초대 코드를 만들었어요.", 201);
    }),
  ],

  // GDN-03 보호자 연결 (목: DEMO2026이면 예시 복약자와 연결)
  [
    "POST",
    "/api/v1/guardian/links",
    withAccount(({ state, token, account, body }) => {
      const inviteCode = String(body?.inviteCode ?? "").toUpperCase();
      if (!inviteCode) return INVALID_INPUT();
      if (getCare(account).guardianOf) {
        return fail(
          409,
          "GUARDIAN_ALREADY_CONNECTED",
          "이미 연결된 보호자가 있어요. 연결을 해제한 뒤 다시 시도해 주세요.",
        );
      }
      if (inviteCode === NO_SHARE_INVITE_CODE) {
        return fail(403, "GUARDIAN_SHARE_NOT_AGREED", "상대방이 보호자 공유에 동의하지 않았어요.");
      }
      if (inviteCode !== DEMO_INVITE_CODE) {
        return fail(400, "INVITE_CODE_INVALID", "초대 코드를 다시 확인해 주세요.");
      }
      const guardianOf = {
        linkId: 5001,
        patientName: DEMO_PATIENT.name,
        connectedAt: new Date().toISOString(),
      };
      saveCare(state, token, account, { guardianOf });
      return ok(
        {
          linkId: guardianOf.linkId,
          patient: { name: DEMO_PATIENT.name },
          connectedAt: guardianOf.connectedAt,
        },
        "연결했어요.",
        201,
      );
    }),
  ],

  // GDN-05 보호자 연결 해제
  [
    "DELETE",
    "/api/v1/guardian/links/:linkId",
    withAccount(({ state, token, account, params }) => {
      const care = getCare(account);
      const linkId = Number(params.linkId);
      if (care.guardianOf?.linkId === linkId) {
        saveCare(state, token, account, { guardianOf: null });
      } else if (care.myGuardian?.linkId === linkId) {
        saveCare(state, token, account, { myGuardian: null });
      } else {
        return fail(404, "LINK_NOT_FOUND", "연결 정보를 찾을 수 없어요.");
      }
      return ok(
        { linkId, linkStatus: "DISCONNECTED", disconnectedAt: new Date().toISOString() },
        "연결을 해제했어요.",
      );
    }),
  ],

  // GDN-06 ○○ 님 복약 현황
  [
    "GET",
    "/api/v1/guardian/dashboard",
    withAccount(({ account }) => {
      const denied = requireGuardian(account);
      if (denied) return denied;
      const today = kstDateString();
      const weekStart = weekStartOf(today);
      const weekDays = Array.from({ length: 7 }, (_, index) => {
        const date = addDays(weekStart, index);
        const slots = buildGuardianSlots(date, today);
        const summary = summarizeGuardianDay(slots, date === today);
        return {
          date,
          dayOfWeek: DAY_OF_WEEK[index],
          taken: summary.taken,
          elapsed: summary.elapsed,
          scheduled: summary.scheduled,
          hasMissed: slots.some((slot) => ["MISSED", "NOT_TAKEN"].includes(slot.status)),
          isToday: date === today,
          isFuture: date > today,
        };
      });
      const taken = weekDays.reduce((sum, day) => sum + day.taken, 0);
      const total = weekDays.reduce((sum, day) => sum + day.elapsed, 0);
      return ok(
        {
          patient: DEMO_PATIENT,
          statusCard: buildStatusCard(buildGuardianSlots(today, today), getCare(account).nudges),
          weeklyAdherence: {
            weekStart,
            weekEnd: addDays(weekStart, 6),
            rate: total ? Math.round((taken / total) * 100) / 100 : null,
            taken,
            total,
            days: weekDays,
          },
          health: {
            drugAllergies: ["아스피린·소염진통제"],
            foodAllergies: ["굴"],
            diseases: ["고혈압", "당뇨병"],
            surgeries: [{ surgeryName: "예시 수술", surgeryDate: "2015-06-01" }],
          },
          medications: [
            {
              medicationId: 1,
              displayName: "예시정 A",
              medicationType: "PRESCRIPTION",
              prescriptionName: "예시 처방",
              doseText: "1회 1정 · 하루 2번",
              isRegisteredByGuardian: false,
            },
            {
              medicationId: 2,
              displayName: "예시정 B",
              medicationType: "PRESCRIPTION",
              prescriptionName: "예시 처방",
              doseText: "1회 1정 · 하루 2번",
              isRegisteredByGuardian: false,
            },
            {
              medicationId: 3,
              displayName: "예시 일반약",
              medicationType: "OTC",
              prescriptionName: null,
              doseText: "1회 1정 · 점심 식후",
              isRegisteredByGuardian: true,
            },
            {
              medicationId: 5,
              displayName: "예시 영양제",
              medicationType: "SUPPLEMENT",
              prescriptionName: null,
              doseText: "1회 1캡슐 · 아침",
              isRegisteredByGuardian: false,
            },
          ],
        },
        "조회했어요.",
      );
    }),
  ],

  // GDN-07 알림 한 번 더 (같은 회차 1분 안에 다시 보내면 429)
  [
    "POST",
    "/api/v1/guardian/nudge",
    withAccount(({ state, token, account, body }) => {
      const denied = requireGuardian(account);
      if (denied) return denied;
      const slotId = Number(body?.slotId);
      if (!slotId) return INVALID_INPUT();
      const today = kstDateString();
      const slot = buildGuardianSlots(today, today).find((item) => item.slotId === slotId);
      if (!slot) return fail(404, "SLOT_NOT_FOUND", "약 정보를 찾을 수 없습니다.");
      if (slot.status === "TAKEN") return fail(409, "ALREADY_TAKEN", "이미 드셨어요.");
      const nudges = getCare(account).nudges ?? {};
      const lastNudgedAt = nudges[slotId];
      if (lastNudgedAt && Date.now() - Date.parse(lastNudgedAt) < MINUTE) {
        return fail(429, "NUDGE_TOO_FREQUENT", "잠시 후 다시 보낼 수 있어요.");
      }
      const deliverAt = new Date().toISOString();
      saveCare(state, token, account, { nudges: { ...nudges, [slotId]: deliverAt } });
      return ok(
        { alarmId: Date.now() % 100000, deliverAt },
        `${DEMO_PATIENT.name} 님께 알림을 보냈어요 · 답을 기다리는 중`,
        201,
      );
    }),
  ],

  // GDN-08 복약자 날짜별 약 복용 상세 (이번 주만)
  [
    "GET",
    "/api/v1/guardian/records/:date",
    withAccount(({ account, params }) => {
      const denied = requireGuardian(account);
      if (denied) return denied;
      const { date } = params;
      const today = kstDateString();
      const weekStart = weekStartOf(today);
      const weekEnd = addDays(weekStart, 6);
      if (!isValidYmd(date) || date < weekStart || date > weekEnd) return INVALID_INPUT();
      const isToday = date === today;
      const slots = buildGuardianSlots(date, today).map((slot) => {
        const item = { ...slot };
        delete item.slotId;
        return item;
      });
      return ok(
        {
          patient: { patientId: DEMO_PATIENT.patientId, name: DEMO_PATIENT.name },
          date,
          dayOfWeek: DAY_OF_WEEK[weekdayOf(date)],
          isToday,
          isFuture: date > today,
          summary: summarizeGuardianDay(slots, isToday),
          prevDate: date === weekStart ? null : addDays(date, -1),
          nextDate: date === weekEnd ? null : addDays(date, 1),
          slots,
        },
        "조회했어요.",
      );
    }),
  ],

  // HLT-01 내 건강 정보
  [
    "GET",
    "/api/v1/me/health",
    withAccount(({ account }) => ok(buildHealthResponse(account), "조회했어요.")),
  ],

  // HLT-02 내 건강 정보 수정 (통째로 바꿈)
  [
    "PUT",
    "/api/v1/me/health",
    withAccount(({ state, token, account, body }) => {
      if (!body || !Array.isArray(body.drugAllergies) || !Array.isArray(body.diseaseCodes)) {
        return INVALID_INPUT();
      }
      const today = kstDateString();
      if (
        (body.surgeries ?? []).some((surgery) => surgery.surgeryDate && surgery.surgeryDate > today)
      ) {
        return INVALID_INPUT();
      }
      const next = {
        ...account,
        health: {
          drugAllergies: body.drugAllergies,
          foodAllergenCodes: body.foodAllergenCodes ?? [],
          diseaseCodes: body.diseaseCodes,
          surgeries: body.surgeries ?? [],
          isPregnant: body.isPregnant ?? null,
          isLactating: body.isLactating ?? null,
        },
        care: { ...getCare(account), healthCheckedAt: new Date().toISOString() },
      };
      saveAccount(state, token, next);
      return ok(buildHealthResponse(next), "저장했어요.");
    }),
  ],

  // HLT-03 시술·수술 일정 목록
  [
    "GET",
    "/api/v1/procedures",
    withAccount(({ account }) =>
      ok({ procedures: getCare(account).procedures ?? [] }, "조회했어요."),
    ),
  ],

  // HLT-04 시술·수술 일정 등록
  [
    "POST",
    "/api/v1/procedures",
    withAccount(({ state, token, account, body }) => {
      const procedureType = String(body?.procedureType ?? "").trim();
      const held = body?.heldMedications ?? [];
      if (
        !procedureType ||
        procedureType.length > 100 ||
        !isValidYmd(body?.scheduledDate) ||
        held.some(
          (item) =>
            !isValidYmd(item.holdStartDate) ||
            !isValidYmd(item.holdEndDate) ||
            item.holdEndDate < item.holdStartDate,
        )
      ) {
        return INVALID_INPUT();
      }
      const { medications, supplements } = exampleMedications(account);
      const names = new Map(
        [...medications, ...supplements].map((item) => [item.medicationId, item.displayName]),
      );
      if (held.some((item) => !names.has(item.medicationId))) {
        return fail(403, "FORBIDDEN", "접근 권한이 없습니다.");
      }
      const care = getCare(account);
      const procedureId = care.nextProcedureId ?? 1;
      const procedure = {
        procedureId,
        procedureType,
        scheduledDate: body.scheduledDate,
        heldMedications: held.map((item) => ({
          medicationId: item.medicationId,
          displayName: names.get(item.medicationId),
          holdStartDate: item.holdStartDate,
          holdEndDate: item.holdEndDate,
        })),
      };
      saveCare(state, token, account, {
        procedures: [...(care.procedures ?? []), procedure],
        nextProcedureId: procedureId + 1,
      });
      return ok({ procedureId }, "저장했어요.", 201);
    }),
  ],

  // HLT-05 응급 정보 카드
  [
    "GET",
    "/api/v1/me/emergency-card",
    withAccount(({ account }) => {
      const health = buildHealthResponse(account);
      const { medications, supplements } = exampleMedications(account);
      const myGuardian = getCare(account).myGuardian;
      return ok(
        {
          name: account.name ?? null,
          birthDate: account.birthDate ?? null,
          allergies: [
            ...health.drugAllergies.map((allergy) => allergy.inputName),
            ...health.foodAllergies.map((allergy) => allergy.name),
          ],
          medications: medications.map(({ displayName, doseText }) => ({ displayName, doseText })),
          supplements: supplements.map(({ displayName }) => ({ displayName })),
          diseases: health.diseases.map((disease) => disease.name),
          guardian: myGuardian ? { name: myGuardian.name, phone: myGuardian.phone ?? null } : null,
        },
        "조회했어요.",
      );
    }),
  ],

  // DRW-01 약 서랍 (SCR-074 멈출 약 고르기용 최소 응답).
  // medsRoutes.js가 먼저 합쳐지므로 약 서랍 담당이 DRW-01 목을 만들면 그쪽이 쓰인다.
  [
    "GET",
    "/api/v1/medications",
    withAccount(({ account }) => {
      const { medications, supplements } = exampleMedications(account);
      return ok(
        {
          counts: { prescription: 0, otc: medications.length, supplement: supplements.length },
          warningSummary: null,
          warningUnavailable: false,
          prescriptions: [],
          otc: medications.map((item) => ({
            ...item,
            isAsNeeded: false,
            isRegisteredByGuardian: false,
            warningTypes: [],
          })),
          supplements: supplements.map((item) => ({
            ...item,
            doseText: "",
            isRegisteredByGuardian: false,
          })),
        },
        "조회했어요.",
      );
    }),
  ],
];
