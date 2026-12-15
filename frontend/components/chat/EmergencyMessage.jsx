import Icon from "@/components/common/Icon";
import { MESSAGES } from "@/lib/chat/chatConstants";
import ChatBubble from "./ChatBubble";

// 119 안내 카드: 위험 증상이면 약 정보 없이 119 전화 버튼만 (정책정의서 4번, 화면 설계서 4번)
export default function EmergencyMessage({ content }) {
  return (
    <ChatBubble isFull tone="danger">
      <b className="text-lg text-danger-d" role="alert">
        {MESSAGES.emergency}
      </b>
      {content && <p className="m-0 whitespace-pre-line">{content}</p>}
      <a
        href="tel:119"
        className="inline-flex min-h-[52px] w-full items-center justify-center gap-1.5 rounded-[14px] bg-danger px-4 font-bold text-white"
      >
        <Icon name="phone" />
        119 전화하기
      </a>
    </ChatBubble>
  );
}
