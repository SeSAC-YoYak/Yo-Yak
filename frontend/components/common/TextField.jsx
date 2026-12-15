// 목업 .inp: 이름·생년월일 등 입력 칸 (높이 46px 이상)
export default function TextField({ label, isRequired = false, hint, error, id, ...inputProps }) {
  return (
    <label htmlFor={id} className="flex flex-col gap-1.5 text-sm text-sub">
      <span>
        {label}
        {isRequired && <b className="ml-0.5 text-danger-d">*</b>}
      </span>
      <input
        id={id}
        aria-invalid={Boolean(error)}
        className="min-h-12 w-full rounded-xl border border-line2 bg-white px-3 text-base text-ink"
        {...inputProps}
      />
      {hint && <span className="text-[13px]">{hint}</span>}
      {error && <span className="text-[13px] text-danger-d">{error}</span>}
    </label>
  );
}
