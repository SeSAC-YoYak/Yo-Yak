import Card from "@/components/common/Card";
import Chip, { ChipGroup } from "@/components/common/Chip";

/**
 * 칩으로 고르는 건강 정보 한 묶음 (SCR-073 알레르기·질환·임신·수유)
 * options: [{ key, label, isSelected }]
 */
export default function HealthChipSection({ title, hint, options, onToggle }) {
  return (
    <Card>
      <h2 className="m-0 text-[15px] font-bold text-ink2">
        {title}
        {hint && <span className="ml-1 text-sm font-normal text-sub">{hint}</span>}
      </h2>
      <ChipGroup label={title}>
        {options.map((option) => (
          <Chip
            key={option.key}
            isSelected={option.isSelected}
            onClick={() => onToggle(option.key)}
          >
            {option.label}
          </Chip>
        ))}
      </ChipGroup>
    </Card>
  );
}
