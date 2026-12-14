// 목업 .seg: 약 서랍 탭 (처방약 N / 일반의약품 N / 영양제 N)
export default function SegmentTabs({ tabs, value, onChange, label }) {
  return (
    <div role="tablist" aria-label={label} className="flex gap-0.5 rounded-xl bg-[#ebede8] p-[3px]">
      {tabs.map((tab) => {
        const isSelected = tab.value === value;
        return (
          <button
            key={tab.value}
            type="button"
            role="tab"
            aria-selected={isSelected}
            onClick={() => onChange(tab.value)}
            className={`min-h-11 flex-1 rounded-[9px] px-1 text-[15px] ${
              isSelected
                ? "bg-white font-bold text-ink shadow-[0_1px_2px_rgba(0,0,0,0.08)]"
                : "text-ink2"
            }`}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
