import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";

// 화면 설계서 SCR-072 '보호자에게 보이는 것' (정책정의서 7번 연결된 보호자 권한)
const VISIBLE_ITEMS = [
  "복용 현황·미복용 알림",
  "약 목록",
  "알레르기·질환·수술 이력",
  "약 대신 등록",
];

export default function GuardianVisibilityCard() {
  return (
    <Card>
      <h2 className="m-0 text-[15px] font-bold text-ink2">보호자에게 보이는 것</h2>
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
        {VISIBLE_ITEMS.map((item) => (
          <li key={item} className="flex items-center justify-between gap-3">
            <span>{item}</span>
            <span className="text-pri" aria-label="보여요">
              <Icon name="check" />
            </span>
          </li>
        ))}
      </ul>
      <span className="text-sm text-sub">
        임신·수유 여부, 상담 내용, 영양제 기록, 식사 여부는 보이지 않아요.
      </span>
    </Card>
  );
}
