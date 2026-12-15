// 시작·온보딩 화면 묶음 (SCR-001~004). 탭바 없음. 기기 계정이 없어도 들어올 수 있다.
export default function OnboardingLayout({ children }) {
  return <main className="flex min-h-0 flex-1 flex-col">{children}</main>;
}
