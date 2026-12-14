// 메인 서버(/api/v1) 공통 클라이언트. 화면 컴포넌트에서 fetch를 직접 쓰지 않는다 (코드 컨벤션 5.3).

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";
// 메인 서버 없이 개발할 때만 true (lib/api/mockServer.js). 배포에서는 절대 켜지 않는다.
const IS_MOCK = process.env.NEXT_PUBLIC_API_MOCK === "true";
const DEVICE_TOKEN_KEY = "yoyak.deviceToken";

export const GENERIC_ERROR_MESSAGE = "잠시 후 다시 시도해 주세요.";

export class ApiError extends Error {
  constructor(message, { status, errorCode } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

// 기기 토큰 (DEV-01에서 발급, 헤더 X-Device-Token)
export function getDeviceToken() {
  try {
    return window.localStorage.getItem(DEVICE_TOKEN_KEY);
  } catch {
    return null;
  }
}

// 같은 탭 안에서 토큰이 바뀐 것을 알리는 이벤트 (hooks/useDeviceToken)
export const DEVICE_TOKEN_EVENT = "yoyak:device-token";

export function setDeviceToken(token) {
  try {
    window.localStorage.setItem(DEVICE_TOKEN_KEY, token);
  } catch {
    // 저장소를 못 쓰는 환경(사생활 보호 모드 등)에서는 저장하지 않는다
  }
  window.dispatchEvent(new Event(DEVICE_TOKEN_EVENT));
}

export function clearDeviceToken() {
  try {
    window.localStorage.removeItem(DEVICE_TOKEN_KEY);
  } catch {
    // 위와 같음
  }
  window.dispatchEvent(new Event(DEVICE_TOKEN_EVENT));
}

function buildHeaders(body, extraHeaders) {
  const headers = { Accept: "application/json", ...extraHeaders };
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const token = getDeviceToken();
  if (token) {
    headers["X-Device-Token"] = token;
  }
  return headers;
}

function serializeBody(body) {
  if (body === undefined || body instanceof FormData) {
    return body;
  }
  return JSON.stringify(body);
}

/**
 * 응답 형식: { success, data, message, errorCode } (메인·AI 서버 공통)
 * 성공하면 data만 돌려주고, 실패하면 ApiError를 던진다.
 * message는 정책정의서 8번 문구라 그대로 보여줘도 된다. 없으면 공통 문구를 쓴다.
 */
async function request(method, path, { body, headers } = {}) {
  if (IS_MOCK) {
    const { handleMockRequest } = await import("./mockServer");
    const mock = await handleMockRequest(method, path, body, getDeviceToken());
    return unwrap(mock.status, mock.body);
  }

  if (!API_URL) {
    // .env.local이 없으면 요청이 프론트 개발 서버(:3000)로 가서 404가 난다. 보내기 전에 막는다.
    console.error(
      "NEXT_PUBLIC_API_URL이 없어요. frontend/.env.local을 만들어 주세요 (README 참고).",
    );
    throw new ApiError(GENERIC_ERROR_MESSAGE, { status: 0 });
  }

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: buildHeaders(body, headers),
      body: serializeBody(body),
    });
  } catch {
    throw new ApiError(GENERIC_ERROR_MESSAGE, { status: 0 });
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  return unwrap(response.status, payload);
}

function unwrap(status, payload) {
  const isOk = status >= 200 && status < 300;
  if (!isOk || !payload?.success) {
    throw new ApiError(payload?.message || GENERIC_ERROR_MESSAGE, {
      status,
      errorCode: payload?.errorCode,
    });
  }
  return payload.data;
}

export const apiClient = {
  get: (path, options) => request("GET", path, options),
  post: (path, body, options) => request("POST", path, { ...options, body }),
  put: (path, body, options) => request("PUT", path, { ...options, body }),
  patch: (path, body, options) => request("PATCH", path, { ...options, body }),
  delete: (path, options) => request("DELETE", path, options),
};
