import Tag from "@/components/common/Tag";
import { DRAWER_WARNING_TAGS } from "@/lib/meds/medsFormat";

// 약 카드 태그: D-n, 보호자 등록(REQ-062), 경고 종류(SAF-02 byMedication)
export default function MedicationTags({
  remainingDays,
  isRegisteredByGuardian,
  warningTypes = [],
}) {
  const hasDays = remainingDays !== null && remainingDays !== undefined;
  if (!hasDays && !isRegisteredByGuardian && !warningTypes.length) {
    return null;
  }
  return (
    <span className="flex flex-wrap items-center gap-1">
      {hasDays && <Tag>{remainingDays > 0 ? `D-${remainingDays}` : "오늘까지"}</Tag>}
      {isRegisteredByGuardian && <Tag tone="blue">보호자 등록</Tag>}
      {warningTypes.map((type) =>
        DRAWER_WARNING_TAGS[type] ? (
          <Tag key={type} tone={DRAWER_WARNING_TAGS[type].tone}>
            {DRAWER_WARNING_TAGS[type].label}
          </Tag>
        ) : null,
      )}
    </span>
  );
}
