// 목업 .tag: 상태·분류 표시 (복용, 확인 필요, 병용금기 등)
// tone: gray(기본), green, orange, red, blue, dark
const TONE_CLASSES = {
  gray: "bg-muted text-ink2",
  green: "bg-pri-s text-pri-d",
  orange: "bg-warn-s text-warn",
  red: "bg-danger-s text-danger-d",
  blue: "bg-info-s text-info",
  dark: "bg-dark text-white",
};

export default function Tag({ tone = "gray", className = "", children }) {
  return (
    <span
      className={`inline-flex items-center gap-0.5 self-start rounded-full px-2 py-0.5 text-xs font-bold whitespace-nowrap ${
        TONE_CLASSES[tone] ?? TONE_CLASSES.gray
      } ${className}`}
    >
      {children}
    </span>
  );
}
