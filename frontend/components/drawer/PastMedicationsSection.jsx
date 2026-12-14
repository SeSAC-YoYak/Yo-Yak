"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import TextButton from "@/components/common/TextButton";
import { MEDICATION_TYPE_LABELS, formatYmdShort } from "@/lib/meds/medsFormat";
import { usePastMedications } from "@/lib/meds/useRestartSource";

const STATUS_TAGS = {
  COMPLETED: { label: "기간 끝남", tone: "gray", verb: "끝남" },
  STOPPED: { label: "중단", tone: "orange", verb: "중단" },
};

/**
 * [지난 약] (Should, DRW-04): 기간이 끝났거나 중단한 약과 [다시 먹기]
 * 다시 먹기는 새 약으로 등록한다: 등록 전 확인(SCR-015) → 복용 시간·기간(SCR-016) → DRW-05 (12/9 결정)
 * 열 때만 불러온다.
 */
export default function PastMedicationsSection() {
  const router = useRouter();
  const [isOpen, setIsOpen] = useState(false);
  const pastQuery = usePastMedications({ enabled: isOpen });
  const medications = pastQuery.data?.medications ?? [];

  return (
    <Card>
      <div className="flex items-center gap-2">
        <div className="flex min-w-0 flex-1 flex-col">
          <h2 className="m-0 text-base font-bold">지난 약</h2>
          <span className="text-sm text-sub">기간이 끝났거나 중단한 약이에요</span>
        </div>
        <TextButton aria-expanded={isOpen} onClick={() => setIsOpen((prev) => !prev)}>
          {isOpen ? "닫기" : "보기"}
        </TextButton>
      </div>

      {isOpen && pastQuery.isPending && <LoadingState />}
      {isOpen && pastQuery.isError && (
        <ErrorState message={pastQuery.error.message} onRetry={() => pastQuery.refetch()} />
      )}
      {isOpen && pastQuery.isSuccess && medications.length === 0 && (
        <p className="m-0 text-sub">지난 약이 없어요.</p>
      )}
      {isOpen &&
        medications.map((medication) => {
          const status = STATUS_TAGS[medication.medicationStatus] ?? STATUS_TAGS.COMPLETED;
          return (
            <div
              key={medication.medicationId}
              className="flex items-center gap-3 border-t border-[#eef0ec] pt-2.5"
            >
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex flex-wrap items-center gap-1.5">
                  <b className="text-base break-keep">{medication.displayName}</b>
                  <Tag tone={status.tone}>{status.label}</Tag>
                </span>
                <span className="text-sm text-sub">
                  {[
                    MEDICATION_TYPE_LABELS[medication.medicationType],
                    medication.prescriptionName,
                    medication.doseText,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
                <span className="text-sm text-sub">
                  {formatYmdShort(medication.endedDate)} {status.verb}
                </span>
              </div>
              {medication.canRestart && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    router.push(`/meds/new/check?restartId=${medication.medicationId}&from=drawer`)
                  }
                >
                  다시 먹기
                </Button>
              )}
            </div>
          );
        })}
      {isOpen && (
        <p className="m-0 text-sm text-sub">지난 약의 복용 기록은 기록 탭에 그대로 남아요.</p>
      )}
    </Card>
  );
}
