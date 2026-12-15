import AlarmCenter from "@/components/alarm/AlarmCenter";
import GuardianAlarmBanner from "@/components/guardian/GuardianAlarmBanner";
import OnboardedGuard from "@/components/common/OnboardedGuard";

// 탭바 없는 하위 화면 묶음 (체크리스트, 약 등록, 설정 하위 등). 온보딩을 마친 사용자만 들어온다.
export default function AppLayout({ children }) {
  return (
    <OnboardedGuard>
      <main className="flex min-h-0 flex-1 flex-col">{children}</main>
      <GuardianAlarmBanner />
      <AlarmCenter />
    </OnboardedGuard>
  );
}
