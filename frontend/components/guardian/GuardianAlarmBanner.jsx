"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Icon from "@/components/common/Icon";
import { PENDING_ALARMS_QUERY_KEY } from "@/hooks/useAlarmPolling";
import { getPendingAlarms, markAlarmDisplayed } from "@/lib/api/alarmApi";
import { GUARDIAN_DASHBOARD_QUERY_KEY } from "@/lib/care/careQueryKeys";
import { SLOT_LABELS, addMinutesIso, formatTime } from "@/lib/format";

const GUARDIAN_ALARM_TYPES = ["GUARDIAN_UNCHECKED", "GUARDIAN_MISSED"];

// 정책정의서 3번: 첫 알림 뒤 30분에 미확인 알림, 75분(마지막 알림 + 15분)에 미복용 알림
const ALARM_OFFSET_MINUTES = { GUARDIAN_UNCHECKED: 30, GUARDIAN_MISSED: 75 };

// 레이아웃((tabs)·(app))이 바뀌어 다시 마운트돼도 이 탭에서 닫은 배너·기록한 알림은 다시 띄우지 않는다
const dismissedAlarmIds = new Set();
const reportedAlarmIds = new Set();

/**
 * 보호자 알림 배너 (화면 설계서 4번, ALM-01 GUARDIAN_UNCHECKED · GUARDIAN_MISSED)
 * 보호자 폰 상단에 "○○ 님이 점심 약을 30분째 안 드셨어요" / "못 드셨어요"를 띄운다. 누르면 SCR-060.
 * 받을 알림은 공통 폴링 훅(useAlarmPolling)과 같은 캐시를 읽기만 한다 (폴링은 그 훅 하나에서만, 코드 컨벤션 5.4).
 * 띄운 알림은 ALM-04로 전달 완료를 한 번 기록한다.
 */
export default function GuardianAlarmBanner() {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const [, setDismissVersion] = useState(0);

  const alarmsQuery = useQuery({
    queryKey: PENDING_ALARMS_QUERY_KEY,
    queryFn: getPendingAlarms,
    retry: false,
  });

  // 복약 현황 화면에서는 같은 내용이 상태 카드로 보이므로 배너를 띄우지 않는다 (목업)
  const isOnGuardianScreen = pathname.startsWith("/guardian");
  const guardianAlarms = (alarmsQuery.data?.alarms ?? []).filter(
    (alarm) =>
      GUARDIAN_ALARM_TYPES.includes(alarm.alarmType) && !dismissedAlarmIds.has(alarm.alarmId),
  );
  // 미복용 알림을 30분 미확인 알림보다 먼저 보여준다
  const alarm = isOnGuardianScreen
    ? null
    : (guardianAlarms.find((item) => item.alarmType === "GUARDIAN_MISSED") ??
      guardianAlarms[0] ??
      null);
  const alarmId = alarm?.alarmId;

  useEffect(() => {
    if (!alarmId || reportedAlarmIds.has(alarmId)) {
      return;
    }
    reportedAlarmIds.add(alarmId);
    // 기록에 실패해도 배너는 그대로 보여준다 (서버가 다음 조회 때 다시 돌려준다)
    markAlarmDisplayed(alarmId).catch(() => {});
  }, [alarmId]);

  if (!alarm) {
    return null;
  }

  const patientName = alarm.patientName ?? "복약자";
  const slotLabel = SLOT_LABELS[alarm.slotType] ?? "";
  const isMissed = alarm.alarmType === "GUARDIAN_MISSED";
  const message = isMissed
    ? `${patientName} 님이 ${slotLabel} 약을 못 드셨어요`
    : `${patientName} 님이 ${slotLabel} 약을 30분째 안 드셨어요`;
  const alarmTime = alarm.scheduledAt
    ? formatTime(addMinutesIso(alarm.scheduledAt, ALARM_OFFSET_MINUTES[alarm.alarmType]))
    : "";

  const handleDismiss = () => {
    dismissedAlarmIds.add(alarm.alarmId);
    setDismissVersion((prev) => prev + 1);
  };

  const handleOpenDashboard = () => {
    handleDismiss();
    queryClient.invalidateQueries({ queryKey: GUARDIAN_DASHBOARD_QUERY_KEY });
    router.push("/guardian");
  };

  return (
    <div
      role="alert"
      className="absolute top-2.5 right-2.5 left-2.5 z-40 flex flex-col gap-2 rounded-[18px] border-[1.5px] border-[#e2b57a] bg-[#fff7ec] p-3.5 text-ink shadow-[0_12px_30px_rgba(0,0,0,0.28)]"
    >
      <button
        type="button"
        aria-label="알림 닫기"
        onClick={handleDismiss}
        className="absolute top-1 right-1 grid size-11 place-items-center rounded-[10px] opacity-70 hover:bg-black/5"
      >
        <Icon name="close" size={18} />
      </button>
      <span className="pr-10 text-sm text-ink2">약 챙기기{alarmTime ? ` · ${alarmTime}` : ""}</span>
      <b className="pr-7 text-base">{message}</b>
      {alarm.uncheckedCount > 0 && (
        <span className="text-sm text-ink2">안 드신 약 {alarm.uncheckedCount}개</span>
      )}
      <Button size="sm" onClick={handleOpenDashboard}>
        {patientName} 님 복약 현황 보기
      </Button>
    </div>
  );
}
