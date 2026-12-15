"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card, { CardRow } from "@/components/common/Card";
import { useToast } from "@/components/common/Toast";
import { recordAsNeededDose } from "@/lib/api/todayApi";

// '필요할 때만' 약: 알림 없이 먹은 것만 기록 (SCR-020, DOS-02 checkedVia=TODAY)
export default function AsNeededList({ medications }) {
  const queryClient = useQueryClient();
  const showToast = useToast();

  const recordMutation = useMutation({
    mutationFn: (medication) => recordAsNeededDose(medication.medicationId, "TODAY"),
    onSuccess: (_, medication) => {
      showToast(`${medication.displayName}을 기록했어요`);
      queryClient.invalidateQueries({ queryKey: ["today"] });
    },
    onError: (error) => showToast(error.message),
  });

  return (
    <>
      <h2 className="m-0 text-[15px] font-bold text-ink2">필요할 때만 먹는 약</h2>
      <Card variant="list">
        {medications.map((medication) => (
          <CardRow key={medication.medicationId}>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="font-bold">{medication.displayName}</span>
              <span className="text-sm text-sub">
                알림 없음 ·{" "}
                {medication.takenTodayCount
                  ? `오늘 ${medication.takenTodayCount}번 기록`
                  : "오늘 기록 없음"}
              </span>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={recordMutation.isPending}
              onClick={() => recordMutation.mutate(medication)}
            >
              먹었어요
            </Button>
          </CardRow>
        ))}
      </Card>
    </>
  );
}
