"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/ScreenState";
import { DaySlotList, DaySupplementList } from "@/components/records/DaySlotList";
import { getDayRecord } from "@/lib/api/recordApi";
import { formatYmdFull, isValidYmd } from "@/lib/care/careDate";
import { dayRecordQueryKey } from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";

// 주소: /records/day?date=YYYY-MM-DD (정적 배포라 /records/{date} 대신 쿼리를 쓴다)
export default function RecordDayPage() {
  return (
    <Suspense
      fallback={
        <>
          <ScreenHeader hasBack title="날짜 상세" />
          <LoadingState />
        </>
      }
    >
      <RecordDay />
    </Suspense>
  );
}

/**
 * SCR-051 날짜 상세
 * 시간대별 약 복용(약 개수, 복용 시각, 상태, 알림 경과·기록 방법)과 영양제 복용 (REC-02)
 */
function RecordDay() {
  const searchParams = useSearchParams();
  const date = searchParams.get("date");
  const isValidDate = isValidYmd(date);

  const dayQuery = useQuery({
    queryKey: dayRecordQueryKey(date),
    queryFn: () => getDayRecord(date),
    enabled: isValidDate,
  });
  useRestartRedirect(dayQuery.error);

  const title = isValidDate ? formatYmdFull(date) : "날짜 상세";
  const data = dayQuery.data;
  const isEmpty = data && data.slots.length === 0 && data.supplements.length === 0;

  return (
    <>
      <ScreenHeader hasBack title={title} />
      <ScreenBody>
        {!isValidDate && <ErrorState message="입력 값을 확인해 주세요." />}
        {isValidDate && dayQuery.isPending && <LoadingState />}
        {dayQuery.isError && (
          <ErrorState message={dayQuery.error.message} onRetry={() => dayQuery.refetch()} />
        )}
        {isEmpty && (
          <EmptyState
            icon="cal"
            title="이날은 기록이 없어요"
            description="예정된 약이나 영양제가 없었어요."
          />
        )}
        {data && !isEmpty && (
          <>
            {data.slots.length > 0 && <DaySlotList slots={data.slots} />}
            {data.supplements.length > 0 && <DaySupplementList supplements={data.supplements} />}
          </>
        )}
      </ScreenBody>
    </>
  );
}
