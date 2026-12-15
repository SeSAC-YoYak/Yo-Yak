import Card, { CardRow } from "@/components/common/Card";
import Tag from "@/components/common/Tag";

const MEDICATION_TYPE_LABELS = {
  PRESCRIPTION: "처방약",
  OTC: "일반의약품",
  SUPPLEMENT: "영양제",
};

// 처방약은 처방 이름으로 묶고, 일반의약품·영양제는 하나씩 (목업 SCR-060 약 목록)
function groupMedications(medications) {
  const groups = [];
  const prescriptionGroups = new Map();
  medications.forEach((medication) => {
    if (medication.medicationType === "PRESCRIPTION" && medication.prescriptionName) {
      if (!prescriptionGroups.has(medication.prescriptionName)) {
        const group = {
          key: `rx-${medication.prescriptionName}`,
          title: medication.prescriptionName,
          medicationType: "PRESCRIPTION",
          items: [],
        };
        prescriptionGroups.set(medication.prescriptionName, group);
        groups.push(group);
      }
      prescriptionGroups.get(medication.prescriptionName).items.push(medication);
      return;
    }
    groups.push({
      key: `med-${medication.medicationId}`,
      title: medication.displayName,
      medicationType: medication.medicationType,
      items: [medication],
    });
  });
  return groups;
}

/**
 * SCR-060 복약자 약 목록 (GDN-06 medications, ACTIVE 약·영양제)
 * 보호자가 대신 등록한 약은 '보호자 등록' 표시.
 */
export default function PatientMedicationList({ patientName, medications }) {
  const groups = groupMedications(medications);

  return (
    <Card variant="list">
      <CardRow>
        <h2 className="m-0 text-[15px] font-bold text-ink2">{patientName} 님 약 목록</h2>
      </CardRow>
      {groups.length === 0 && (
        <CardRow>
          <span className="text-sub">등록된 약이 없어요</span>
        </CardRow>
      )}
      {groups.map((group) => {
        const typeLabel = MEDICATION_TYPE_LABELS[group.medicationType] ?? "";
        const detail =
          group.medicationType === "PRESCRIPTION"
            ? group.items.map((item) => item.displayName).join(", ")
            : group.items[0].doseText;
        const isByGuardian = group.items.some((item) => item.isRegisteredByGuardian);
        return (
          <CardRow key={group.key}>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="flex flex-wrap items-center gap-1.5 font-bold">
                {group.title}
                {isByGuardian && <Tag tone="blue">보호자 등록</Tag>}
              </span>
              <span className="text-sm text-sub">
                {[typeLabel, detail].filter(Boolean).join(" · ")}
              </span>
            </div>
          </CardRow>
        );
      })}
    </Card>
  );
}
