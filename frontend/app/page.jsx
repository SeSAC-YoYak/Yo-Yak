"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { LoadingState } from "@/components/common/ScreenState";
import { getDeviceToken } from "@/lib/api/client";

// 정적 배포라 서버 리다이렉트를 쓰지 않는다.
// 기기 토큰이 없으면 시작 화면, 있으면 오늘 화면 (온보딩을 마쳤는지는 OnboardedGuard가 ME-01로 다시 확인)
export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    router.replace(getDeviceToken() ? "/today" : "/start");
  }, [router]);

  return <LoadingState />;
}
