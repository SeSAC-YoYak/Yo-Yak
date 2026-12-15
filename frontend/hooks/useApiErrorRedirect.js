"use client";

import { useCallback } from "react";
import { useRouter } from "next/navigation";
import { clearDeviceToken } from "@/lib/api/client";

// 기기 토큰 오류·온보딩 단계 오류는 "처음부터 다시 시작해 주세요" → 시작 화면 (정책정의서 8번, ONB-03)
const RESTART_ERROR_CODES = ["DEVICE_TOKEN_INVALID", "ONBOARDING_STEP_INVALID"];

/**
 * API 오류를 받아, 처음부터 다시 해야 하는 오류면 시작 화면으로 보내고 true를 돌려준다.
 * 그 밖의 오류는 false (화면에서 메시지를 보여준다).
 */
export function useApiErrorRedirect() {
  const router = useRouter();

  return useCallback(
    (error) => {
      if (!RESTART_ERROR_CODES.includes(error?.errorCode)) {
        return false;
      }
      if (error.errorCode === "DEVICE_TOKEN_INVALID") {
        clearDeviceToken();
      }
      router.replace("/start");
      return true;
    },
    [router],
  );
}
