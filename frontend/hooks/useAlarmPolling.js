"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getPendingAlarms, markAlarmDisplayed } from "@/lib/api/alarmApi";

export const PENDING_ALARMS_QUERY_KEY = ["alarms", "pending"];

const DEFAULT_POLL_SECONDS = 30;

// 복약자 폰에 전체 화면으로 띄우는 알림 종류. GUARDIAN_*는 보호자 폰 배너라 보호자 화면 담당이 붙인다.
const FULL_SCREEN_ALARM_TYPES = ["DOSE", "NUDGE"];

/**
 * 알림 30초 폴링 — 앱 전체에서 이 훅 하나만 쓴다 (코드 컨벤션 5.4, ALM-01).
 * - 한 탭 안에서는 이미 처리한 alarmId를 다시 띄우지 않는다 (ALM-01 중복 방지).
 * - 띄우면 ALM-04로 전달 완료를 한 번 기록한다.
 * - 다른 탭에서 응답하면 다음 조회부터 목록에서 빠지므로 여기서도 사라진다.
 */
export function useAlarmPolling({ enabled = true } = {}) {
  const [handledIds, setHandledIds] = useState(() => new Set());
  const reportedIdsRef = useRef(new Set());

  const alarmsQuery = useQuery({
    queryKey: PENDING_ALARMS_QUERY_KEY,
    queryFn: getPendingAlarms,
    enabled,
    refetchInterval: (query) =>
      (query.state.data?.pollIntervalSeconds ?? DEFAULT_POLL_SECONDS) * 1000,
    refetchOnWindowFocus: true,
    retry: false,
  });

  const currentAlarm =
    alarmsQuery.data?.alarms?.find(
      (alarm) =>
        FULL_SCREEN_ALARM_TYPES.includes(alarm.alarmType) && !handledIds.has(alarm.alarmId),
    ) ?? null;

  const currentAlarmId = currentAlarm?.alarmId;

  useEffect(() => {
    if (!currentAlarmId || reportedIdsRef.current.has(currentAlarmId)) {
      return;
    }
    reportedIdsRef.current.add(currentAlarmId);
    // 기록에 실패해도 알림은 그대로 보여준다 (서버가 다음 조회 때 다시 돌려준다)
    markAlarmDisplayed(currentAlarmId).catch(() => {});
  }, [currentAlarmId]);

  const markHandled = (alarmId) => {
    setHandledIds((prev) => new Set(prev).add(alarmId));
  };

  return { currentAlarm, markHandled };
}
