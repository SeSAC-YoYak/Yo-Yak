"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useApiErrorRedirect } from "@/hooks/useApiErrorRedirect";
import { useDeviceToken } from "@/hooks/useDeviceToken";
import { useMe } from "@/hooks/useMe";
import { ErrorState, LoadingState } from "./ScreenState";

/**
 * 온보딩을 마친 사용자만 들어오게 막는다 (화면 설계서 1번 사용자 권한, SCR-001).
 * - 기기 토큰 없음 → /start
 * - ME-01 isOnboarded=false (온보딩 중간에 앱을 닫음) → /start (처음부터 다시, 토큰은 그대로)
 * - 토큰 오류(DEVICE_TOKEN_INVALID) → 토큰 지우고 /start
 */
export default function OnboardedGuard({ children }) {
  const router = useRouter();
  const redirectOnApiError = useApiErrorRedirect();
  const deviceToken = useDeviceToken();
  const meQuery = useMe({ enabled: Boolean(deviceToken) });

  useEffect(() => {
    if (deviceToken === null) {
      router.replace("/start");
    }
  }, [deviceToken, router]);

  useEffect(() => {
    if (meQuery.data && !meQuery.data.isOnboarded) {
      router.replace("/start");
    }
  }, [meQuery.data, router]);

  useEffect(() => {
    if (meQuery.error) {
      redirectOnApiError(meQuery.error);
    }
  }, [meQuery.error, redirectOnApiError]);

  if (meQuery.isError) {
    return <ErrorState message={meQuery.error?.message} onRetry={() => meQuery.refetch()} />;
  }
  if (!meQuery.data?.isOnboarded) {
    return <LoadingState />;
  }
  return children;
}
