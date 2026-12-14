// 복용 기록·보호자 화면의 날짜 계산. 날짜는 모두 KST "YYYY-MM-DD" 문자열로 다룬다 (코드 컨벤션: 시각은 KST).
import { formatFullDate, formatMonthDay } from "@/lib/format";

const KST_OFFSET_MS = 9 * 60 * 60 * 1000;
const YMD_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const MONTH_PATTERN = /^\d{4}-\d{2}$/;

export const WEEKDAY_LABELS = ["일", "월", "화", "수", "목", "금", "토"];

// GDN-06·08 dayOfWeek → 요일 글자
export const DAY_OF_WEEK_LABELS = {
  SUN: "일",
  MON: "월",
  TUE: "화",
  WED: "수",
  THU: "목",
  FRI: "금",
  SAT: "토",
};

export function getKstToday() {
  return new Date(Date.now() + KST_OFFSET_MS).toISOString().slice(0, 10);
}

export function getKstMonth() {
  return getKstToday().slice(0, 7);
}

export function isValidYmd(value) {
  if (!value || !YMD_PATTERN.test(value)) return false;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

export function isValidMonth(value) {
  return (
    Boolean(value) &&
    MONTH_PATTERN.test(value) &&
    Number(value.slice(5)) >= 1 &&
    Number(value.slice(5)) <= 12
  );
}

// "2026-12" + 1 → "2027-01"
export function shiftMonth(month, delta) {
  const [year, monthNumber] = month.split("-").map(Number);
  const date = new Date(Date.UTC(year, monthNumber - 1 + delta, 1));
  return date.toISOString().slice(0, 7);
}

// "2026-12" → "2026년 12월"
export function formatMonthTitle(month) {
  const [year, monthNumber] = month.split("-").map(Number);
  return `${year}년 ${monthNumber}월`;
}

// 월간 캘린더 칸: 1일 앞 빈칸 수와 그달 날짜 목록
export function buildMonthDates(month) {
  const [year, monthNumber] = month.split("-").map(Number);
  const leadingBlankCount = new Date(Date.UTC(year, monthNumber - 1, 1)).getUTCDay();
  const dayCount = new Date(Date.UTC(year, monthNumber, 0)).getUTCDate();
  const dates = Array.from(
    { length: dayCount },
    (_, index) => `${month}-${String(index + 1).padStart(2, "0")}`,
  );
  return { leadingBlankCount, dates };
}

function toNoonIso(ymd) {
  return `${ymd}T12:00:00+09:00`;
}

// "2026-12-01" → "12월 1일 (화)"
export function formatYmdShort(ymd) {
  return formatMonthDay(toNoonIso(ymd));
}

// "2026-12-01" → "12월 1일 화요일"
export function formatYmdFull(ymd) {
  return formatFullDate(toNoonIso(ymd));
}

// "2026-12-01" → "화"
export function getWeekdayLabel(ymd) {
  const [year, month, day] = ymd.split("-").map(Number);
  return WEEKDAY_LABELS[new Date(Date.UTC(year, month - 1, day)).getUTCDay()];
}

// "2026-11-29", "2026-12-05" → "11.29 – 12.5"
export function formatWeekRange(startYmd, endYmd) {
  const toDot = (ymd) => {
    const [, month, day] = ymd.split("-").map(Number);
    return `${month}.${day}`;
  };
  return `${toDot(startYmd)} – ${toDot(endYmd)}`;
}

// 복용률 0~1 → "86%". 예정이 없으면(null) "-"
export function formatRate(rate) {
  return typeof rate === "number" ? `${Math.round(rate * 100)}%` : "-";
}
