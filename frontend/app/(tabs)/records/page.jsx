"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import IconButton from "@/components/common/IconButton";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/ScreenState";
import GuardianEntryButton from "@/components/guardian/GuardianEntryButton";
import MonthCalendar, { CalendarLegend } from "@/components/records/MonthCalendar";
import RecordRateSummary from "@/components/records/RecordRateSummary";
import { getMyGuardianLinks } from "@/lib/api/guardianLinkApi";
import { getMonthlyRecords } from "@/lib/api/recordApi";
import { formatMonthTitle, getKstMonth, shiftMonth } from "@/lib/care/careDate";
import { GUARDIAN_LINKS_QUERY_KEY, monthlyRecordsQueryKey } from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";

// 고른 달의 날짜만 쓴다 (응답 month가 요청과 다르면 그 달 기록은 없는 것으로 본다)
function getMonthDays(data, month) {
  return data.days.filter((day) => day.date.startsWith(month));
}

// 기록이 하나도 없는 달: 모든 날이 NO_RECORD이고 복용률도 없음 (화면 설계서 SCR-050 빈 상태)
function isEmptyMonth(data, month) {
  const hasRate =
    data.month === month &&
    (data.summary?.medicationRate != null || data.summary?.supplementRate != null);
  return !hasRate && getMonthDays(data, month).every((day) => day.status === "NO_RECORD");
}

/**
 * SCR-050 복용 기록
 * 월 이동, 약·영양제 복용률(REC-01), 월간 캘린더, 범례.
 * 보호자로 연결돼 있으면(GDN-04 asGuardian) 하단 왼쪽에 '○○ 님 복약 현황' 버튼.
 */
export default function RecordsPage() {
  const router = useRouter();
  const currentMonth = getKstMonth();
  const [month, setMonth] = useState(currentMonth);

  const recordsQuery = useQuery({
    queryKey: monthlyRecordsQueryKey(month),
    queryFn: () => getMonthlyRecords(month),
  });
  const linksQuery = useQuery({ queryKey: GUARDIAN_LINKS_QUERY_KEY, queryFn: getMyGuardianLinks });

  useRestartRedirect(recordsQuery.error);

  const asGuardian = linksQuery.data?.asGuardian;
  const isCurrentMonth = month >= currentMonth;

  return (
    <>
      <ScreenHeader title="복용 기록" isLargeTitle />
      <ScreenBody className={asGuardian ? "pb-20" : ""}>
        <div className="flex items-center justify-between">
          <IconButton
            icon="back"
            label="이전 달"
            onClick={() => setMonth((prev) => shiftMonth(prev, -1))}
          />
          <b aria-live="polite">{formatMonthTitle(month)}</b>
          <span className={isCurrentMonth ? "opacity-30" : ""}>
            <IconButton
              icon="chev"
              label="다음 달"
              disabled={isCurrentMonth}
              onClick={() => setMonth((prev) => shiftMonth(prev, 1))}
            />
          </span>
        </div>

        {recordsQuery.isPending && <LoadingState />}
        {recordsQuery.isError && (
          <ErrorState message={recordsQuery.error.message} onRetry={() => recordsQuery.refetch()} />
        )}
        {recordsQuery.data &&
          (isEmptyMonth(recordsQuery.data, month) ? (
            <EmptyState
              icon="chart"
              title="이 달은 복용 기록이 없어요"
              description="약을 등록하면 날마다 복용 기록이 쌓여요."
            />
          ) : (
            <>
              <RecordRateSummary summary={recordsQuery.data.summary} />
              <MonthCalendar
                month={month}
                days={getMonthDays(recordsQuery.data, month)}
                onSelectDate={(date) => router.push(`/records/day?date=${date}`)}
              />
              <CalendarLegend />
              <p className="m-0 text-sm text-sub">
                날짜를 누르면 그날 기록을 볼 수 있어요. 시간이 지난 회차만 계산해요.
              </p>
            </>
          ))}
      </ScreenBody>

      {asGuardian && <GuardianEntryButton patientName={asGuardian.patientName} />}
    </>
  );
}
