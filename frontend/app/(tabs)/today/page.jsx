"use client";

import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import IconButton from "@/components/common/IconButton";
import Note from "@/components/common/Note";
import ProgressBar from "@/components/common/ProgressBar";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import AsNeededList from "@/components/today/AsNeededList";
import PastMissedCard from "@/components/today/PastMissedCard";
import TodayAlarmCard from "@/components/today/TodayAlarmCard";
import TodaySchedule from "@/components/today/TodaySchedule";
import { useMe } from "@/hooks/useMe";
import { getToday } from "@/lib/api/todayApi";
import { formatFullDate } from "@/lib/format";

/**
 * SCR-020 오늘
 * 남은 약, 약·영양제 진행률(시간이 지난 회차만, 12/9), 복용 알림 카드, 지난 미복용, 오늘 일정, 필요할 때만 약
 */
export default function TodayPage() {
  const router = useRouter();
  const meQuery = useMe();
  const todayQuery = useQuery({ queryKey: ["today"], queryFn: getToday });

  const today = todayQuery.data;
  const subtitle = [today ? formatFullDate(`${today.date}T12:00:00+09:00`) : "", meQuery.data?.name]
    .filter(Boolean)
    .join(" · ");

  const title = !today
    ? "오늘"
    : today.hasMedication
      ? `오늘 남은 약 ${today.remainingCount}개`
      : "등록된 약이 없어요";

  return (
    <>
      <ScreenHeader
        subtitle={subtitle}
        title={title}
        isLargeTitle
        right={
          <IconButton
            icon="plus"
            label="약 추가"
            variant="fill"
            onClick={() => router.push("/meds/new")}
          />
        }
      />
      <ScreenBody>
        {todayQuery.isPending && <LoadingState />}
        {todayQuery.isError && (
          <ErrorState message={todayQuery.error.message} onRetry={() => todayQuery.refetch()} />
        )}
        {today && !today.hasMedication && <EmptyToday />}
        {today?.hasMedication && <TodayContent today={today} />}
      </ScreenBody>
    </>
  );
}

function EmptyToday() {
  const router = useRouter();
  return (
    <>
      <Card className="items-center px-4 py-[26px] text-center">
        <span className="grid size-[52px] place-items-center rounded-full bg-pri-s text-pri-d">
          <Icon name="pill" size={24} />
        </span>
        <b className="text-lg">
          약봉투 사진을 올려
          <br />첫 약을 등록하세요
        </b>
        <span className="text-sub">복용 일정과 알림을 바로 만들어 드려요.</span>
        <Button fullWidth onClick={() => router.push("/meds/new/rx")}>
          <Icon name="upload" />
          약봉투 사진 올리기
        </Button>
        <Button variant="secondary" fullWidth onClick={() => router.push("/meds/new/otc")}>
          약국에서 산 약 등록하기
        </Button>
      </Card>
      <p className="m-0 text-center text-sm text-sub">
        휴대폰 번호, 보호자 연결, 알림 설정은 설정에서 할 수 있어요.
      </p>
    </>
  );
}

function TodayContent({ today }) {
  const { medication, supplement } = today.progress;
  return (
    <>
      <Card className="gap-1.5 px-3.5 py-3">
        <ProgressRow label="오늘 먹은 약" taken={medication.taken} total={medication.total} />
        <div className="mt-1" />
        <ProgressRow
          label="오늘 먹은 영양제"
          taken={supplement.taken}
          total={supplement.total}
          tone="orange"
        />
      </Card>

      {today.activeAlarm && <TodayAlarmCard activeAlarm={today.activeAlarm} />}

      {today.pastMissed.map((dose) => (
        <PastMissedCard key={dose.doseRecordId} dose={dose} />
      ))}

      {today.slots.length > 0 && (
        <>
          <h2 className="m-0 text-[15px] font-bold text-ink2">오늘 일정</h2>
          <TodaySchedule slots={today.slots} />
        </>
      )}

      {today.asNeededMedications.length > 0 && (
        <AsNeededList medications={today.asNeededMedications} />
      )}

      {today.endedToday.length > 0 && (
        <Note tone="green" icon="check">
          오늘로 기간이 끝난 약: {today.endedToday.map((med) => med.displayName).join(", ")}
        </Note>
      )}
      <Note tone="gray" icon="box">
        복용 기간이 끝난 약과 중단한 약은 오늘 화면과 약 서랍에서 빠지고, 복용 기록에는 남아요.
      </Note>
    </>
  );
}

function ProgressRow({ label, taken, total, tone = "green" }) {
  return (
    <>
      <div className="flex justify-between gap-3 text-[15px]">
        <span className="text-sub">{label}</span>
        <b>
          {taken} / {total}
        </b>
      </div>
      <ProgressBar value={taken} max={total} tone={tone} label={label} />
    </>
  );
}
