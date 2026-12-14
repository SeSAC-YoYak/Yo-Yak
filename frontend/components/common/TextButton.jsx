// 목업 .lk: 밑줄 글자 버튼 ([보기], [건너뛰기] 등). 높이 44px
export default function TextButton({ type = "button", className = "", children, ...rest }) {
  return (
    <button
      type={type}
      className={`min-h-11 px-1.5 text-sm text-sub underline underline-offset-2 ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}
