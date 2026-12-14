"use client";

import { useSyncExternalStore } from "react";

/**
 * 이 탭 안에서만 쓰는 약 등록 값 (sessionStorage)
 * - 등록 전 확인 토큰: REG-03 형식상 draftJson에 넣지 않는다. 탭을 닫으면 사라지고, 없거나 만료되면 다시 확인한다.
 * - 마지막 등록 요약: MED-02 성공 뒤 작성 중 등록이 지워지므로 등록 완료 화면(SCR-017)에 보여줄 내용만 둔다.
 * 건강 정보·이름·사진은 넣지 않는다.
 */
const SAFETY_KEY = "yoyak.meds.safetyCheck";
const LAST_REGISTRATION_KEY = "yoyak.meds.lastRegistration";

function readRaw(key) {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeRaw(key, value) {
  try {
    if (value === null) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, value);
    }
  } catch {
    // 저장소를 못 쓰면 다음 단계에서 다시 확인한다
  }
}

function parse(raw) {
  try {
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function buildSafetyKey(targetUserId, itemSeqs) {
  return `${targetUserId ?? "self"}|${[...itemSeqs].sort().join(",")}`;
}

// REG-07 결과 저장 (토큰이 있을 때만)
export function saveSafetyCheck({ key, safetyCheckToken, tokenExpiresAt, warningCount }) {
  writeRaw(SAFETY_KEY, JSON.stringify({ key, safetyCheckToken, tokenExpiresAt, warningCount }));
}

/**
 * 같은 대상·같은 약으로 받은 30분 안의 토큰 (REG-07, MED-02 12/9 결정)
 * 이벤트 핸들러에서만 부른다 (지금 시각을 쓴다).
 */
export function readValidSafetyCheck(key) {
  const saved = parse(readRaw(SAFETY_KEY));
  if (!saved || saved.key !== key || !saved.safetyCheckToken) {
    return null;
  }
  // 저장 요청이 가는 동안 만료되지 않게 1분 여유를 둔다
  if (new Date(saved.tokenExpiresAt).getTime() - 60000 < Date.now()) {
    return null;
  }
  return saved;
}

export function clearSafetyCheck() {
  writeRaw(SAFETY_KEY, null);
}

export function saveLastRegistration(summary) {
  writeRaw(LAST_REGISTRATION_KEY, JSON.stringify(summary));
  window.dispatchEvent(new Event(LAST_REGISTRATION_EVENT));
}

const LAST_REGISTRATION_EVENT = "yoyak:last-registration";

function subscribeLastRegistration(callback) {
  window.addEventListener(LAST_REGISTRATION_EVENT, callback);
  return () => window.removeEventListener(LAST_REGISTRATION_EVENT, callback);
}

// 등록 완료 화면에서 읽는다. 정적 빌드 때는 null
export function useLastRegistration() {
  const raw = useSyncExternalStore(
    subscribeLastRegistration,
    () => readRaw(LAST_REGISTRATION_KEY),
    () => null,
  );
  return parse(raw);
}
