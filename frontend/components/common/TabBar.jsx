"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Icon from "./Icon";

// 목업 TABS.mom 순서 그대로. 경로는 화면 설계서(SCR-020, 040, 030, 050, 070)
const TABS = [
  { href: "/today", label: "오늘", icon: "cal" },
  { href: "/drawer", label: "약 서랍", icon: "box" },
  { href: "/chat", label: "상담", icon: "chat" },
  { href: "/records", label: "기록", icon: "chart" },
  { href: "/settings", label: "설정", icon: "gear" },
];

export default function TabBar() {
  const pathname = usePathname();

  return (
    <nav
      aria-label="주요 메뉴"
      className="grid flex-none grid-cols-5 border-t border-line bg-white px-1.5 pt-1 pb-4"
    >
      {TABS.map((tab) => {
        const isActive = pathname === tab.href || pathname.startsWith(`${tab.href}/`);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={isActive ? "page" : undefined}
            className={`flex min-h-[50px] flex-col items-center justify-center gap-0.5 text-xs ${
              isActive ? "font-bold text-pri-d" : "text-sub"
            }`}
          >
            <Icon name={tab.icon} size={22} />
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
