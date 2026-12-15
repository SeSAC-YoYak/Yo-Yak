// 목업 .bd: 화면 본문 (스크롤 영역, 좌우 20px, 블록 사이 14px)
export default function ScreenBody({ className = "", children }) {
  return (
    <div
      className={`flex min-h-0 flex-1 flex-col gap-3.5 overflow-y-auto px-5 pt-1.5 pb-6 ${className}`}
    >
      {children}
    </div>
  );
}
