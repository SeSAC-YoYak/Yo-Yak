"use client";

import { useRouter } from "next/navigation";
import Icon from "./Icon";

/**
 * 목업 .hd: 높이 60px, 뒤로 가기 44px, 제목 17px, 오른쪽 버튼 자리(right)
 * 탭 화면 맨 위 제목(오늘·설정)은 isLargeTitle로 21px.
 * 제목 대신 다른 내용(온보딩 StepProgress 등)을 넣으려면 children을 쓴다.
 */
export default function ScreenHeader({
  title,
  subtitle,
  hasBack = false,
  isLargeTitle = false,
  onBack,
  right,
  children,
}) {
  const router = useRouter();

  const handleBack = () => {
    if (onBack) {
      onBack();
      return;
    }
    router.back();
  };

  return (
    <header
      className={`flex min-h-[60px] flex-none items-center gap-1 pt-3.5 pr-3.5 pb-1 ${
        hasBack ? "pl-2" : "pl-[22px]"
      }`}
    >
      {hasBack && (
        <button
          type="button"
          aria-label="뒤로 가기"
          onClick={handleBack}
          className="grid size-11 flex-none place-items-center rounded-xl hover:bg-black/5"
        >
          <Icon name="back" size={22} />
        </button>
      )}
      {children ?? (
        <div className="min-w-0">
          {subtitle && <span className="block text-[13px] text-sub">{subtitle}</span>}
          {title && (
            <h1 className={`m-0 font-bold ${isLargeTitle ? "text-[21px]" : "text-[17px]"}`}>
              {title}
            </h1>
          )}
        </div>
      )}
      {right && <div className="ml-auto flex items-center gap-1">{right}</div>}
    </header>
  );
}
