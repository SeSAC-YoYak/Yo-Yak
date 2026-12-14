import Icon from "@/components/common/Icon";

/**
 * 목업 .ck: 확인 결과 한 줄 (등록 전 확인, 약 서랍 경고 요약, 약 상세)
 * tone: red(병용금기·같은 성분) / orange(주의) / green(해당 없음) / gray(확인하지 않음·정보 없음)
 */
const TONE_CLASSES = {
  red: "bg-danger-s text-danger-d",
  orange: "bg-warn-s text-warn",
  green: "border border-line bg-white text-ink2",
  gray: "bg-muted text-ink2",
};

const TONE_ICONS = { red: "warn", orange: "warn", green: "check", gray: "info" };

export default function CheckNote({ tone = "green", title, children, footer }) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-[14px] px-3.5 py-3 text-[15px] leading-normal ${
        TONE_CLASSES[tone] ?? TONE_CLASSES.green
      }`}
    >
      <Icon name={TONE_ICONS[tone] ?? "info"} className="mt-0.5 flex-none" />
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        {title && <b className="text-base">{title}</b>}
        {children && <span>{children}</span>}
        {footer}
      </div>
    </div>
  );
}
