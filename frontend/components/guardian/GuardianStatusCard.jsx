import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import { SLOT_LABELS, formatTime } from "@/lib/format";

const WARN_STATUSES = ["UNCHECKED_30M", "MISSED"];

function buildHeadline({ status, slotType, scheduledAt }, patientName) {
  const slotLabel = SLOT_LABELS[slotType] ?? "";
  switch (status) {
    case "MISSED":
      return `${patientName} 님이 ${slotLabel} 약을 못 드셨어요`;
    case "UNCHECKED_30M":
      return `${patientName} 님이 ${slotLabel} 약을 30분째 안 드셨어요`;
    case "CHECKING":
      return `${slotLabel} 약 확인 중`;
    case "NEXT_ALARM":
      return `다음 알림 · ${slotLabel} ${scheduledAt ? formatTime(scheduledAt) : ""}`.trim();
    case "TAKEN":
      return `${patientName} 님이 ${slotLabel} 약을 드셨어요`;
    default:
      return "오늘 남은 약 알림이 없어요";
  }
}

/**
 * SCR-060 상태 카드 (GDN-06 statusCard)
 * 다음 알림 / 확인 중 / 30분 미확인 경고 / 미복용 경고 / 드셨어요.
 * 경고 카드에는 [전화하기][알림 한 번 더]. 휴대폰 번호가 없으면 [전화하기] 대신 안내 문구.
 */
export default function GuardianStatusCard({
  statusCard,
  patient,
  isNudgePending,
  hasNudged,
  onNudge,
}) {
  const isWarn = WARN_STATUSES.includes(statusCard.status);
  const headline = buildHeadline(statusCard, patient.name);
  const unchecked = statusCard.uncheckedMedications ?? [];
  // 알림 한 번 더를 이 화면에서 보냈거나, 서버에 마지막으로 보낸 기록이 있으면 대기 안내
  const isWaitingReply = isWarn && (hasNudged || Boolean(statusCard.lastNudgedAt));

  return (
    <Card className={isWarn ? "border-[1.5px] border-[#d9a066] bg-[#fffbf6]" : ""}>
      {isWarn && statusCard.scheduledAt && (
        <span className="text-sm text-sub">{formatTime(statusCard.scheduledAt)} 알림</span>
      )}
      <b className={`text-lg leading-snug ${statusCard.status === "TAKEN" ? "text-pri-d" : ""}`}>
        {headline}
      </b>
      {statusCard.message && <span className="text-[15px] text-sub">{statusCard.message}</span>}
      {isWarn && unchecked.length > 0 && (
        <span className="text-[15px] text-ink2">안 드신 약: {unchecked.join(" · ")}</span>
      )}

      {isWarn && (
        <div className="flex gap-2">
          {patient.phone ? (
            <a
              href={`tel:${patient.phone.replaceAll("-", "")}`}
              className="inline-flex min-h-11 flex-1 items-center justify-center gap-1.5 rounded-[11px] bg-dark px-3 text-[15px] font-bold text-white"
            >
              <Icon name="phone" />
              전화하기
            </a>
          ) : (
            <span className="flex flex-1 items-center text-sm text-sub">
              휴대폰 번호가 등록되지 않았어요
            </span>
          )}
          {statusCard.canNudge && (
            <Button
              variant="secondary"
              size="sm"
              className="flex-1"
              disabled={isNudgePending}
              onClick={onNudge}
            >
              <Icon name="bell" />
              {isNudgePending ? "보내는 중이에요" : "알림 한 번 더"}
            </Button>
          )}
        </div>
      )}

      {isWaitingReply && (
        <Note tone="green" icon="check">
          {patient.name} 님께 알림을 보냈어요 · 답을 기다리는 중
        </Note>
      )}
    </Card>
  );
}
