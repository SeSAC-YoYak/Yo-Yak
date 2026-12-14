"use client";

import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Note from "@/components/common/Note";
import { useToast } from "@/components/common/Toast";
import { formatYmdShort } from "@/lib/care/careDate";

/**
 * SCR-072 내 초대 코드 (GDN-01). 크게 보여주고 [복사], [새 코드 만들기](GDN-02, Should)
 * canShareWithGuardian이 false면 보호자 공유 동의가 없어 연결할 수 없다는 안내 (GDN-01).
 */
export default function InviteCodeCard({ invite, isCreating, onRequestCreate }) {
  const showToast = useToast();

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(invite.code);
      showToast("코드를 복사했어요");
    } catch {
      showToast("복사하지 못했어요. 코드를 보고 직접 알려 주세요");
    }
  };

  return (
    <Card>
      <span className="text-sm text-sub">내 초대 코드</span>
      {invite.code ? (
        <div className="flex items-center justify-between gap-3">
          <b
            className="text-[22px] tracking-[2px]"
            aria-label={`초대 코드 ${invite.code.split("").join(" ")}`}
          >
            {invite.code}
          </b>
          <Button variant="secondary" size="sm" onClick={handleCopy}>
            복사
          </Button>
        </div>
      ) : (
        <b>아직 초대 코드가 없어요</b>
      )}
      {invite.code && (
        <span className="text-[15px] text-sub">
          이 코드를 보호자에게 알려주세요.
          {invite.expiresAt
            ? ` ${formatYmdShort(invite.expiresAt.slice(0, 10))}까지 쓸 수 있어요.`
            : ""}
        </span>
      )}
      {!invite.canShareWithGuardian && (
        <Note tone="orange" icon="warn">
          보호자 공유에 동의해야 연결할 수 있어요.
        </Note>
      )}
      <Button variant="secondary" size="sm" disabled={isCreating} onClick={onRequestCreate}>
        {isCreating ? "만드는 중이에요" : "새 코드 만들기"}
      </Button>
    </Card>
  );
}
