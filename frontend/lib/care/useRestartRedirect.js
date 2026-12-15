"use client";

import { useEffect } from "react";
import { useApiErrorRedirect } from "@/hooks/useApiErrorRedirect";

// 조회 오류가 기기 토큰 오류면 시작 화면으로 보낸다 (정책정의서 8번). 렌더 중에 이동하지 않도록 effect에서 처리한다.
export function useRestartRedirect(error) {
  const redirectOnApiError = useApiErrorRedirect();
  useEffect(() => {
    if (error) {
      redirectOnApiError(error);
    }
  }, [error, redirectOnApiError]);
}
