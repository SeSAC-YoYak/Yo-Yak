"use client";

import { useCallback, useMemo } from "react";
import { useSearchParams } from "next/navigation";

// 들어온 곳 (화면 설계서 SCR-010: 오늘·서랍·보호자를 기억해 SCR-017에서 돌아갈 곳을 정한다)
const FROM_VALUES = ["today", "drawer", "guardian", "chat"];

/**
 * 약 등록 흐름 공통 쿼리
 * - targetUserId: 대신 등록이면 부모님 ID (보호자 화면 SCR-060에서 /meds/new?targetUserId=3&from=guardian)
 * - from: 들어온 곳
 * 정적 배포라 단계 사이 상태는 서버 작성 중 등록(REG-02·03)에 두고, 이 두 값만 주소로 넘긴다.
 * useSearchParams를 쓰므로 화면을 <Suspense>로 감싼다.
 */
export function useRegContext() {
  const searchParams = useSearchParams();
  const rawTarget = searchParams.get("targetUserId");
  const targetUserId = rawTarget && /^\d+$/.test(rawTarget) ? Number(rawTarget) : null;
  const rawFrom = searchParams.get("from");
  const from = FROM_VALUES.includes(rawFrom) ? rawFrom : null;

  const buildUrl = useCallback(
    (path, extra = {}) => {
      const params = new URLSearchParams();
      if (targetUserId) params.set("targetUserId", String(targetUserId));
      if (from) params.set("from", from);
      Object.entries(extra).forEach(([key, value]) => {
        if (value !== null && value !== undefined && value !== "") {
          params.set(key, String(value));
        }
      });
      const query = params.toString();
      return query ? `${path}?${query}` : path;
    },
    [targetUserId, from],
  );

  return useMemo(
    () => ({ targetUserId, from, isProxy: targetUserId !== null, buildUrl, searchParams }),
    [targetUserId, from, buildUrl, searchParams],
  );
}
