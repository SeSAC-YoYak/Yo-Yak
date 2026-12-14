"use client";

import { useQuery } from "@tanstack/react-query";
import { getPastMedications } from "@/lib/api/drawerApi";

export const PAST_MEDICATIONS_QUERY_KEY = ["pastMedications"];

// DRW-04 지난 약 목록 (Should)
export function usePastMedications({ enabled = true } = {}) {
  return useQuery({
    queryKey: PAST_MEDICATIONS_QUERY_KEY,
    queryFn: () => getPastMedications(),
    enabled,
  });
}

/**
 * 지난 약 다시 먹기(DRW-05)의 등록 대상
 * 확인 필요: DRW-04 명세 응답에는 itemSeq·doseAmount·doseUnit·dailyFrequency가 없는데,
 * REG-07(candidateItemSeqs)과 DRW-05 요청(doseAmount·doseUnit 필수)에 필요하다.
 * 서버가 이 필드를 함께 주면 그대로 쓰고, 없으면 다시 먹기를 막는다 (isAvailable false).
 */
export function useRestartSource(restartId) {
  const pastQuery = usePastMedications({ enabled: Boolean(restartId) });
  const item =
    pastQuery.data?.medications?.find(
      (medication) => String(medication.medicationId) === String(restartId),
    ) ?? null;
  const source = item
    ? {
        draftSource: "RESTART",
        medicationType: item.medicationType,
        search: {
          itemSeq: item.itemSeq ?? null,
          itemName: item.displayName,
          doseAmount: item.doseAmount ?? null,
          doseUnit: item.doseUnit ?? null,
          dailyFrequency: item.dailyFrequency ?? null,
        },
        doseText: item.doseText,
        isAvailable: Boolean(item.canRestart && item.itemSeq && item.doseAmount && item.doseUnit),
      }
    : null;
  return { pastQuery, item, source };
}
