// 약봉투 사진 처리 (기기 안에서만, 화면 설계서 SCR-011). 원본은 어디에도 올리지 않는다.
import { ApiError } from "@/lib/api/client";

// 정책정의서: JPG·PNG, 장당 10MB, 한 번에 1장
export const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png"];
export const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
export const INVALID_IMAGE_MESSAGE = "사진 파일(JPG, PNG)만 올릴 수 있어요.";

// NFR-008·REG-01: 인식 타임아웃 20초 -> 메인 서버 기다리는 시간 25초 + 여유 시간 5초
export const RECOGNIZE_TIMEOUT_MS = 30000;

// 잘라낸 사진의 긴 변 최대 길이. 글자는 읽히고 용량은 10MB보다 충분히 작게.
const MAX_OUTPUT_SIDE = 2000;

export function validateImageFile(file) {
  if (!file) {
    return null;
  }
  if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
    return {
      title: INVALID_IMAGE_MESSAGE,
      detail: `${file.name}은(는) 올릴 수 없어요. 같은 화면에서 다시 골라 주세요.`,
    };
  }
  if (file.size > MAX_IMAGE_BYTES) {
    return {
      title: INVALID_IMAGE_MESSAGE,
      detail: "장당 10MB까지 올릴 수 있어요. 더 작은 사진을 골라 주세요.",
    };
  }
  return null;
}

export function formatFileSize(bytes) {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
  }
  return `${Math.max(1, Math.round(bytes / 1024))}KB`;
}

// rect: 사진 크기에 대한 비율 { x, y, w, h } (0~1)
export function cropImageToCanvas(image, rect) {
  const sourceX = Math.round(rect.x * image.naturalWidth);
  const sourceY = Math.round(rect.y * image.naturalHeight);
  const sourceWidth = Math.max(1, Math.round(rect.w * image.naturalWidth));
  const sourceHeight = Math.max(1, Math.round(rect.h * image.naturalHeight));
  const scale = Math.min(1, MAX_OUTPUT_SIDE / Math.max(sourceWidth, sourceHeight));

  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(sourceWidth * scale));
  canvas.height = Math.max(1, Math.round(sourceHeight * scale));
  const context = canvas.getContext("2d");
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(
    image,
    sourceX,
    sourceY,
    sourceWidth,
    sourceHeight,
    0,
    0,
    canvas.width,
    canvas.height,
  );
  return canvas;
}

export function canvasToJpegBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new ApiError(INVALID_IMAGE_MESSAGE))),
      "image/jpeg",
      0.9,
    );
  });
}

export function withTimeout(promise, timeoutMs) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(
      () => reject(new ApiError("잠시 후 다시 시도해 주세요.", { errorCode: "TIMEOUT" })),
      timeoutMs,
    );
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}
