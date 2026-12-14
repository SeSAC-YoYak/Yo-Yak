"use client";

import { useEffect, useRef } from "react";
import ScreenBody from "@/components/common/ScreenBody";
import Tag from "@/components/common/Tag";
import TextButton from "@/components/common/TextButton";
import { MESSAGES, getTopicLabel } from "@/lib/chat/chatConstants";
import AssistantMessage from "./AssistantMessage";
import ChatBubble from "./ChatBubble";
import ChatNotice from "./ChatNotice";
import UserMessage from "./UserMessage";

/**
 * 주제 안 대화: 고른 주제 + [주제 바꾸기], 인사, 메시지 목록, 답변 생성 중 표시.
 * chat: lib/chat/useChatSession 결과
 */
export default function ChatConversation({ chat }) {
  const { session, messages, hasMore, isLoadingMore, isSending, actionStates, now } = chat;
  const endRef = useRef(null);
  const topicLabel = getTopicLabel(session.topic);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [chat.scrollSignal]);

  return (
    <>
      <div className="flex flex-none items-center gap-2 border-b border-line px-5 py-1">
        <Tag tone="green">{topicLabel || "상담"}</Tag>
        <TextButton className="ml-auto" onClick={chat.goHome}>
          주제 바꾸기
        </TextButton>
      </div>
      <ScreenBody className="gap-2.5! pt-2.5!">
        {hasMore ? (
          <TextButton className="self-center" onClick={chat.loadMore} disabled={isLoadingMore}>
            {isLoadingMore ? "불러오는 중이에요" : "이전 대화 더 보기"}
          </TextButton>
        ) : (
          <>
            <ChatBubble>
              <p className="m-0 whitespace-pre-line">
                {session.greeting ||
                  `'${topicLabel}' 주제로 상담을 시작했어요. 궁금한 점을 아래 입력창에 적어 주세요.`}
              </p>
            </ChatBubble>
            <ChatNotice scopeNotice={session.scopeNotice} />
          </>
        )}

        {messages.map((message) =>
          message.role === "USER" ? (
            <UserMessage
              key={message.key}
              message={message}
              isSending={isSending}
              onRetry={chat.retryMessage}
              onRemove={chat.removeMessage}
            />
          ) : (
            <AssistantMessage
              key={message.key}
              message={message}
              topic={session.topic}
              actionState={
                message.actionCard?.actionId ? actionStates[message.actionCard.actionId] : null
              }
              now={now}
              onConfirmAction={chat.confirmAction}
              onRejectAction={chat.rejectAction}
              onGoHome={chat.goHome}
              onSwitchTopic={chat.startTopic}
            />
          ),
        )}

        {isSending && (
          <ChatBubble>
            <span role="status" className="flex items-center gap-2 text-sub">
              <span className="size-4 animate-spin rounded-full border-2 border-line2 border-t-pri" />
              {MESSAGES.loading}
            </span>
          </ChatBubble>
        )}
        <div ref={endRef} />
      </ScreenBody>
    </>
  );
}
