"use client";

import { useRouter } from "next/navigation";
import { CardRow } from "@/components/common/Card";
import Icon from "@/components/common/Icon";

// 설정 메뉴 한 줄 (누르면 이동)
export default function SettingsLinkRow({ href, title, description, badge, tone, onClick }) {
  const router = useRouter();
  return (
    <CardRow onClick={onClick ?? (() => router.push(href))}>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className={`font-bold ${tone === "danger" ? "text-danger-d" : ""}`}>
          {title}
          {badge}
        </span>
        {description && <span className="text-sm text-sub">{description}</span>}
      </div>
      <Icon name="chev" />
    </CardRow>
  );
}
