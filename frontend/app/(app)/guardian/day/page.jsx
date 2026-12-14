"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import ProgressBar from "@/components/common/ProgressBar";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/ScreenState";
import GuardianAccessDenied, {
  isGuardianNotConnected,
} from "@/components/guardian/GuardianAccessDenied";
import GuardianDaySlotList from "@/components/guardian/GuardianDaySlotList";
import { getGuardianDayRecord } from "@/lib/api/guardianLinkApi";
import { formatYmdShort, getKstToday, getWeekdayLabel, isValidYmd } from "@/lib/care/careDate";
import { guardianDayQueryKey, retryUnlessForbidden } from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";

// 주소: /guardian/day?date=YYYY-MM-DD (정적 배포라 /guardian/records/{date} 대신 쿼리를 쓴다)
export default function GuardianDayPage() {
  return (
    <Suspense
      fallback={
        <>
          <ScreenHeader hasBack title="날짜 상세" />
          <LoadingState />
        </>
      }
    >
      <GuardianDay />
    </Suspense>
  );
}

/**
 * SCR-061 복약자 날짜 상세 (보호자)
 * 그날 회차별 약 복용 (GDN-08). 같은 주(일~토) 안에서만 이전·다음 요일로 이동한다.
 * 영양제·식사 여부·상담 내역·보호자 알림 기록은 보여주지 않는다.
 */
function GuardianDay() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // 날짜가 없으면 오늘로 본다 (주소를 직접 입력한 경우)
  const date = searchParams.get("date") ?? getKstToday();
  const isValidDate = isValidYmd(date);

  const dayQuery = useQuery({
    queryKey: guardianDayQueryKey(date),
    queryFn: () => getGuardianDayRecord(date),
    enabled: isValidDate,
    retry: retryUnlessForbidden,
  });
  useRestartRedirect(dayQuery.error);

  const data = dayQuery.data;
  const isDenied = isGuardianNotConnected(dayQuery.error);
  const isOutOfWeek = dayQuery.error?.errorCode === "INVALID_INPUT";
  const title = data
    ? `${data.patient.name} 님 · ${formatYmdShort(data.date)}`
    : isValidDate
      ? formatYmdShort(date)
      : "날짜 상세";

  const handleMoveDate = (nextDate) => {
    router.replace(`/guardian/day?date=${nextDate}`);
  };

  return (
    <>
      <ScreenHeader hasBack title={title} />
      <ScreenBody>
        {!isValidDate && <ErrorState message="입력 값을 확인해 주세요." />}
        {isValidDate && dayQuery.isPending && <LoadingState />}
        {isDenied && <GuardianAccessDenied />}
        {dayQuery.isError && !isDenied && (
          <ErrorState
            message={isOutOfWeek ? "이번 주(일~토) 날짜만 볼 수 있어요." : dayQuery.error.message}
            onRetry={isOutOfWeek ? undefined : () => dayQuery.refetch()}
          />
        )}
        {data && (
          <>
            <DaySummaryCard data={data} />
            {data.slots.length > 0 ? (
              <GuardianDaySlotList slots={data.slots} />
            ) : (
              <EmptyState icon="cal" title="이날은 예정된 약이 없어요" />
            )}
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                className="flex-1"
                disabled={!data.prevDate}
                onClick={() => handleMoveDate(data.prevDate)}
              >
                <Icon name="back" size={18} />
                {data.prevDate ? `${getWeekdayLabel(data.prevDate)}요일` : "이전 날"}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                className="flex-1"
                disabled={!data.nextDate}
                onClick={() => handleMoveDate(data.nextDate)}
              >
                {data.nextDate ? `${getWeekdayLabel(data.nextDate)}요일` : "다음 날"}
                <Icon name="chev" size={18} />
              </Button>
            </div>
            <p className="m-0 text-sm text-sub">
              이번 주 약 복용률과 같은 기준이에요. 영양제와 식사 여부는 보이지 않아요.
            </p>
          </>
        )}
      </ScreenBody>
    </>
  );
}

// 요약 카드: "N회 중 M회 복용"과 막대. 오늘은 "지금까지 기준 · 남은 알림 N회", 아직 오지 않은 날은 예정
function DaySummaryCard({ data }) {
  const { summary, isToday, isFuture, slots } = data;

  if (isFuture) {
    return (
      <Card className="gap-2">
        <b className="text-lg">예정 {summary.scheduled}회 · 아직 기록 전이에요</b>
        <span className="text-[15px] text-sub">이날 알림 시각과 드실 약이에요.</span>
      </Card>
    );
  }

  const hasMissed = slots.some((slot) => ["MISSED", "NOT_TAKEN"].includes(slot.status));
  return (
    <Card className="gap-2">
      <span className="text-sm text-sub">{isToday ? "오늘 · 지금까지 기준" : "이날 약 복용"}</span>
      <b className="text-[22px]">
        {summary.elapsed}회 중 {summary.taken}회 복용
        {isToday && summary.remaining > 0 && (
          <span className="ml-1 text-[15px] font-medium text-sub">
            · 남은 알림 {summary.remaining}회
          </span>
        )}
      </b>
      {/* 목업처럼 막대는 그날 전체 예정 회차 기준 */}
      <ProgressBar
        value={summary.taken}
        max={summary.scheduled}
        tone={hasMissed ? "orange" : "green"}
        label="이날 약 복용"
      />
    </Card>
  );
}
