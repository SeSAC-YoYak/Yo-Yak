import Button from "./Button";
import Card from "./Card";
import Icon from "./Icon";
import { GENERIC_ERROR_MESSAGE } from "@/lib/api/client";

// 코드 컨벤션 5.2, 화면 설계서 4번: 모든 화면에 로딩 / 데이터 없음 / 요청 실패 상태를 둔다.
// 보호자 화면 등은 접근 거부 상태(AccessDeniedState)도 둔다.

export function LoadingState({ message = "불러오는 중이에요" }) {
  return (
    <div role="status" className="flex flex-col items-center gap-3 py-12 text-sub">
      <span className="size-8 animate-spin rounded-full border-[3px] border-line2 border-t-pri" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ icon = "pill", title, description, action }) {
  return (
    <Card className="items-center px-4 py-[26px] text-center">
      <span className="grid size-[52px] place-items-center rounded-full bg-pri-s text-pri-d">
        <Icon name={icon} size={24} />
      </span>
      <b className="text-lg">{title}</b>
      {description && <p className="m-0 text-sub">{description}</p>}
      {action}
    </Card>
  );
}

export function ErrorState({ message = GENERIC_ERROR_MESSAGE, onRetry }) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center gap-3 rounded-2xl bg-danger-s px-4 py-6 text-center text-danger-d"
    >
      <Icon name="warn" size={28} />
      <p className="m-0 font-bold">{message}</p>
      {onRetry && (
        <Button variant="dangerOutline" size="sm" onClick={onRetry}>
          다시 시도
        </Button>
      )}
    </div>
  );
}

/**
 * TanStack Query 결과를 받아 세 상태를 한 번에 처리한다.
 * 예: <QueryState query={todayQuery} isEmpty={(d) => d.slots.length === 0} empty={<EmptyState ... />}>
 *       {(data) => <TodayView data={data} />}
 *     </QueryState>
 */
export function QueryState({ query, isEmpty, empty, loadingMessage, children }) {
  if (query.isPending) {
    return <LoadingState message={loadingMessage} />;
  }
  if (query.isError) {
    return <ErrorState message={query.error?.message} onRetry={() => query.refetch()} />;
  }
  if (isEmpty?.(query.data)) {
    return empty ?? <EmptyState title="아직 내용이 없어요" />;
  }
  return children(query.data);
}

/**
 * 접근 거부 (화면 설계서 4번)
 * reason="guardian": 연결 안 된 보호자 → "접근 권한이 없습니다"
 * reason="token": 기기 토큰 없음·불일치 → "처음부터 다시 시작해 주세요"
 */
const ACCESS_DENIED_MESSAGES = {
  guardian: "접근 권한이 없습니다",
  token: "처음부터 다시 시작해 주세요",
};

export function AccessDeniedState({ reason = "guardian", description, action }) {
  return (
    <Card>
      <b className="text-[17px]">
        {ACCESS_DENIED_MESSAGES[reason] ?? ACCESS_DENIED_MESSAGES.guardian}
      </b>
      {description && <p className="m-0 text-sub">{description}</p>}
      {action}
    </Card>
  );
}
