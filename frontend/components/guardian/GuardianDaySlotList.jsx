import Card, { CardRow } from "@/components/common/Card";
import CheckCircle from "@/components/common/CheckCircle";
import Tag from "@/components/common/Tag";
import { SLOT_LABELS, addMinutesIso, formatTime } from "@/lib/format";

// GDN-08 slots[].recordedVia → 기록 방법
const RECORDED_VIA_LABELS = {
  ALARM: "알림에서 '먹었어요'",
  TODAY: "오늘 화면에서 기록",
  CHAT: "상담에서 기록",
  CORRECTION: "지난 기록을 고쳤어요",
};

// 정책정의서 3번: 첫 알림 뒤 75분에 미복용 기록
const MISSED_OFFSET_MINUTES = 75;

// 화면 설계서 SCR-061 상태 태그: 복용 / 늦게 복용 / 못 먹음 / 체크 없음 / 알림 중 / 예정
// GDN-08 명세의 MISSED(체크 없음·미복용)는 '체크 없음', NOT_TAKEN(못 먹었어요)은 '못 먹음'으로 표시한다.
function describeSlot(slot) {
  const time = formatTime(slot.scheduledAt);
  switch (slot.status) {
    case "TAKEN":
      return {
        circle: "done",
        tag: { tone: "green", label: slot.takenAfterMissed ? "늦게 복용" : "복용" },
        note: [
          slot.takenAt ? `${formatTime(slot.takenAt)} 복용` : "복용",
          slot.takenAfterMissed
            ? "미복용으로 기록된 뒤에 드셨어요"
            : RECORDED_VIA_LABELS[slot.recordedVia],
        ]
          .filter(Boolean)
          .join(" · "),
      };
    case "NOT_TAKEN":
      return {
        circle: "missed",
        tag: { tone: "orange", label: "못 먹음" },
        note: "'못 먹었어요'로 기록했어요",
      };
    case "MISSED":
      return {
        circle: "missed",
        tag: { tone: "orange", label: "체크 없음" },
        note: `${time} 알림 → ${formatTime(addMinutesIso(slot.scheduledAt, MISSED_OFFSET_MINUTES))} 미복용으로 기록`,
      };
    case "REMINDING":
      return {
        circle: "pending",
        tag: { tone: "gray", label: "알림 중" },
        note: `${time}부터 알림 중`,
      };
    default:
      return { circle: "empty", tag: { tone: "gray", label: "예정" }, note: `${time} 알림 예정` };
  }
}

/**
 * SCR-061 회차 행 (GDN-08 slots): 알림 시각, 드실 약, 상태 태그, 복용 시각·기록 방법 또는 알림 경과
 */
export default function GuardianDaySlotList({ slots }) {
  return (
    <Card variant="list">
      {slots.map((slot) => {
        const { circle, tag, note } = describeSlot(slot);
        return (
          <CardRow key={`${slot.slotType}-${slot.scheduledAt}`} className="items-start">
            <CheckCircle state={circle} />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">
                  {SLOT_LABELS[slot.slotType] ?? ""} · {formatTime(slot.scheduledAt)}
                </span>
                <Tag tone={tag.tone} className="flex-none self-center">
                  {tag.label}
                </Tag>
              </div>
              <span className="text-[15px] text-ink2">{slot.medications.join(" · ")}</span>
              <span className="text-sm text-sub">{note}</span>
            </div>
          </CardRow>
        );
      })}
    </Card>
  );
}
