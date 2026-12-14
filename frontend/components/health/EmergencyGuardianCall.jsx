import Icon from "@/components/common/Icon";
import EmergencyField from "./EmergencyField";

// 응급 정보 카드(SCR-075) 보호자 칸: 이름·연락처 + [전화] (tel:). 번호가 없으면 안내 문구
export default function EmergencyGuardianCall({ guardian }) {
  return (
    <EmergencyField label="보호자">
      <div className="flex items-center gap-3">
        <span className="min-w-0 flex-1">
          <b className="block">{guardian.name}</b>
          <span className="text-base text-[#c5ccc7]">
            {guardian.phone ?? "연락처가 등록되지 않았어요"}
          </span>
        </span>
        {guardian.phone && (
          <a
            href={`tel:${guardian.phone.replaceAll("-", "")}`}
            aria-label={`보호자 ${guardian.name} 님에게 전화`}
            className="inline-flex min-h-[52px] flex-none items-center gap-1.5 rounded-[14px] bg-white px-5 text-base font-bold text-ink"
          >
            <Icon name="phone" />
            전화
          </a>
        )}
      </div>
    </EmergencyField>
  );
}
