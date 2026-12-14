"use client";

import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import { useToast } from "@/components/common/Toast";
import { snoozeAlarm } from "@/lib/api/alarmApi";
import { SLOT_LABELS, formatTime } from "@/lib/format";

const SUB_TEXT = "text-sm text-[#c5ccc7]";

/**
 * 오늘 화면의 복용 알림 카드 (SCR-020, TDY-01 activeAlarm)
 * UPCOMING: 다음 알림 / REMINDING: 알림 중·미룸 [먹었어요][미룰게요] / MISSED: 미복용 [지금 먹었어요]
 */
export default function TodayAlarmCard({ activeAlarm }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();

  const snoozeMutation = useMutation({
    mutationFn: () => snoozeAlarm(activeAlarm.alarmId),
    onSuccess: ({ nextAlarmAt }) => {
      showToast(`${formatTime(nextAlarmAt)}에 다시 알려드릴게요.`);
      queryClient.invalidateQueries({ queryKey: ["today"] });
    },
    onError: (error) => showToast(error.message),
  });

  const slotLabel = SLOT_LABELS[activeAlarm.slotType];
  const scheduledTime = formatTime(activeAlarm.scheduledAt);

  const handleTake = () => {
    const alarmQuery = activeAlarm.alarmId ? `&alarmId=${activeAlarm.alarmId}` : "";
    router.push(`/today/check?slotId=${activeAlarm.slotId}${alarmQuery}`);
  };

  if (activeAlarm.slotState === "UPCOMING") {
    return (
      <Card variant="dark">
        <span className={SUB_TEXT}>다음 알림</span>
        <b className="text-xl">
          {scheduledTime} · {slotLabel} 약
        </b>
      </Card>
    );
  }

  if (activeAlarm.slotState === "MISSED") {
    return (
      <Card variant="dark">
        <span className={SUB_TEXT}>미복용으로 기록 · 보호자에게 알렸어요</span>
        <b className="text-xl">{slotLabel} 약을 못 드셨어요</b>
        <span className={SUB_TEXT}>지금이라도 드셨다면 체크해 주세요.</span>
        <Button variant="white" size="sm" onClick={handleTake}>
          지금 먹었어요
        </Button>
      </Card>
    );
  }

  // REMINDING (알림 중·미룸)
  return (
    <Card variant="dark">
      <span className={SUB_TEXT}>
        {scheduledTime} · {slotLabel}
        {activeAlarm.canSnooze ? "" : " · 마지막 알림"}
      </span>
      <b className="text-[21px]">복용 시간이에요</b>
      {activeAlarm.nextAlarmAt && activeAlarm.canSnooze && (
        <span className={SUB_TEXT}>
          체크하지 않으면 {formatTime(activeAlarm.nextAlarmAt)}에 다시 알려드려요
        </span>
      )}
      <div className="flex gap-2">
        <Button variant="white" size="sm" className="flex-1" onClick={handleTake}>
          먹었어요
        </Button>
        {activeAlarm.canSnooze && activeAlarm.alarmId && (
          <Button
            variant="outline"
            size="sm"
            className="flex-1"
            disabled={snoozeMutation.isPending}
            onClick={() => snoozeMutation.mutate()}
          >
            미룰게요
          </Button>
        )}
      </div>
    </Card>
  );
}
