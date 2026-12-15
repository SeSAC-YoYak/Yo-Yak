// 목 서버 공통 도우미. 영역별 라우트 파일(lib/api/mock/*Routes.js)이 이것만 가져다 쓴다.

export const MOCK_STATE_KEY = "yoyak.mock.state";
export const DEVICE_TOKEN_KEY = "yoyak.deviceToken";
export const MINUTE = 60000;

export function loadState() {
  try {
    return JSON.parse(window.localStorage.getItem(MOCK_STATE_KEY)) ?? {};
  } catch {
    return {};
  }
}

export function saveState(state) {
  try {
    window.localStorage.setItem(MOCK_STATE_KEY, JSON.stringify(state));
  } catch {
    // 저장하지 못해도 화면 개발에는 지장 없음
  }
}

export function ok(data, message, status = 200) {
  return { status, body: { success: true, data, message } };
}

export function fail(status, errorCode, message) {
  return { status, body: { success: false, data: null, message, errorCode } };
}

export const TOKEN_INVALID = () =>
  fail(401, "DEVICE_TOKEN_INVALID", "처음부터 다시 시작해 주세요.");
export const INVALID_INPUT = () => fail(400, "INVALID_INPUT", "입력 값을 확인해 주세요.");

export function getAccount(state, token) {
  return token && state.accounts?.[token];
}

export function saveAccount(state, token, account) {
  saveState({ ...state, accounts: { ...state.accounts, [token]: account } });
}

// 토큰 확인 뒤 handler({ state, token, account, body, params }) 호출
export function withAccount(handler) {
  return (state, token, body, params) => {
    const account = getAccount(state, token);
    if (!account) return TOKEN_INVALID();
    return handler({ state, token, account, body, params });
  };
}

// KST 날짜 "YYYY-MM-DD"
export function kstDateString(offsetDays = 0) {
  const now = new Date(Date.now() + 9 * 60 * MINUTE + offsetDays * 24 * 60 * MINUTE);
  return now.toISOString().slice(0, 10);
}

export function kstIso(date, time) {
  return `${date}T${time}:00+09:00`;
}
