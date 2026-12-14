// 응급 정보 카드(SCR-075) 한 칸: 작은 회색 제목 + 큰 글씨 내용 (어두운 카드 안)
export default function EmergencyField({ label, children }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[15px] text-[#c5ccc7]">{label}</span>
      <div>{children}</div>
    </div>
  );
}
