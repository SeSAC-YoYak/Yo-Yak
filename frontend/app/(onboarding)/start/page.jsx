"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import { LoadingState } from "@/components/common/ScreenState";
import { useDeviceToken } from "@/hooks/useDeviceToken";
import { useMe } from "@/hooks/useMe";

/**
 * SCR-001 시작
 * - 온보딩을 마친 기기 토큰이 있으면 건너뛰고 오늘 화면으로 간다.
 * - 온보딩 중간에 앱을 닫았으면 여기부터 다시 시작한다 (토큰은 그대로, 입력값은 덮어씀).
 * - 보호자 연결 버튼은 두지 않는다 (설정에서만).
 */
export default function StartPage() {
  const router = useRouter();
  const deviceToken = useDeviceToken();
  const hasToken = Boolean(deviceToken);
  const meQuery = useMe({ enabled: hasToken });

  useEffect(() => {
    if (meQuery.data?.isOnboarded) {
      router.replace("/today");
    }
  }, [meQuery.data, router]);

  const handleStart = () => {
    router.push("/onboarding/consent");
  };

  // 토큰이 있으면 온보딩을 마쳤는지 확인하는 동안만 기다린다. 확인에 실패하면 그냥 시작 화면을 보여준다.
  if (deviceToken === undefined || (hasToken && meQuery.isPending) || meQuery.data?.isOnboarded) {
    return <LoadingState />;
  }

  return (
    <>
      <ScreenBody className="justify-center gap-5 px-7 py-10">
        <span className="grid size-14 place-items-center rounded-2xl bg-pri text-white">
          <Icon name="pill" size={28} />
        </span>
        <h1 className="m-0 text-[28px] leading-[1.38] font-bold tracking-[-0.3px]">
          약 챙기는 일,
          <br />
          이제 같이 해요
        </h1>
        <p className="m-0 text-sub">
          약봉투 사진 한 장으로 복약 일정을 만들고, 식사 시간에 맞춰 알려드려요. 회원가입 없이 바로
          시작해요.
        </p>
        <Card variant="dark" className="mt-2">
          <span className="text-sm text-[#c5ccc7]">알림 예시 · 저녁 식후 30분</span>
          <b className="text-[17px]">복용 시간이에요</b>
          <span className="text-sm text-[#c5ccc7]">먹었어요 · 미룰게요</span>
        </Card>
      </ScreenBody>
      <ScreenFooter hasBorder={false}>
        <Button fullWidth onClick={handleStart}>
          내 약 챙기기 시작
        </Button>
      </ScreenFooter>
    </>
  );
}
