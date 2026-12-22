import Card, { CardRow } from "@/components/common/Card";
import CheckCircle from "@/components/common/CheckCircle";
import Tag from "@/components/common/Tag";
import { SLOT_LABELS, addMinutesIso, formatTime } from "@/lib/format";

// REC-02 items[].checkedVia → 기록 방법
const CHECKED_VIA_LABELS = {
  CHECKLIST: "체크리스트에서 기록",
  PAST_CARD: "지난 미복용 카드에서 기록",
  CHAT: "상담에서 기록",
  DRAWER: "약 서랍에서 기록",
  TODAY: "오늘 화면에서 기록",
};

// 정책정의서 3번: 첫 알림 뒤 75분(마지막 알림 + 15분)에 미복용 기록
const MISSED_OFFSET_MINUTES = 75;

const isMissedStatus = (status) => status === "MISSED" || status === "NOT_TAKEN";

function summarizeSlot(slot) {
  const statuses = slot.items.map((item) => item.doseStatus);
  const takenCount = statuses.filter((status) => status === "TAKEN").length;
  if (statuses.length > 0 && takenCount === statuses.length) {
    return { circle: "done", tag: { tone: "green", label: "복용" } };
  }
  if (statuses.some(isMissedStatus)) {
    return {
      circle: "missed",
      tag:
        takenCount > 0
          ? { tone: "orange", label: "일부 놓침" }
          : { tone: "orange", label: "못 먹음" },
    };
  }
  if (statuses.includes("REMINDING")) {
    return { circle: "pending", tag: { tone: "gray", label: "알림 중" } };
  }
  return { circle: "empty", tag: { tone: "gray", label: "예정" } };
}

function describeItem(item) {
  if (item.doseStatus === "TAKEN") {
    return [
      item.takenAt ? `${formatTime(item.takenAt)} 복용` : "복용",
      CHECKED_VIA_LABELS[item.checkedVia],
    ]
      .filter(Boolean)
      .join(" · ");
  }
  if (item.doseStatus === "NOT_TAKEN") return "'못 먹었어요'로 기록";
  if (item.doseStatus === "MISSED") return "미복용";
  if (item.doseStatus === "REMINDING") return "알림 중";
  return "예정";
}

// 알림 경과: "19:00 알림 → 다시 알림 3번 → 20:15 미복용"
function describeAlarmProgress(slot) {
  const parts = [`${formatTime(slot.scheduledAt)} 알림`];
  if (slot.maxAlarmStep > 1) {
    parts.push(`다시 알림 ${slot.maxAlarmStep - 1}번`);
  }
  if (slot.items.some((item) => item.doseStatus === "MISSED")) {
    parts.push(`${formatTime(addMinutesIso(slot.scheduledAt, MISSED_OFFSET_MINUTES))} 미복용`);
  }
  return parts.join(" → ");
}

/**
 * SCR-051 시간대별 약 복용 (REC-02 slots)
 * 식사 여부·상담 내역·보호자 알림 기록은 보여주지 않는다.
 */
export function DaySlotList({ slots }) {
  return (
    <Card variant="list">
      {slots.map((slot) => {
        const { circle, tag } = summarizeSlot(slot);
        return (
          <CardRow key={`${slot.slotType}-${slot.scheduledAt}`} className="items-start">
            <CheckCircle state={circle} />
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">
                  {SLOT_LABELS[slot.slotType] ?? ""} · 약 {slot.medicationCount}개
                </span>
                <Tag tone={tag.tone} className="flex-none self-center">
                  {tag.label}
                </Tag>
              </div>
              <ul className="m-0 flex list-none flex-col gap-0.5 p-0 text-[15px]">
                {slot.items.map((item, index) => (
                  <li key={`${item.displayName}-${index}`} className="flex flex-wrap gap-x-1.5">
                    <span className="text-ink2">{item.displayName}</span>
                    <span className={isMissedStatus(item.doseStatus) ? "text-warn" : "text-sub"}>
                      {describeItem(item)}
                    </span>
                  </li>
                ))}
              </ul>
              <span className="text-sm text-sub">{describeAlarmProgress(slot)}</span>
            </div>
          </CardRow>
        );
      })}
    </Card>
  );
}

// 영양제 한 줄의 태그·설명. 하루 2번 중 1번만 먹은 날은 "1/2 복용" (REC-02 takenCount/plannedCount)
function summarizeSupplement(supplement) {
  const { doseStatus, takenAt, takenCount = 0, plannedCount = 1 } = supplement;
  const takenTime = takenAt ? `${formatTime(takenAt)} 복용` : null;
  if (doseStatus === "TAKEN") {
    return { tone: "green", label: "복용", detail: takenTime };
  }
  const isScheduled = ["SCHEDULED", "REMINDING"].includes(doseStatus);
  if (takenCount > 0) {
    return {
      tone: isScheduled ? "gray" : "orange",
      label: `${takenCount}/${plannedCount} 복용`,
      detail: [takenTime, `하루 ${plannedCount}번 중 ${takenCount}번`].filter(Boolean).join(" · "),
    };
  }
  // 목업처럼 안 먹은 것은 '건너뜀'
  return { tone: "gray", label: isScheduled ? "예정" : "건너뜀", detail: null };
}

// SCR-051 영양제 복용 (REC-02 supplements)
export function DaySupplementList({ supplements }) {
  return (
    <Card variant="list">
      <CardRow>
        <span className="text-[15px] font-bold text-ink2">영양제</span>
      </CardRow>
      {supplements.map((supplement, index) => {
        const { tone, label, detail } = summarizeSupplement(supplement);
        return (
          <CardRow key={`${supplement.displayName}-${index}`}>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span>{supplement.displayName}</span>
              {detail && <span className="text-sm text-sub">{detail}</span>}
            </div>
            <Tag tone={tone} className="flex-none self-center">
              {label}
            </Tag>
          </CardRow>
        );
      })}
    </Card>
  );
}
