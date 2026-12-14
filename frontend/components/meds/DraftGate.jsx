"use client";

import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import {
  AccessDeniedState,
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/ScreenState";

/**
 * 등록 단계 화면(SCR-012~016) 공통: 작성 중 등록(REG-02)을 불러오는 동안·실패·없음 상태
 * 있으면 children(draft)을 그린다. sources로 등록 경로(ENVELOPE / SEARCH)를 제한한다.
 */
export default function DraftGate({ title, draftQuery, sources, buildUrl, children }) {
  const router = useRouter();
  const draft = draftQuery.data;

  if (draftQuery.isPending) {
    return (
      <>
        <ScreenHeader hasBack title={title} />
        <LoadingState />
      </>
    );
  }

  if (draftQuery.isError) {
    return (
      <>
        <ScreenHeader hasBack title={title} />
        <ScreenBody>
          {draftQuery.error.errorCode === "GUARDIAN_NOT_CONNECTED" ? (
            <AccessDeniedState description="연결된 가족의 약만 대신 등록할 수 있어요." />
          ) : (
            <ErrorState message={draftQuery.error.message} onRetry={() => draftQuery.refetch()} />
          )}
        </ScreenBody>
      </>
    );
  }

  if (!draft || (sources && !sources.includes(draft.draftSource))) {
    return (
      <>
        <ScreenHeader hasBack title={title} />
        <ScreenBody>
          <EmptyState
            icon="doc"
            title="작성 중인 등록이 없어요"
            description="임시 저장은 마지막 저장부터 1시간 보관해요. 처음부터 다시 등록해 주세요."
            action={
              <Button fullWidth onClick={() => router.replace(buildUrl("/meds/new"))}>
                약 추가하기
              </Button>
            }
          />
        </ScreenBody>
      </>
    );
  }

  return children(draft);
}
