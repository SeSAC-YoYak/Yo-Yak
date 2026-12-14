import { CardRow } from "@/components/common/Card";
import Toggle from "@/components/common/Toggle";
import { formatShortDate } from "@/lib/format";

/**
 * SCR-074 약별 멈춤 토글과 기간 (HLT-04 heldMedications[])
 * hold: { isOn, holdStartDate, holdEndDate }
 */
export default function HoldMedicationRow({ medication, hold, onChange }) {
  const isOn = Boolean(hold?.isOn);
  const isRangeInvalid =
    isOn && hold.holdStartDate && hold.holdEndDate && hold.holdEndDate < hold.holdStartDate;

  return (
    <div className="border-b border-[#eef0ec] last:border-b-0">
      <CardRow className="border-b-0">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="font-bold">{medication.displayName}</span>
          <span className="text-sm text-sub">
            {isOn && hold.holdStartDate && hold.holdEndDate
              ? `${formatShortDate(hold.holdStartDate)} ~ ${formatShortDate(hold.holdEndDate)} 멈춤`
              : "계속 먹음"}
          </span>
        </div>
        <Toggle
          isOn={isOn}
          label={`${medication.displayName} 멈춤`}
          onChange={(nextIsOn) => onChange({ ...hold, isOn: nextIsOn })}
        />
      </CardRow>
      {isOn && (
        <div className="flex flex-col gap-1.5 pb-3">
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1 text-sm text-sub">
              멈춤 시작하는 날
              <input
                type="date"
                value={hold.holdStartDate}
                onChange={(event) => onChange({ ...hold, holdStartDate: event.target.value })}
                className="min-h-12 rounded-xl border border-line2 bg-white px-2 text-base text-ink"
              />
            </label>
            <label className="flex flex-col gap-1 text-sm text-sub">
              멈춤 끝나는 날
              <input
                type="date"
                value={hold.holdEndDate}
                min={hold.holdStartDate || undefined}
                onChange={(event) => onChange({ ...hold, holdEndDate: event.target.value })}
                className="min-h-12 rounded-xl border border-line2 bg-white px-2 text-base text-ink"
              />
            </label>
          </div>
          {isRangeInvalid && (
            <span role="alert" className="text-[13px] text-danger-d">
              끝나는 날이 시작하는 날보다 앞설 수 없어요.
            </span>
          )}
        </div>
      )}
    </div>
  );
}
