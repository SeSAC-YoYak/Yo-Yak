"use client";

import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import TextButton from "@/components/common/TextButton";
import ChatComposer from "@/components/chat/ChatComposer";
import ChatConversation from "@/components/chat/ChatConversation";
import ChatHome from "@/components/chat/ChatHome";
import { useMe } from "@/hooks/useMe";
import { getTopicLabel } from "@/lib/chat/chatConstants";
import { useChatSession } from "@/lib/chat/useChatSession";

/**
 * SCR-030 상담
 * 질문 주제(CHT-01) → 주제 안에서 입력·사진 첨부(CHT-02), 다시 들어오면 이전 대화(CHT-03),
 * 확인 카드 [확인](CHT-04) / [아니야](CHT-05). 입력창은 주제를 고르기 전에는 꺼져 있다.
 */
export default function ChatPage() {
  const router = useRouter();
  const meQuery = useMe();
  const chat = useChatSession();
  const isInSession = chat.phase === "session";

  return (
    <>
      <ScreenHeader
        title="약 상담"
        isLargeTitle
        right={<TextButton onClick={() => router.push("/settings/scope")}>답변 범위</TextButton>}
      />

      {chat.phase === "restoring" && (
        <ScreenBody>
          <LoadingState message="이전 상담을 불러오는 중이에요" />
        </ScreenBody>
      )}

      {chat.phase === "restoreError" && (
        <ScreenBody>
          <ErrorState onRetry={chat.retryRestore} />
          <Button variant="secondary" fullWidth onClick={chat.goHome}>
            새 상담 시작하기
          </Button>
        </ScreenBody>
      )}

      {chat.phase === "home" && (
        <ChatHome
          name={meQuery.data?.name}
          startingTopic={chat.startingTopic}
          onSelectTopic={chat.startTopic}
        />
      )}

      {isInSession && chat.session && <ChatConversation chat={chat} />}

      <ChatComposer
        isEnabled={isInSession}
        isSending={chat.isSending}
        placeholder={
          isInSession
            ? `'${getTopicLabel(chat.session?.topic)}' 안에서 물어보세요`
            : "주제를 먼저 골라 주세요"
        }
        onSend={chat.sendMessage}
      />
    </>
  );
}
