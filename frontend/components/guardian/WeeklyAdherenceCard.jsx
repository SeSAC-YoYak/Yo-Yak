import Card from "@/components/common/Card";
import { DAY_OF_WEEK_LABELS, formatRate, formatWeekRange } from "@/lib/care/careDate";

/**
 * SCR-060 이번 주 약 복용률 (GDN-06 weeklyAdherence, 목업 .wkc)
 * 일~토 7칸 고정, 영양제 제외, 시간이 지난 회차만 계산 (정책정의서 6번, 12/9 결정).
 * 요일을 누르면 SCR-061 (아직 오지 않은 날도 예정을 볼 수 있음).
 */
export default function WeeklyAdherenceCard({ weeklyAdherence, onSelectDate }) {
  const { weekStart, weekEnd, rate, taken, total, days } = weeklyAdherence;

  return (
    <Card>
      <div className="flex items-baseline justify-between gap-2">
        <b>이번 주 약 복용률</b>
        <span className="text-[15px] text-sub">{formatWeekRange(weekStart, weekEnd)}</span>
      </div>
      <div className="flex flex-wrap items-baseline gap-2">
        <b className="text-[44px] leading-[1.05] tracking-[-1px] text-pri-d">{formatRate(rate)}</b>
        <b className="text-[15px]">
          지금까지 예정 {total}회 중 {taken}회 복용
        </b>
      </div>
      <div className="grid grid-cols-7 gap-1">
        {days.map((day) => {
          const weekday = DAY_OF_WEEK_LABELS[day.dayOfWeek] ?? "";
          const heightPercent =
            !day.isFuture && day.scheduled > 0 ? Math.round((day.taken / day.scheduled) * 100) : 0;
          const toneClass = day.isToday
            ? "bg-pri-s shadow-[inset_0_0_0_1.5px_var(--color-pri)]"
            : day.isFuture
              ? "bg-[#f7f8f5] text-sub"
              : "bg-[#f1f3ef] hover:bg-[#e6eae4]";
          return (
            <button
              key={day.date}
              type="button"
              aria-label={`${weekday}요일 복용 상세 보기${day.isToday ? " (오늘)" : ""}`}
              onClick={() => onSelectDate(day.date)}
              className={`flex min-h-11 flex-col items-center gap-2 rounded-lg px-0.5 py-2.5 ${toneClass}`}
            >
              <span className="text-sm font-bold">{weekday}</span>
              <span
                aria-hidden="true"
                className={`flex h-[52px] w-6 flex-col justify-end ${day.isFuture ? "bg-[#e9ece7]" : "bg-[#dde6e1]"}`}
              >
                <i className="block w-full bg-pri" style={{ height: `${heightPercent}%` }} />
              </span>
              <span className={day.isFuture ? "text-xs" : "text-[13px] font-bold"}>
                {day.isFuture ? "예정" : `${day.taken}/${day.scheduled}`}
              </span>
            </button>
          );
        })}
      </div>
      <span className="text-sm text-sub">
        요일을 누르면 그날의 복용 상세로 이동해요. 일~토 기준이고, 영양제는 넣지 않아요 · 테두리
        칸이 오늘이에요
      </span>
    </Card>
  );
}
