"use client";

import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Icon from "@/components/common/Icon";
import ProgressBar from "@/components/common/ProgressBar";
import { useToast } from "@/components/common/Toast";
import MedicationTags from "@/components/drawer/MedicationTags";
import { recordAsNeededDose } from "@/lib/api/todayApi";
import { formatYmdShort, getElapsedRatio } from "@/lib/meds/medsFormat";

/**
 * 약 서랍의 약 한 줄 (DRW-01 카드). 누르면 약 상세(SCR-041).
 * '필요할 때만' 약은 [먹었어요] → DOS-02 (checkedVia=DRAWER)
 */
export default function MedicationRow({ medication, hasProgress = false }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();

  const recordMutation = useMutation({
    mutationFn: () => recordAsNeededDose(medication.medicationId, "DRAWER"),
    onSuccess: (data) => {
      showToast(
        `${medication.displayName}을(를) 기록했어요${
          data?.takenTodayCount ? ` · 오늘 ${data.takenTodayCount}번` : ""
        }`,
      );
      queryClient.invalidateQueries({ queryKey: ["today"] });
      queryClient.invalidateQueries({ queryKey: ["drawer"] });
    },
    onError: (error) => showToast(error.message),
  });

  const ratio = hasProgress
    ? getElapsedRatio(medication.remainingDays, medication.totalDays)
    : null;
  const subText = [
    medication.doseText,
    medication.isAsNeeded ? "알림 없음" : null,
    medication.endDate ? `${formatYmdShort(medication.endDate)}까지` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const handleOpen = () => router.push(`/drawer/detail?id=${medication.medicationId}`);

  return (
    <div className="flex w-full items-center gap-3 border-b border-[#eef0ec] py-3 last:border-b-0">
      <button
        type="button"
        onClick={handleOpen}
        className="flex min-h-11 min-w-0 flex-1 items-center gap-3 text-left"
      >
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="flex flex-wrap items-center gap-1.5">
            <b className="text-base break-keep">{medication.displayName}</b>
            <MedicationTags
              remainingDays={hasProgress ? medication.remainingDays : null}
              isRegisteredByGuardian={medication.isRegisteredByGuardian}
              warningTypes={medication.warningTypes}
            />
          </span>
          {subText && <span className="text-sm text-sub">{subText}</span>}
          {ratio !== null && (
            <ProgressBar
              value={Math.round(ratio * 100)}
              max={100}
              label={`${medication.displayName} 지난 기간`}
            />
          )}
        </span>
        {!medication.isAsNeeded && <Icon name="chev" className="flex-none text-sub" />}
      </button>
      {medication.isAsNeeded && (
        <Button
          variant="secondary"
          size="sm"
          disabled={recordMutation.isPending}
          onClick={() => recordMutation.mutate()}
        >
          먹었어요
        </Button>
      )}
    </div>
  );
}
