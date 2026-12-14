// 목업 .msg: 상담 말풍선. role: ai(왼쪽 흰 말풍선) / me(오른쪽 어두운 말풍선). isFull: 카드가 들어가는 넓은 답변
export default function ChatBubble({
  role = "ai",
  isFull = false,
  tone,
  className = "",
  children,
}) {
  const roleClasses =
    role === "me"
      ? "self-end rounded-br-[4px] bg-dark text-white"
      : `self-start rounded-bl-[4px] border bg-white ${
          tone === "danger" ? "border-danger-line" : "border-line"
        }`;

  return (
    <div
      className={`flex flex-col gap-2 rounded-2xl px-3.5 py-[11px] text-base leading-normal break-words ${
        isFull ? "w-full" : "max-w-[86%]"
      } ${roleClasses} ${className}`}
    >
      {children}
    </div>
  );
}
