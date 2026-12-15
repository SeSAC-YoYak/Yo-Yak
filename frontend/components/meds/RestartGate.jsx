"use client";

import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/ScreenState";
import { useRestartSource } from "@/lib/meds/useRestartSource";

/**
 * 지난 약 다시 먹기(SCR-040 → SCR-015 → SCR-016, DRW-05) 공통: 지난 약(DRW-04)을 찾는 동안·실패·없음 상태
 */
export default function RestartGate({ title, restartId, children }) {
  const router = useRouter();
  const { pastQuery, source } = useRestartSource(restartId);

  if (pastQuery.isPending) {
    return (
      <>
        <ScreenHeader hasBack title={title} />
        <LoadingState />
      </>
    );
  }

  if (pastQuery.isError) {
    return (
      <>
        <ScreenHeader hasBack title={title} />
        <ScreenBody>
          <ErrorState message={pastQuery.error.message} onRetry={() => pastQuery.refetch()} />
        </ScreenBody>
      </>
    );
  }

  if (!source || !source.isAvailable) {
    return (
      <>
        <ScreenHeader hasBack title={title} />
        <ScreenBody>
          <EmptyState
            icon="box"
            title={source ? "지금은 다시 먹기를 할 수 없어요" : "약 정보를 찾을 수 없습니다."}
            description="약 추가하기에서 새로 등록해 주세요."
            action={
              <Button fullWidth onClick={() => router.replace("/meds/new?from=drawer")}>
                약 추가하기
              </Button>
            }
          />
        </ScreenBody>
      </>
    );
  }

  return children(source);
}
