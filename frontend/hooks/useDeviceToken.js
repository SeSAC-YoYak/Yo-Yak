"use client";

import { useSyncExternalStore } from "react";
import { DEVICE_TOKEN_EVENT, getDeviceToken } from "@/lib/api/client";

function subscribe(onChange) {
  window.addEventListener("storage", onChange);
  window.addEventListener(DEVICE_TOKEN_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(DEVICE_TOKEN_EVENT, onChange);
  };
}

/**
 * 저장된 기기 토큰. 정적 빌드(서버)에서는 알 수 없으므로 undefined,
 * 브라우저에서는 토큰 문자열 또는 null(없음)을 돌려준다.
 */
export function useDeviceToken() {
  return useSyncExternalStore(subscribe, getDeviceToken, () => undefined);
}
