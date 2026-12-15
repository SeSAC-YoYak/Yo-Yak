import Note from "@/components/common/Note";

const DEFAULT_SCOPE_NOTICE =
  "식약처 허가 정보와 DUR 정보 안에서만 답하고 출처를 보여드려요. 어느 주제에서든 위험 증상이면 119를 안내하고, 진단·처방 용량 질문은 답하지 않아요.";

// 답변 범위 안내(자세히는 헤더 [답변 범위] → SCR-077) + 개인정보 가림 안내 (정책정의서 4번 개인정보)
// scopeNotice: CHT-01 응답 문구(답변 범위·개인정보 가림)가 있으면 그것을 쓴다
export default function ChatNotice({ scopeNotice }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Note tone="gray" icon="shield">
        {scopeNotice || DEFAULT_SCOPE_NOTICE}
      </Note>
      {!scopeNotice && (
        <p className="m-0 text-[15px] text-sub">
          AI에 보낼 때 이름·주민번호·연락처·병원명은 가리고 보내요.
        </p>
      )}
    </div>
  );
}
