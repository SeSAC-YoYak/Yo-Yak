import Icon from "@/components/common/Icon";
import { CHAT_TOPICS } from "@/lib/chat/chatConstants";

// 목업 .faq.topics: 질문 주제 버튼 6개 (CHT-01)
export default function ChatTopicList({ startingTopic, onSelect }) {
  return (
    <div className="flex flex-col gap-2" role="group" aria-label="질문 주제">
      {CHAT_TOPICS.map(({ topic, label }) => {
        const isStarting = startingTopic === topic;
        return (
          <button
            key={topic}
            type="button"
            onClick={() => onSelect(topic)}
            disabled={Boolean(startingTopic)}
            aria-busy={isStarting}
            className="inline-flex min-h-[52px] w-full items-center gap-2 rounded-2xl border-[1.5px] border-[#c9ddd2] bg-white px-3.5 py-[9px] text-left text-base leading-snug font-bold text-pri-d hover:bg-pri-s disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Icon name="chat" size={18} />
            <span className="flex-1">{label}</span>
            {isStarting ? (
              <span className="size-5 animate-spin rounded-full border-2 border-line2 border-t-pri" />
            ) : (
              <Icon name="chev" size={18} />
            )}
          </button>
        );
      })}
    </div>
  );
}
