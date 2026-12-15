"use client";

import Button from "@/components/common/Button";
import { formatTime } from "@/lib/format";

const STEP_LABELS = {
  "SCR-012": "약봉투 확인",
  "SCR-013": "이름으로 검색",
  "SCR-014": "일반의약품 확인",
  "SCR-015": "등록 전 확인",
  "SCR-016": "복용 시간·기간",
};

/**
 * 화면 설계서 SCR-010: 작성 중인 등록이 있으면 먼저 묻는다.
 * [이어서 하기] / [새로 등록] / [임시 저장 취소]. 새로 등록과 임시 저장 취소는 작성 중 내용을 지운다.
 * 버튼이 셋이라 공통 ConfirmModal 대신 따로 둔다.
 */
export default function DraftResumeModal({ draft, isPending, onResume, onRestart, onDiscard }) {
  if (!draft) {
    return null;
  }
  const stepLabel = STEP_LABELS[draft.currentStep];

  return (
    <div className="absolute inset-0 z-[60] flex items-center justify-center bg-[rgba(20,25,22,0.5)] p-6">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="draft-resume-title"
        className="flex w-full flex-col gap-3 rounded-[20px] bg-white p-5"
      >
        <b id="draft-resume-title" className="text-[17px]">
          등록하던 약이 있어요. 이어서 할까요?
        </b>
        <p className="m-0 text-sub">
          {stepLabel ? `'${stepLabel}' 단계에서 멈췄어요. ` : ""}
          [새로 등록]이나 [임시 저장 취소]를 누르면 작성 중 내용은 지워져요.
          {draft.expiresAt ? ` ${formatTime(draft.expiresAt)}까지 보관해요.` : ""}
        </p>
        <Button size="sm" disabled={isPending} onClick={onResume}>
          이어서 하기
        </Button>
        <div className="flex gap-2">
          <Button
            variant="secondary"
            size="sm"
            className="flex-1"
            disabled={isPending}
            onClick={onRestart}
          >
            새로 등록
          </Button>
          <Button
            variant="secondary"
            size="sm"
            className="flex-1"
            disabled={isPending}
            onClick={onDiscard}
          >
            임시 저장 취소
          </Button>
        </div>
      </div>
    </div>
  );
}
