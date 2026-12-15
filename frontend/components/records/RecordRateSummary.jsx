import Card from "@/components/common/Card";
import { formatRate } from "@/lib/care/careDate";

// SCR-050 요약: 약 복용률·영양제 복용률 (REC-01 summary, 따로 계산)
export default function RecordRateSummary({ summary }) {
  const items = [
    { label: "약 복용률", rate: summary?.medicationRate },
    { label: "영양제 복용률", rate: summary?.supplementRate },
  ];
  return (
    <div className="grid grid-cols-2 gap-2">
      {items.map(({ label, rate }) => (
        <Card key={label} className="gap-0.5 px-3 py-2.5">
          <span className="text-sm text-sub">{label}</span>
          <b className="text-xl">{formatRate(rate)}</b>
        </Card>
      ))}
    </div>
  );
}
