import Icon from "./Icon";

// 목업 .note: 안내 상자. tone: green(안내), orange(주의), red(위험), gray(일반), blue(정보)
const TONE_CLASSES = {
  green: "bg-pri-s text-pri-d",
  orange: "bg-warn-s text-warn",
  red: "bg-danger-s text-danger-d",
  gray: "bg-muted text-ink2",
  blue: "bg-info-s text-info",
};

export default function Note({ tone = "gray", icon, title, children }) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-[14px] px-3.5 py-3 text-[15px] leading-normal ${
        TONE_CLASSES[tone] ?? TONE_CLASSES.gray
      }`}
    >
      {icon && <Icon name={icon} className="mt-0.5" />}
      <div className="min-w-0">
        {title && <b className="mb-0.5 block text-base">{title}</b>}
        {children}
      </div>
    </div>
  );
}
