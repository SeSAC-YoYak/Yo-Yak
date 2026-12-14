"use client";

import { useMemo } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import { previewSchedule } from "@/lib/api/registrationApi";
import { SLOT_LABELS, formatMonthDay, formatTime } from "@/lib/format";
import { formatDateRange, formatDurationChoice, formatScheduleLabel } from "@/lib/meds/medsFormat";
import { useDebouncedValue } from "@/lib/meds/useDebouncedValue";

/**
 * "이렇게 알려드릴게요" 미리보기 (MED-01, 저장하지 않음)
 * 등록 대상의 식사·취침 시간으로 서버가 계산한다 (대신 등록이면 부모님 식사 시간).
 */
export default function AlarmPreviewCard({
  targetUserId,
  schedules,
  durationType,
  customDays,
  firstDoseSlot,
  title = "이렇게 알려드릴게요",
}) {
  const isAsNeeded = durationType === "AS_NEEDED";
  // 배열이 매번 새로 만들어져도 같은 내용이면 다시 부르지 않도록 문자열로 비교한다
  const payloadKey = JSON.stringify({
    targetUserId,
    schedules: isAsNeeded ? [] : schedules,
    durationType,
    customDays: durationType === "CUSTOM" ? customDays : null,
    firstDoseSlot: firstDoseSlot ?? null,
  });
  const debouncedKey = useDebouncedValue(payloadKey);
  const debouncedPayload = useMemo(() => JSON.parse(debouncedKey), [debouncedKey]);
  const canPreview = Boolean(durationType) && (isAsNeeded || schedules.length > 0);

  const previewQuery = useQuery({
    queryKey: ["medPreview", debouncedKey],
    queryFn: () => previewSchedule(debouncedPayload),
    enabled: canPreview && Boolean(debouncedPayload.durationType) && !isAsNeeded,
    placeholderData: keepPreviousData,
    retry: false,
  });

  if (isAsNeeded) {
    return (
      <Card>
        <h2 className="m-0 text-[15px] font-bold text-ink2">이렇게 해둘게요</h2>
        <p className="m-0 text-sub">
          알림 없이 서랍에 넣어둘게요. 드실 때 기록하면 오늘 복용량에 더해져요.
        </p>
      </Card>
    );
  }

  return (
    <Card>
      <h2 className="m-0 text-[15px] font-bold text-ink2">{title}</h2>
      {!schedules.length && <p className="m-0 text-sub">알림 받을 때를 골라 주세요.</p>}
      {schedules.length > 0 && !durationType && (
        <p className="m-0 text-sub">얼마 동안 드실지 골라 주세요.</p>
      )}
      {canPreview && previewQuery.isPending && (
        <p className="m-0 text-sub" role="status">
          알림 시각을 계산하는 중이에요
        </p>
      )}
      {canPreview && previewQuery.isError && (
        <div className="flex flex-col gap-2">
          <p className="m-0 text-danger-d">{previewQuery.error.message}</p>
          <Button variant="secondary" size="sm" onClick={() => previewQuery.refetch()}>
            다시 시도
          </Button>
        </div>
      )}
      {canPreview && previewQuery.data && (
        <PreviewRows
          data={previewQuery.data}
          schedules={schedules}
          durationType={durationType}
          customDays={customDays}
        />
      )}
    </Card>
  );
}

function PreviewRows({ data, schedules, durationType, customDays }) {
  const rows = data.alarmTimes ?? [];
  return (
    <>
      {rows.map((row, index) => {
        const matched = schedules.find((schedule) => schedule.slotType === row.slotType);
        return (
          <div key={`${row.slotType}-${index}`} className="flex justify-between gap-3">
            <span className="text-sub">
              {matched ? formatScheduleLabel(matched) : SLOT_LABELS[row.slotType]}
            </span>
            <b className="text-pri-d">{row.alarmTime}</b>
          </div>
        );
      })}
      <div className="my-0.5 h-px bg-line" />
      <p className="m-0 text-[15px] text-sub">
        {[
          formatDurationChoice(durationType, customDays),
          formatDateRange(data.startDate, data.endDate),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {data.firstAlarmAt && (
        <p className="m-0 text-[15px] text-sub">
          첫 알림: {formatMonthDay(data.firstAlarmAt)} {formatTime(data.firstAlarmAt)}
        </p>
      )}
    </>
  );
}
