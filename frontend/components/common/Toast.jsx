"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

/**
 * 토스트 (화면 설계서 4번: 화면 하단, 저장·복사·기록 완료, '화면만' 안내)
 * 목업 .toast: 어두운 배경, 탭바 위, 2.6초 뒤 사라짐
 *
 * 쓰는 법: const showToast = useToast(); showToast("저장했어요");
 */
const TOAST_DURATION_MS = 2600;

const ToastContext = createContext(() => {});

export function ToastProvider({ children }) {
  const [message, setMessage] = useState("");
  const [isVisible, setIsVisible] = useState(false);
  const timerRef = useRef(null);

  const showToast = useCallback((nextMessage) => {
    clearTimeout(timerRef.current);
    setMessage(nextMessage);
    setIsVisible(true);
    timerRef.current = setTimeout(() => setIsVisible(false), TOAST_DURATION_MS);
  }, []);

  useEffect(() => () => clearTimeout(timerRef.current), []);

  return (
    <ToastContext.Provider value={showToast}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className={`pointer-events-none absolute right-[18px] bottom-24 left-[18px] z-40 rounded-[14px] bg-dark px-4 py-[13px] text-[15px] leading-normal text-white transition duration-200 ${
          isVisible ? "translate-y-0 opacity-100" : "translate-y-2.5 opacity-0"
        }`}
      >
        {message}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
