"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Icon from "@/components/common/Icon";
import { useToast } from "@/components/common/Toast";
import { correctDose } from "@/lib/api/todayApi";
import { SLOT_LABELS, formatShortDate } from "@/lib/format";

// 고치면 같은 자리에 반대쪽 버튼이 나온다. 두 번 눌러 기록이 뒤집히지 않게 잠시 막는다
const CORRECT_LOCK_MS = 1000;

/**
 * 지난 미복용 카드 (SCR-020, DOS-01). 전날 기록까지 먹었어요 ↔ 못 먹었어요로 고친다.
 */
export default function PastMissedCard({ dose }) {
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [isLocked, setIsLocked] = useState(false);

  const correctMutation = useMutation({
    mutationFn: (result) => correctDose(dose.doseRecordId, result),
    onSuccess: (_, result) => {
      setIsLocked(true);
      setTimeout(() => setIsLocked(false), CORRECT_LOCK_MS);
      showToast(
        result === "TAKEN"
          ? "먹은 걸로 바꿨어요"
          : "못 먹은 걸로 기록했어요. 놓친 약을 다음 약과 한꺼번에 두 번 드시지는 마세요.",
      );
      queryClient.invalidateQueries({ queryKey: ["today"] });
    },
    onError: (error) => showToast(error.message),
  });

  const isDisabled = correctMutation.isPending || isLocked;
  const slotLabel = SLOT_LABELS[dose.slotType];

  if (dose.doseStatus !== "MISSED") {
    const isTaken = dose.doseStatus === "TAKEN";
    return (
      <div className="flex flex-col gap-2.5 rounded-2xl border border-line bg-white px-4 py-3.5">
        <div className="min-w-0">
          <b>
            {formatShortDate(dose.slotDate)} {slotLabel} 약을 {isTaken ? "먹은" : "못 먹은"} 걸로
            기록했어요
          </b>
          <p className="m-0 text-sm text-sub">{dose.displayName}</p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          fullWidth
          disabled={isDisabled}
          onClick={() => correctMutation.mutate(isTaken ? "NOT_TAKEN" : "TAKEN")}
        >
          {isTaken ? "못 먹었어요로 바꾸기" : "먹었어요로 바꾸기"}
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2.5 rounded-2xl border border-[#f2d9bc] bg-warn-s px-4 py-3.5">
      <div className="flex gap-2 text-warn">
        <Icon name="warn" className="mt-0.5" />
        <div className="min-w-0 flex-1">
          <b>
            {formatShortDate(dose.slotDate)} {slotLabel} 약을 체크하지 않았어요
          </b>
          <p className="m-0 text-sm text-sub">{dose.displayName}</p>
        </div>
      </div>
      <div className="flex gap-2">
        <Button
          variant="secondary"
          size="sm"
          className="flex-1"
          disabled={isDisabled}
          onClick={() => correctMutation.mutate("TAKEN")}
        >
          먹었어요
        </Button>
        <Button
          variant="secondary"
          size="sm"
          className="flex-1"
          disabled={isDisabled}
          onClick={() => correctMutation.mutate("NOT_TAKEN")}
        >
          못 먹었어요
        </Button>
      </div>
    </div>
  );
}
