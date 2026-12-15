"use client";

import { useEffect, useState } from "react";

// 값이 delay 동안 바뀌지 않으면 돌려준다 (미리보기 요청을 줄인다)
export function useDebouncedValue(value, delay = 400) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
