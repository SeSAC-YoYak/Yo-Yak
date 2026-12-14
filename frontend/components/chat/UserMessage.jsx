/* eslint-disable @next/next/no-img-element -- 올린 사진 미리보기(blob URL)라 next/image를 쓰지 않는다 */
import { ReplyButton } from "./ReplyButtons";
import ChatBubble from "./ChatBubble";

// 사용자 말풍선. 보내지 못하면(503·시간 초과) 오류 문구와 [다시 보내기]
export default function UserMessage({ message, isSending, onRetry, onRemove }) {
  const isFailed = message.sendState === "failed";

  return (
    <div className="flex flex-col items-end gap-1.5">
      <ChatBubble role="me" className={isFailed ? "opacity-70" : ""}>
        {message.imageUrl && (
          <img
            src={message.imageUrl}
            alt="첨부한 사진"
            className="max-h-40 w-40 rounded-[10px] object-cover"
          />
        )}
        <p className="m-0 whitespace-pre-line">{message.content}</p>
      </ChatBubble>
      {isFailed && (
        <div className="flex flex-col items-end gap-1.5" role="alert">
          <span className="text-[15px] font-bold text-danger-d">{message.errorMessage}</span>
          <div className="flex gap-1.5">
            {message.canRetry && (
              <ReplyButton onClick={() => onRetry(message.key)} disabled={isSending}>
                다시 보내기
              </ReplyButton>
            )}
            <ReplyButton onClick={() => onRemove(message.key)}>지우기</ReplyButton>
          </div>
        </div>
      )}
    </div>
  );
}
