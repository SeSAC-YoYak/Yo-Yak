import Card, { CardRow } from "@/components/common/Card";

function joinOrNone(list) {
  return list.length > 0 ? list.join(" · ") : "없음";
}

function formatSurgery({ surgeryName, surgeryDate }) {
  return surgeryDate ? `${surgeryName} (${surgeryDate.slice(0, 4)})` : surgeryName;
}

/**
 * SCR-060 복약자 건강 정보 (GDN-06 health): 알레르기·질환·수술 이력.
 * 임신·수유 여부는 서버가 돌려주지 않고 화면에도 표시하지 않는다 (정책정의서 7번).
 */
export default function PatientHealthCard({ patientName, health }) {
  const drugAllergies = health?.drugAllergies ?? [];
  const foodAllergies = health?.foodAllergies ?? [];
  const diseases = health?.diseases ?? [];
  const surgeries = health?.surgeries ?? [];

  return (
    <Card variant="list">
      <CardRow>
        <h2 className="m-0 text-[15px] font-bold text-ink2">{patientName} 님 건강 정보</h2>
      </CardRow>
      <InfoRow label="알레르기">
        {drugAllergies.length === 0 && foodAllergies.length === 0 ? (
          "없음"
        ) : (
          <>
            {drugAllergies.length > 0 && <span className="block">{drugAllergies.join(" · ")}</span>}
            {foodAllergies.length > 0 && (
              <span className="block text-sm font-normal text-sub">
                식품 · {foodAllergies.join(" · ")}
              </span>
            )}
          </>
        )}
      </InfoRow>
      <InfoRow label="질환">{joinOrNone(diseases)}</InfoRow>
      <InfoRow label="수술 이력">{joinOrNone(surgeries.map(formatSurgery))}</InfoRow>
      <CardRow>
        <span className="text-sm text-sub">임신·수유 여부는 보이지 않아요</span>
      </CardRow>
    </Card>
  );
}

function InfoRow({ label, children }) {
  return (
    <CardRow className="items-start">
      <span className="flex-none text-sub">{label}</span>
      <b className="min-w-0 flex-1 text-right">{children}</b>
    </CardRow>
  );
}
