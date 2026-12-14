// 목업 .chip: 고르는 칩 (알레르기·질환·기간 등). 고르면 어두운 배경
export default function Chip({ isSelected = false, onClick, children }) {
  return (
    <button
      type="button"
      aria-pressed={isSelected}
      onClick={onClick}
      className={`inline-flex min-h-11 items-center gap-1 rounded-full border-[1.5px] px-3.5 text-[15px] ${
        isSelected ? "border-dark bg-dark font-bold text-white" : "border-line2 bg-white"
      }`}
    >
      {children}
    </button>
  );
}

export function ChipGroup({ label, children }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {children}
    </div>
  );
}
