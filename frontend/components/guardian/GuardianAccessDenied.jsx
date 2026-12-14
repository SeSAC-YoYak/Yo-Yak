"use client";

import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import { AccessDeniedState } from "@/components/common/ScreenState";

// 보호자 화면 접근 거부 (GUARDIAN_NOT_CONNECTED, 화면 설계서 4번 "접근 권한이 없습니다")
export default function GuardianAccessDenied() {
  const router = useRouter();
  return (
    <AccessDeniedState
      reason="guardian"
      description="연결이 해제됐거나 아직 연결되지 않아 복약 현황을 볼 수 없어요. 다시 연결하려면 설정 > 보호자 연결에서 초대 코드를 입력해 주세요."
      action={
        <div className="flex flex-col gap-2">
          <Button variant="secondary" size="sm" onClick={() => router.push("/settings/guardian")}>
            보호자 연결로
          </Button>
          <Button variant="secondary" size="sm" onClick={() => router.back()}>
            이전 화면
          </Button>
        </div>
      }
    />
  );
}

export function isGuardianNotConnected(error) {
  return error?.errorCode === "GUARDIAN_NOT_CONNECTED";
}
