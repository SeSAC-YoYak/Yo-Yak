import Icon from "@/components/common/Icon";

/**
 * 약 상세(SCR-041) 음주 주의·함께 먹는 약 한 칸.
 * 흰 카드 + 왼쪽 상태 강조선. 제목·아이콘만 상태 색을 쓰고 본문은 기본 글자색으로 둔다.
 * tone: gray(확인하지 못함·정보 없음) / orange(음주 주의) / red(병용금기·같은 성분)
 * 초록·체크 표시는 '괜찮다'로 읽힐 수 있어 쓰지 않는다 (#170).
 */
const TONES = {
  gray: { bar: "before:bg-sub", title: "text-ink2", icon: "info", iconColor: "text-sub" },
  orange: { bar: "before:bg-[#c77a2e]", title: "text-warn", icon: "warn" },
  red: { bar: "before:bg-danger", title: "text-danger-d", icon: "warn" },
};

export default function DetailCheckNote({ tone = "gray", title, children, footer }) {
  const style = TONES[tone] ?? TONES.gray;
  return (
    <div
      className={`relative flex flex-col gap-1 overflow-hidden rounded-2xl border border-line bg-white py-3 pr-4 pl-5 before:absolute before:inset-y-0 before:left-0 before:w-1 ${style.bar}`}
    >
      <b className={`flex items-start gap-1.5 text-base break-keep ${style.title}`}>
        <Icon name={style.icon} className={`mt-0.5 ${style.iconColor ?? ""}`} />
        <span className="min-w-0">{title}</span>
      </b>
      {children && <p className="m-0 text-base leading-normal text-ink">{children}</p>}
      {footer}
    </div>
  );
}
