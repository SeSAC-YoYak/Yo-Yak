import { SLOT_LABELS, TIMING_LABELS, formatTime } from "@/lib/format";

/**
 * 확인 카드(actionCard) payload 표시·고치기 규칙.
 * CHT-06: payload는 종류별 before(바뀌기 전)·after(바뀐 뒤) 구조, 저장값 = 표시값.
 * CHT-04: 사용자가 카드에서 고친 값은 edits로 보내고 payload.after와 같은 구조다.
 * 종류별 필드는 아직 확정 전이라(CHT-06 '확인 필요'), 아는 필드만 이름·입력 방식을 붙이고
 * 모르는 필드는 값만 보여준다. 고칠 수 있는 항목도 확정 전이라 시간·용량·기간·증상 정도만 연다.
 */

const DOSE_STATUS_CARD_LABELS = {
  SCHEDULED: "예정",
  REMINDING: "알림 중",
  TAKEN: "먹었어요",
  MISSED: "체크 없음",
  NOT_TAKEN: "못 먹었어요",
};

const MEDICATION_STATUS_LABELS = {
  ACTIVE: "먹는 중",
  STOPPED: "중단",
};

// 약 등록과 같은 5개 (12/9 결정)
export const DURATION_OPTIONS = [
  { value: "TODAY", label: "오늘만" },
  { value: "THREE_DAYS", label: "3일" },
  { value: "CUSTOM", label: "직접 입력" },
  { value: "CONTINUOUS", label: "계속 먹어요" },
  { value: "AS_NEEDED", label: "필요할 때만" },
];

const toOptions = (labels) => Object.entries(labels).map(([value, label]) => ({ value, label }));

// type: text | time | number | date | select. editableFor: 이 actionType에서만 고칠 수 있음
const FIELD_DEFS = {
  doseStatus: {
    label: "복용",
    type: "select",
    options: [
      { value: "TAKEN", label: "먹었어요" },
      { value: "NOT_TAKEN", label: "못 먹었어요" },
    ],
    format: (value) => DOSE_STATUS_CARD_LABELS[value] ?? value,
    // 말로 하는 정정은 먹었어요 ↔ 못 먹었어요 (정책정의서 3번, 12/9)
    editableFor: ["CORRECT_DOSE"],
  },
  takenAt: { label: "먹은 시각", type: "time", editableFor: ["RECORD_DOSE", "CORRECT_DOSE"] },
  slotType: {
    label: "복용 시간대",
    type: "select",
    options: toOptions(SLOT_LABELS),
    format: (value) => SLOT_LABELS[value] ?? value,
    editableFor: ["UPDATE_MEDICATION"],
  },
  timingType: {
    label: "식전·식후",
    type: "select",
    options: toOptions(TIMING_LABELS),
    format: (value) => TIMING_LABELS[value] ?? value,
    editableFor: ["UPDATE_MEDICATION"],
  },
  time: { label: "복용 시각", type: "time", editableFor: ["UPDATE_MEDICATION"] },
  doseAmount: { label: "1회 용량", type: "number", editableFor: ["UPDATE_MEDICATION"] },
  durationType: {
    label: "기간",
    type: "select",
    options: DURATION_OPTIONS,
    format: (value) => DURATION_OPTIONS.find((item) => item.value === value)?.label ?? value,
    editableFor: ["UPDATE_MEDICATION"],
  },
  customDays: {
    label: "기간(일)",
    type: "number",
    format: (value) => `${value}일`,
    editableFor: ["UPDATE_MEDICATION"],
  },
  endDate: { label: "끝나는 날", type: "date", editableFor: ["UPDATE_MEDICATION"] },
  medicationStatus: {
    label: "상태",
    type: "text",
    format: (value) => MEDICATION_STATUS_LABELS[value] ?? value,
  },
  stoppedAt: { label: "멈출 날", type: "date" },
  // 부작용 의심 기록 (최종 목업: 증상 / 시점 / 관련 가능성 있는 약)
  symptom: { label: "증상", type: "text", editableFor: ["REPORT_SIDE_EFFECT"] },
  occurredAt: { label: "시점", type: "text", editableFor: ["REPORT_SIDE_EFFECT"] },
  relatedMedicationNames: {
    label: "관련 가능성 있는 약",
    type: "text",
    format: (value) => (Array.isArray(value) ? value.join(", ") : value),
  },
};

// 표시하지 않는 내부 값 (id, 단위는 용량 옆에 붙임)
const HIDDEN_KEYS = ["doseUnit"];

function isIsoDateTime(value) {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value);
}

export function formatFieldValue(key, value, context = {}) {
  if (value === null || value === undefined || value === "") return "-";
  const def = FIELD_DEFS[key];
  if (def?.format) return String(def.format(value));
  if (def?.type === "time" && isIsoDateTime(value)) return formatTime(value);
  if (key === "doseAmount" && context.doseUnit) return `${value}${context.doseUnit}`;
  if (typeof value === "boolean") return value ? "예" : "아니요";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return "";
  return String(value);
}

/**
 * 카드에 보여줄 줄 목록. after에 있는 값을 기준으로, before에 다른 값이 있으면 "전 → 후"로 보여준다.
 * payload에 before·after가 없으면 payload의 값만 보여준다.
 */
export function buildActionRows(actionType, payload = {}) {
  const before = payload.before ?? {};
  const after = payload.after ?? {};
  const hasAfter = Object.keys(after).length > 0;
  const source = hasAfter ? after : before;
  const doseUnit = after.doseUnit ?? before.doseUnit ?? payload.doseUnit;

  return Object.keys(source)
    .filter((key) => !HIDDEN_KEYS.includes(key))
    .filter((key) => typeof source[key] !== "object" || Array.isArray(source[key]))
    .map((key) => {
      const def = FIELD_DEFS[key];
      const hasBefore = hasAfter && key in before && before[key] !== after[key];
      return {
        key,
        label: def?.label ?? key,
        type: def?.type ?? "text",
        options: def?.options,
        value: source[key],
        beforeValue: hasBefore ? before[key] : undefined,
        hasBefore,
        isEditable: hasAfter && Boolean(def?.editableFor?.includes(actionType)),
        doseUnit,
      };
    });
}

// 사용자가 고친 값만 골라 edits로 만든다. 바뀐 게 없으면 null
export function buildEdits(rows, draft) {
  const edits = {};
  rows.forEach((row) => {
    if (!row.isEditable || !(row.key in draft)) return;
    const raw = draft[row.key];
    // 비워 둔 칸은 고치지 않은 것으로 본다
    if (raw === "" || raw === toInputValue(row)) return;
    if (row.type === "number") {
      edits[row.key] = Number(raw);
    } else if (row.type === "time" && isIsoDateTime(row.value)) {
      // 서버 값이 ISO 시각이면 같은 형식으로 돌려준다 (edits = payload.after와 같은 구조)
      edits[row.key] = `${row.value.slice(0, 11)}${raw}:00${row.value.slice(19)}`;
    } else {
      edits[row.key] = raw;
    }
  });
  return Object.keys(edits).length > 0 ? edits : null;
}

// 입력 칸에 넣을 값 (ISO 시각은 HH:MM로)
export function toInputValue(row) {
  if (row.type === "time" && isIsoDateTime(row.value)) return formatTime(row.value);
  return row.value === null || row.value === undefined ? "" : String(row.value);
}
