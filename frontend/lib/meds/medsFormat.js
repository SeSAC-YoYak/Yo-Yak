// 약 등록·약 서랍 화면 표시용 변환
import { SLOT_LABELS } from "@/lib/format";

export const SLOT_ORDER = ["BREAKFAST", "LUNCH", "DINNER", "BEDTIME"];
export const MEAL_SLOTS = ["BREAKFAST", "LUNCH", "DINNER"];

// MED-01 offsetMinutes: 0 / 30 / 60
export const OFFSET_OPTIONS = [0, 30, 60];

// MED-01 durationType 5종 (화면 설계서 SCR-016 기간 칩)
export const DURATION_OPTIONS = [
  { value: "TODAY", label: "오늘만" },
  { value: "THREE_DAYS", label: "3일" },
  { value: "CUSTOM", label: "직접 입력" },
  { value: "CONTINUOUS", label: "계속 먹어요" },
  { value: "AS_NEEDED", label: "필요할 때만" },
];

// MED-01·MED-02: CUSTOM은 1~90일
export const CUSTOM_DAYS_MIN = 1;
export const CUSTOM_DAYS_MAX = 90;

export const MEDICATION_TYPE_LABELS = {
  PRESCRIPTION: "처방약",
  OTC: "일반의약품",
  SUPPLEMENT: "영양제",
};

export const CHANNEL_LABELS = {
  ENVELOPE: "약봉투로 등록",
  SEARCH: "이름 검색으로 등록",
  CHAT: "상담으로 등록",
};

// SAF-02 byMedication.warningTypes → 약 카드 태그
export const DRAWER_WARNING_TAGS = {
  DUPLICATE_INGREDIENT: { label: "성분 중복", tone: "red" },
  CONTRAINDICATION: { label: "병용금기", tone: "red" },
  ALCOHOL: { label: "술 주의", tone: "orange" },
};

// SAF-01 warningType → 이름·색 (화면 설계서 SCR-015: 병용금기·같은 성분 빨강, 나머지 주황)
export const SAFETY_WARNING_LABELS = {
  CONTRAINDICATION: { label: "병용금기", tone: "red" },
  DUPLICATE_INGREDIENT: { label: "같은 성분", tone: "red" },
  ALLERGY_INGREDIENT: { label: "알레르기", tone: "orange" },
  ALLERGY_CLASS: { label: "알레르기 계열", tone: "orange" },
  DISEASE: { label: "질환 주의", tone: "orange" },
  AGE: { label: "연령 주의", tone: "orange" },
  ELDERLY: { label: "노인 주의", tone: "orange" },
  PREGNANCY: { label: "임부 금기", tone: "orange" },
  LACTATION: { label: "수유부 주의", tone: "orange" },
};

// SAF-01 표시 순서 (경고 종류 표 순서)
export const SAFETY_WARNING_ORDER = Object.keys(SAFETY_WARNING_LABELS);

export function formatOffset(minutes) {
  return minutes % 60 === 0 ? `${minutes / 60}시간` : `${minutes}분`;
}

// "식후 30분" / "식후 바로" / "식전 30분" / "식사 직전" / "취침 30분 전" / "취침 직전"
export function formatTimingLabel({ timingType, offsetMinutes = 0 }) {
  if (timingType === "BEDTIME") {
    return offsetMinutes ? `취침 ${formatOffset(offsetMinutes)} 전` : "취침 직전";
  }
  if (timingType === "BEFORE_MEAL") {
    return offsetMinutes ? `식전 ${formatOffset(offsetMinutes)}` : "식사 직전";
  }
  return offsetMinutes ? `식후 ${formatOffset(offsetMinutes)}` : "식후 바로";
}

// 한 회차: "아침 식후 30분" / "취침 30분 전"
export function formatScheduleLabel(schedule) {
  if (schedule.timingType === "BEDTIME") {
    return formatTimingLabel(schedule);
  }
  return `${SLOT_LABELS[schedule.slotType] ?? ""} ${formatTimingLabel(schedule)}`.trim();
}

export function sortSchedules(schedules) {
  return [...schedules].sort(
    (a, b) => SLOT_ORDER.indexOf(a.slotType) - SLOT_ORDER.indexOf(b.slotType),
  );
}

// 여러 회차: "아침·저녁 식후 30분 · 취침 30분 전"
export function formatTimings(timings = []) {
  if (!timings.length) {
    return "";
  }
  const groups = new Map();
  sortSchedules(timings).forEach((timing) => {
    const key = `${timing.timingType}-${timing.offsetMinutes ?? 0}`;
    if (!groups.has(key)) {
      groups.set(key, { ...timing, slots: [] });
    }
    groups.get(key).slots.push(timing.slotType);
  });
  return [...groups.values()]
    .map((group) => {
      if (group.timingType === "BEDTIME") {
        return formatTimingLabel(group);
      }
      const slots = group.slots.map((slot) => SLOT_LABELS[slot]).join("·");
      return `${slots} ${formatTimingLabel(group)}`;
    })
    .join(" · ");
}

export function formatDose(amount, unit) {
  if (amount === null || amount === undefined) {
    return "-";
  }
  return `${amount}${unit ?? ""}`;
}

// 허가 품목명 "○○정5밀리그램(○○염)" → 표시 이름 "○○정5밀리그램" (MED-02 displayName)
export function toDisplayName(itemName) {
  if (!itemName) {
    return "";
  }
  const trimmed = itemName.replace(/\s*\([^()]*\)\s*$/, "").trim();
  return trimmed || itemName;
}

// "2026-12-21" → "2026.12.21"
export function formatYmdDot(ymd) {
  return ymd ? ymd.replaceAll("-", ".") : "";
}

// "2026-12-21" → "12/21"
export function formatYmdShort(ymd) {
  if (!ymd) {
    return "";
  }
  const [, month, day] = ymd.split("-").map(Number);
  return `${month}/${day}`;
}

// 기간 칩 선택 → "3일" / "오늘만" / "계속 먹어요" / "필요할 때만"
export function formatDurationChoice(durationType, customDays) {
  if (durationType === "CUSTOM") {
    return `${customDays}일`;
  }
  return DURATION_OPTIONS.find((option) => option.value === durationType)?.label ?? "";
}

// MED-01 startDate·endDate → "12/21부터 12/23까지"
export function formatDateRange(startDate, endDate) {
  if (!startDate) {
    return "";
  }
  if (!endDate) {
    return `${formatYmdShort(startDate)}부터 종료일 없이`;
  }
  if (startDate === endDate) {
    return `${formatYmdShort(startDate)} 하루`;
  }
  return `${formatYmdShort(startDate)}부터 ${formatYmdShort(endDate)}까지`;
}

// 남은 기간 막대: 지난 일수 비율
export function getElapsedRatio(remainingDays, totalDays) {
  if (remainingDays === null || remainingDays === undefined || !totalDays) {
    return null;
  }
  return Math.max(0, Math.min(1, (totalDays - remainingDays) / totalDays));
}
