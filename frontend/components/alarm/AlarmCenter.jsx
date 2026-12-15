"use client";

import { usePathname, useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import FullScreenAlarm from "@/components/common/FullScreenAlarm";
import { useToast } from "@/components/common/Toast";
import { useAlarmPolling } from "@/hooks/useAlarmPolling";
import { snoozeAlarm } from "@/lib/api/alarmApi";
import { SLOT_LABELS, addMinutesIso, formatMonthDay, formatTime } from "@/lib/format";

// 단계별 알림 시각: 첫 알림 기준 0 · 15 · 30 · 60분, 미복용 처리 75분 (정책정의서 3번)
const STEP_OFFSET_MINUTES = { 1: 0, 2: 15, 3: 30, 4: 60 };
const MISSED_OFFSET_MINUTES = 75;

function describeAlarm(alarm) {
  const slotLabel = SLOT_LABELS[alarm.slotType] ?? "";

  if (alarm.alarmType === "NUDGE") {
    return {
      timeLabel: formatTime(new Date()),
      status: `${alarm.senderName ?? "보호자"} 님이 ${slotLabel} 약 드셨는지 물어봐요`,
      statusTone: "warn",
    };
  }

  const step = alarm.alarmStep ?? 1;
  const timeLabel = formatTime(addMinutesIso(alarm.scheduledAt, STEP_OFFSET_MINUTES[step] ?? 0));

  if (step === 2) {
    return { timeLabel, status: "두 번째 알림이에요" };
  }
  if (step === 3) {
    return {
      timeLabel,
      status: alarm.guardianNotified
        ? "30분이 지났어요 · 보호자에게도 알렸어요"
        : "30분이 지났어요",
      statusTone: "warn",
    };
  }
  if (step === 4) {
    const missedAt = formatTime(addMinutesIso(alarm.scheduledAt, MISSED_OFFSET_MINUTES));
    return { timeLabel, status: "마지막 알림이에요", statusTone: "warn", missedAt };
  }
  return { timeLabel };
}

/**
 * 전체 화면 복용 알림 (SCR-021). 온보딩을 마친 화면의 레이아웃에 하나만 둔다.
 * [먹었어요] → 복용 체크리스트(SCR-022) / [미룰게요] → ALM-02
 */
export default function AlarmCenter() {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const showToast = useToast();
  // 체크리스트를 보고 있을 때는 덮지 않는다
  const isOnChecklist = pathname.startsWith("/today/check");
  const { currentAlarm, markHandled } = useAlarmPolling();

  const snoozeMutation = useMutation({
    mutationFn: (alarmId) => snoozeAlarm(alarmId),
    onSuccess: ({ nextAlarmAt }) => {
      showToast(`${formatTime(nextAlarmAt)}에 다시 알려드릴게요.`);
      queryClient.invalidateQueries({ queryKey: ["today"] });
    },
    onError: (error) => showToast(error.message),
  });

  if (!currentAlarm || isOnChecklist) {
    return null;
  }

  const { timeLabel, status, statusTone, missedAt } = describeAlarm(currentAlarm);
  const canSnooze = currentAlarm.alarmType === "DOSE" && currentAlarm.canSnooze;

  const handleTake = () => {
    markHandled(currentAlarm.alarmId);
    router.push(`/today/check?slotId=${currentAlarm.slotId}&alarmId=${currentAlarm.alarmId}`);
  };

  const handleSnooze = () => {
    markHandled(currentAlarm.alarmId);
    snoozeMutation.mutate(currentAlarm.alarmId);
  };

  return (
    <FullScreenAlarm
      isOpen
      dateLabel={formatMonthDay(new Date())}
      timeLabel={timeLabel}
      status={status}
      statusTone={statusTone}
      snoozeHint={
        currentAlarm.nextAlarmAt
          ? `${formatTime(currentAlarm.nextAlarmAt)}에 다시 알려드려요`
          : undefined
      }
      note={
        canSnooze
          ? undefined
          : missedAt
            ? `${missedAt}까지 기록이 없으면 '못 먹음'으로 기록하고 보호자에게 알려요.`
            : " "
      }
      onTake={handleTake}
      onSnooze={handleSnooze}
    />
  );
}
