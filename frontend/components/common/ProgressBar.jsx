// 목업 .bar: 진행 막대. tone: green(약) / orange(영양제) / red
const TONE_CLASSES = { green: "bg-pri", orange: "bg-[#c77a2e]", red: "bg-danger" };

export default function ProgressBar({ value, max, tone = "green", label }) {
  const percent = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={value}
      className="h-2 overflow-hidden rounded bg-[#e6e9e4]"
    >
      <i
        className={`block h-full rounded ${TONE_CLASSES[tone]}`}
        style={{ width: `${percent}%` }}
      />
    </div>
  );
}
