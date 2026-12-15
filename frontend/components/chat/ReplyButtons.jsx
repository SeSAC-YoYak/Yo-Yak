// 목업 .qr: 답변 아래 둥근 버튼 줄 ([주제 바꾸기], [약 추가하기] 등). 높이 44px
export default function ReplyButtons({ children }) {
  return <div className="flex flex-wrap gap-1.5">{children}</div>;
}

export function ReplyButton({ type = "button", children, ...rest }) {
  return (
    <button
      type={type}
      className="min-h-11 rounded-full border-[1.5px] border-pri bg-white px-3.5 text-[15px] font-bold text-pri-d disabled:cursor-not-allowed disabled:opacity-50"
      {...rest}
    >
      {children}
    </button>
  );
}
