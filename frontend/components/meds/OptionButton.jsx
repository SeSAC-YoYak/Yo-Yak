// 목업 .opt: 고르는 버튼 (식후·식전·취침 전, 끼니, 첫 복용 시점 등). isSolid: 고르면 진한 초록
export default function OptionButton({
  isSelected = false,
  isSolid = false,
  label,
  description,
  onClick,
  disabled = false,
}) {
  const selectedClass = isSolid ? "border-pri bg-pri text-white" : "border-pri bg-pri-s text-pri-d";
  return (
    <button
      type="button"
      aria-pressed={isSelected}
      disabled={disabled}
      onClick={onClick}
      className={`flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-[14px] border-[1.5px] px-1.5 py-2 text-center disabled:opacity-50 ${
        isSelected ? selectedClass : "border-line2 bg-white"
      }`}
    >
      <b className="text-base">{label}</b>
      {description && (
        <span
          className={`text-[13px] ${isSelected ? (isSolid ? "text-white" : "text-pri-d") : "text-sub"}`}
        >
          {description}
        </span>
      )}
    </button>
  );
}
