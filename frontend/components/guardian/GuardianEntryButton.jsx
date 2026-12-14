"use client";

import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Icon from "@/components/common/Icon";

// 기록 탭(SCR-050) 하단 왼쪽 '○○ 님 복약 현황' 버튼 (목업 .gbtn). GDN-04 asGuardian이 있을 때만 쓴다.
export default function GuardianEntryButton({ patientName }) {
  const router = useRouter();
  return (
    <Button
      variant="dark"
      size="sm"
      className="absolute bottom-[86px] left-4 z-10 shadow-[0_6px_16px_rgba(0,0,0,0.18)]"
      onClick={() => router.push("/guardian")}
    >
      <Icon name="user" />
      {patientName} 님 복약 현황
    </Button>
  );
}
