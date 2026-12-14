import { WEEKDAY_LABELS, buildMonthDates } from "@/lib/care/careDate";

// 목업 .cal .d1/.d2/.d3/.d0 — REC-01 days[].status (정책정의서 6번 캘린더 색 네 가지)
export const DAY_STATUS_STYLES = {
  ALL_TAKEN: { label: "모두 복용", className: "bg-pri text-white" },
  PARTIAL_MISSED: { label: "일부 놓침", className: "bg-[#bfd5ca] text-pri-d" },
  NOT_TAKEN: {
    label: "못 먹음",
    className: "bg-white text-warn shadow-[inset_0_0_0_2px_#c77a2e]",
  },
  NO_RECORD: { label: "기록 없음", className: "bg-muted text-[#7c847f]" },
};

const LEGEND_SWATCHES = {
  ALL_TAKEN: "bg-pri",
  PARTIAL_MISSED: "bg-[#bfd5ca]",
  NOT_TAKEN: "bg-white shadow-[inset_0_0_0_2px_#c77a2e]",
  NO_RECORD: "bg-muted",
};

/**
 * 월간 복용 캘린더 (SCR-050)
 * days: REC-01 days[] (오늘 이후 날짜는 서버가 넣지 않는다 → 누를 수 없는 칸)
 */
export default function MonthCalendar({ month, days, onSelectDate }) {
  const { leadingBlankCount, dates } = buildMonthDates(month);
  const statusByDate = new Map(days.map((day) => [day.date, day.status]));

  return (
    <div className="grid grid-cols-7 gap-1.5 text-center">
      {WEEKDAY_LABELS.map((label) => (
        <span key={label} className="pb-0.5 text-[13px] text-sub">
          {label}
        </span>
      ))}
      {Array.from({ length: leadingBlankCount }, (_, index) => (
        <span key={`blank-${index}`} aria-hidden="true" />
      ))}
      {dates.map((date) => {
        const dayNumber = Number(date.slice(8));
        const status = statusByDate.get(date);
        const style = DAY_STATUS_STYLES[status];
        if (!style) {
          return (
            <span
              key={date}
              className="grid aspect-square place-items-center rounded-[10px] bg-[#f7f8f5] text-[15px] font-bold text-[#a3aaa5]"
            >
              {dayNumber}
            </span>
          );
        }
        return (
          <button
            key={date}
            type="button"
            aria-label={`${Number(date.slice(5, 7))}월 ${dayNumber}일 · ${style.label} · 기록 보기`}
            onClick={() => onSelectDate(date)}
            className={`grid aspect-square min-h-11 place-items-center rounded-[10px] text-[15px] font-bold ${style.className}`}
          >
            {dayNumber}
          </button>
        );
      })}
    </div>
  );
}

// 목업 .lg 범례
export function CalendarLegend() {
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-sub">
      {Object.entries(DAY_STATUS_STYLES).map(([status, { label }]) => (
        <span key={status} className="inline-flex items-center gap-1">
          <i
            aria-hidden="true"
            className={`inline-block size-3 rounded-[3px] ${LEGEND_SWATCHES[status]}`}
          />
          {label}
        </span>
      ))}
    </div>
  );
}
