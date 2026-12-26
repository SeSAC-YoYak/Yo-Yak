"use client";

import { useRouter } from "next/navigation";
import { CARD_TYPES, MESSAGES, RESPONSE_TYPES, getTopicLabel } from "@/lib/chat/chatConstants";
import ActionCard from "./ActionCard";
import ChatBubble from "./ChatBubble";
import CheckResultRows from "./CheckResultRows";
import EmergencyMessage from "./EmergencyMessage";
import ReplyButtons, { ReplyButton } from "./ReplyButtons";
import SourceTags from "./SourceTags";
import WarningList from "./WarningList";

/**
 * 상담 답변 한 개. responseType별로 (CHT-02)
 * ANSWER: 답변 + 확인 결과 카드 + 출처 / NO_EVIDENCE: "확인된 정보가 없어요" / REFUSAL: 거절 안내
 * EMERGENCY: 119 안내 카드 / OFF_TOPIC: [주제 바꾸기] / ACTION_CARD: 확인 카드
 */
export default function AssistantMessage({
  message,
  topic,
  actionState,
  now,
  onConfirmAction,
  onRejectAction,
  onGoHome,
  onSwitchTopic,
}) {
  const router = useRouter();
  const cards = message.cards ?? [];
  const hasCard = (cardType) => cards.some((card) => card.cardType === cardType);

  if (message.responseType === RESPONSE_TYPES.EMERGENCY || hasCard(CARD_TYPES.EMERGENCY)) {
    return <EmergencyMessage content={message.content} />;
  }

  const checkResultCards = cards.filter((card) => card.cardType === CARD_TYPES.CHECK_RESULT);
  const warnings = checkResultCards.flatMap((card) => card.warnings ?? []);
  const rowCards = checkResultCards.filter((card) => card.rows?.length > 0);
  const topicSwitchCard = cards.find((card) => card.cardType === CARD_TYPES.TOPIC_SWITCH);
  const isOffTopic = message.responseType === RESPONSE_TYPES.OFF_TOPIC || Boolean(topicSwitchCard);
  // CHT-06: AI 서버가 맞는 주제(topic)를 카드에 담아 준다. 없으면 [주제 바꾸기]만 보여준다
  const suggestedTopic =
    topicSwitchCard?.topic &&
    topicSwitchCard.topic !== topic &&
    getTopicLabel(topicSwitchCard.topic)
      ? topicSwitchCard.topic
      : null;
  const hasAddMedication = hasCard(CARD_TYPES.ADD_MEDICATION);
  const content =
    message.responseType === RESPONSE_TYPES.NO_EVIDENCE && !message.content
      ? MESSAGES.noEvidence
      : message.content;
  const isFull = warnings.length > 0 || rowCards.length > 0 || Boolean(message.actionCard);
  // 증상 문의는 성분명만 안내하고 제품명은 들지 않는다 (정책정의서 4번, 12/11)
  const hideProductNames = topic === "SYMPTOM";

  return (
    <ChatBubble isFull={isFull}>
      {content && <p className="m-0 whitespace-pre-line">{content}</p>}
      <WarningList warnings={warnings} />
      {rowCards.map((card, index) => (
        <CheckResultRows key={`${card.title}-${index}`} title={card.title} rows={card.rows} />
      ))}
      {message.actionCard && (
        <ActionCard
          message={message}
          state={actionState}
          now={now}
          onConfirm={onConfirmAction}
          onReject={onRejectAction}
        />
      )}
      <SourceTags sources={message.sources} hideProductNames={hideProductNames} />
      {(isOffTopic || hasAddMedication) && (
        <ReplyButtons>
          {hasAddMedication && (
            <ReplyButton onClick={() => router.push("/meds/new")}>약 추가하기</ReplyButton>
          )}
          {isOffTopic &&
            (suggestedTopic ? (
              <ReplyButton onClick={() => onSwitchTopic(suggestedTopic)}>
                &apos;{getTopicLabel(suggestedTopic)}&apos; 주제로 바꾸기
              </ReplyButton>
            ) : (
              <ReplyButton onClick={onGoHome}>주제 바꾸기</ReplyButton>
            ))}
        </ReplyButtons>
      )}
    </ChatBubble>
  );
}
