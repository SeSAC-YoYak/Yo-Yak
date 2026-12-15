import AlarmCenter from "@/components/alarm/AlarmCenter";
import GuardianAlarmBanner from "@/components/guardian/GuardianAlarmBanner";
import OnboardedGuard from "@/components/common/OnboardedGuard";
import TabBar from "@/components/common/TabBar";

// 하단 탭바가 있는 화면 묶음 (오늘·약 서랍·상담·기록·설정). 온보딩을 마친 사용자만 들어온다.
export default function TabsLayout({ children }) {
  return (
    <OnboardedGuard>
      <main className="flex min-h-0 flex-1 flex-col">{children}</main>
      <TabBar />
      <GuardianAlarmBanner />
      <AlarmCenter />
    </OnboardedGuard>
  );
}
