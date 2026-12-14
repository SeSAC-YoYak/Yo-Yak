"use client";

import { useRouter } from "next/navigation";
import Card, { CardRow } from "@/components/common/Card";
import CheckCircle from "@/components/common/CheckCircle";
import Icon from "@/components/common/Icon";
import { describeSlotItems, getSlotState } from "@/lib/doseGrouping";
import { SLOT_LABELS, formatTime } from "@/lib/format";

const STATE_TEXT = { done: "모두 복용", missed: "미복용", pending: "알림 중", empty: "" };

// 오늘 일정: 시간대별 한 줄, 누르면 복용 체크리스트 (SCR-020 → SCR-022)
export default function TodaySchedule({ slots }) {
  const router = useRouter();

  return (
    <Card variant="list">
      {slots.map((slot) => {
        const state = getSlotState(slot.items);
        const { medicineText, supplementText } = describeSlotItems(slot.items);
        return (
          <CardRow
            key={slot.slotId}
            className="min-h-[68px]"
            onClick={() => router.push(`/today/check?slotId=${slot.slotId}`)}
          >
            <CheckCircle state={state} size="lg" />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-[17px] font-bold">
                {SLOT_LABELS[slot.slotType]} · {formatTime(slot.scheduledAt)}
              </span>
              {medicineText && (
                <span className="text-sm text-sub">
                  {medicineText}
                  {STATE_TEXT[state] && ` — ${STATE_TEXT[state]}`}
                </span>
              )}
              {supplementText && <span className="text-sm text-sub">{supplementText}</span>}
            </div>
            <Icon name="chev" />
          </CardRow>
        );
      })}
    </Card>
  );
}
