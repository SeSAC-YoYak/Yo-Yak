// 화면 표시용 변환. 서버 시각은 ISO(+09:00)로 온다.

export const SLOT_LABELS = {
  BREAKFAST: "아침",
  LUNCH: "점심",
  DINNER: "저녁",
  BEDTIME: "취침 전",
};

export const TIMING_LABELS = {
  AFTER_MEAL: "식후",
  BEFORE_MEAL: "식전",
  BEDTIME: "취침 전",
};

// 복용 상태 (정책정의서 Enum 그대로)
export const DOSE_STATUS_LABELS = {
  SCHEDULED: "예정",
  REMINDING: "알림 중",
  TAKEN: "복용",
  MISSED: "미복용",
  NOT_TAKEN: "못 먹음",
};

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

function toKstDate(value) {
  const date = value instanceof Date ? value : new Date(value);
  // 서버 기준 시각(KST)으로 보여준다 (코드 컨벤션: 시각은 KST)
  return new Date(date.getTime() + (date.getTimezoneOffset() + 540) * 60000);
}

// "13:00"
export function formatTime(value) {
  if (!value) return "";
  const date = toKstDate(value);
  return `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
}

// "12월 21일 (월)"
export function formatMonthDay(value) {
  const date = toKstDate(value);
  return `${date.getMonth() + 1}월 ${date.getDate()}일 (${WEEKDAYS[date.getDay()]})`;
}

// "12월 21일 월요일"
export function formatFullDate(value) {
  const date = toKstDate(value);
  return `${date.getMonth() + 1}월 ${date.getDate()}일 ${WEEKDAYS[date.getDay()]}요일`;
}

// "2026-12-20" → "12/20"
export function formatShortDate(ymd) {
  const [, month, day] = ymd.split("-").map(Number);
  return `${month}/${day}`;
}

// "1954-03-15" → "1954.03.15"
export function formatBirthDate(ymd) {
  return ymd ? ymd.replaceAll("-", ".") : "";
}

export function addMinutesIso(value, minutes) {
  return new Date(new Date(value).getTime() + minutes * 60000).toISOString();
}
