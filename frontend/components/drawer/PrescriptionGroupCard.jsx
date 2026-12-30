import Card from "@/components/common/Card";
import ProgressBar from "@/components/common/ProgressBar";
import Tag from "@/components/common/Tag";
import MedicationRow from "@/components/drawer/MedicationRow";
import { formatYmdShort, getElapsedRatio } from "@/lib/meds/medsFormat";

/**
 * 처방약 카드: 처방 이름 묶음, 조제일·일수, 남은 기간 막대·D-n (DRW-01 prescriptions[])
 * 묶음의 남은 기간은 가장 늦게 끝나는 약 기준이다.
 */
export default function PrescriptionGroupCard({ prescription }) {
  const medications = prescription.medications ?? [];
  const withDays = medications.filter(
    (med) => med.remainingDays !== null && med.remainingDays !== undefined,
  );
  const longest = withDays.reduce(
    (best, med) => (!best || med.remainingDays > best.remainingDays ? med : best),
    null,
  );
  const totalDays = Math.max(0, ...medications.map((med) => med.totalDays ?? 0)) || null;
  const ratio = longest ? getElapsedRatio(longest.remainingDays, longest.totalDays) : null;
  const metaText = [
    prescription.dispensedDate ? `${formatYmdShort(prescription.dispensedDate)} 조제` : null,
    // totalDays는 약봉투 일수가 아니라 등록한 복용 기간이다 (DRW-01)
    totalDays ? `${totalDays}일 동안` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <Card variant="list">
      <div className="flex flex-col gap-1 border-b border-[#eef0ec] py-3">
        <span className="flex flex-wrap items-center gap-1.5">
          <b className="text-[17px] break-keep">{prescription.prescriptionName}</b>
          {longest && (
            <Tag>{longest.remainingDays > 0 ? `D-${longest.remainingDays}` : "오늘까지"}</Tag>
          )}
        </span>
        {metaText && <span className="text-sm text-sub">{metaText}</span>}
        {ratio !== null && (
          <ProgressBar
            value={Math.round(ratio * 100)}
            max={100}
            label={`${prescription.prescriptionName} 지난 기간`}
          />
        )}
      </div>
      {medications.map((medication) => (
        <MedicationRow key={medication.medicationId} medication={medication} />
      ))}
    </Card>
  );
}
