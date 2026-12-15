"use client";

import Button from "./Button";

/**
 * 확인 모달 (목업 .pmodal, 화면 설계서 4번 탈퇴 확인 등)
 * 데이터를 지우거나 바꾸기 전에 한 번 더 묻는다.
 * tone="danger": 확인 버튼 빨강 (내 데이터 모두 삭제, 연결 해제 등)
 */
export default function ConfirmModal({
  isOpen,
  title,
  description,
  confirmLabel = "확인",
  cancelLabel = "취소",
  tone = "primary",
  isPending = false,
  onConfirm,
  onCancel,
}) {
  if (!isOpen) {
    return null;
  }

  return (
    <div className="absolute inset-0 z-[60] flex items-center justify-center bg-[rgba(20,25,22,0.5)] p-6">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-modal-title"
        className="flex w-full flex-col gap-3 rounded-[20px] bg-white p-5"
      >
        <b id="confirm-modal-title" className="text-[17px]">
          {title}
        </b>
        {description && <p className="m-0 text-sub">{description}</p>}
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" className="flex-1" onClick={onCancel}>
            {cancelLabel}
          </Button>
          <Button
            variant={tone === "danger" ? "danger" : "primary"}
            size="sm"
            className="flex-1"
            disabled={isPending}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
