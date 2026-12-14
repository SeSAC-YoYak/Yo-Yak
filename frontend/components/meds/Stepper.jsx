// 목업 .stepper: − 값 + (버튼 44px)
export default function Stepper({ value, onChange, min = 1, max = 99, step = 1, format, label }) {
  const handleChange = (delta) => {
    const next = Math.round((value + delta) * 100) / 100;
    onChange(Math.max(min, Math.min(max, next)));
  };

  return (
    <div
      role="group"
      aria-label={label}
      className="flex flex-none items-center overflow-hidden rounded-xl border border-line2 bg-white"
    >
      <button
        type="button"
        aria-label={`${label} 줄이기`}
        disabled={value <= min}
        onClick={() => handleChange(-step)}
        className="size-11 text-xl disabled:text-line2"
      >
        −
      </button>
      <output aria-live="polite" className="min-w-14 text-center text-base font-bold">
        {format ? format(value) : value}
      </output>
      <button
        type="button"
        aria-label={`${label} 늘리기`}
        disabled={value >= max}
        onClick={() => handleChange(step)}
        className="size-11 text-xl disabled:text-line2"
      >
        +
      </button>
    </div>
  );
}
