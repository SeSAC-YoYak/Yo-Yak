// 목업 .ft: 화면 맨 아래 고정 버튼 영역 (온보딩 [다음], 약 등록 [맞아요, 다음] 등)
// 시작 화면처럼 위 선이 없는 경우 hasBorder={false}
export default function ScreenFooter({ hasBorder = true, children }) {
  return (
    <div
      className={`flex flex-none flex-col items-stretch gap-1 bg-canvas px-5 pt-3 pb-[22px] ${
        hasBorder ? "border-t border-line" : ""
      }`}
    >
      {children}
    </div>
  );
}
