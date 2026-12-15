"use client";

import { useQuery } from "@tanstack/react-query";
import { getMe } from "@/lib/api/meApi";

export const ME_QUERY_KEY = ["me"];

// ME-01. 기기 토큰이 있을 때만 부른다.
export function useMe({ enabled = true } = {}) {
  return useQuery({ queryKey: ME_QUERY_KEY, queryFn: getMe, enabled });
}
