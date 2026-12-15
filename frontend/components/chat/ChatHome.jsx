import ScreenBody from "@/components/common/ScreenBody";
import ChatBubble from "./ChatBubble";
import ChatNotice from "./ChatNotice";
import ChatTopicList from "./ChatTopicList";

/**
 * 상담 홈: 인사 메시지, 질문 주제 버튼, 답변 범위·개인정보 가림 안내.
 * "드시는 약 N개" 인사는 CHT-01 greeting으로 오므로, 주제를 고르기 전에는 개수 없이 인사한다.
 */
export default function ChatHome({ name, startingTopic, onSelectTopic }) {
  return (
    <ScreenBody className="gap-2.5! pt-2.5!">
      <ChatBubble>
        <p className="m-0">
          {name ? `${name} 님, ` : ""}드시는 약과 건강 정보를 알고 있어요. 먼저 주제를 골라 주세요.
          고른 주제 안에서는 편하게 직접 물어보셔도 돼요.
        </p>
      </ChatBubble>
      <h2 className="m-0 mt-1.5 text-base font-bold text-ink2">질문 주제</h2>
      <ChatTopicList startingTopic={startingTopic} onSelect={onSelectTopic} />
      <div className="mt-1.5">
        <ChatNotice />
      </div>
    </ScreenBody>
  );
}
