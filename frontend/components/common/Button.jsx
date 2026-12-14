// 목업 .btn 계열. 높이는 md 52px / sm 44px (NFR-016: 버튼 44px 이상).
const VARIANT_CLASSES = {
  primary: "bg-pri text-white",
  secondary: "bg-white text-ink border-[1.5px] border-line2",
  dark: "bg-dark text-white",
  white: "bg-white text-ink",
  outline: "bg-transparent text-white border-[1.5px] border-white/45",
  danger: "bg-danger text-white",
  dangerOutline: "bg-white text-danger-d border-[1.5px] border-danger-line",
};

const SIZE_CLASSES = {
  md: "min-h-[52px] rounded-[14px] px-4 text-base",
  sm: "min-h-11 rounded-[11px] px-3 text-[15px]",
};

export default function Button({
  variant = "primary",
  size = "md",
  fullWidth = false,
  type = "button",
  className = "",
  children,
  ...rest
}) {
  const classes = [
    "inline-flex items-center justify-center gap-1.5 text-center font-bold",
    "disabled:cursor-not-allowed disabled:border-transparent disabled:bg-disabled disabled:text-disabled-ink",
    VARIANT_CLASSES[variant] ?? VARIANT_CLASSES.primary,
    SIZE_CLASSES[size] ?? SIZE_CLASSES.md,
    fullWidth ? "w-full" : "",
    className,
  ].join(" ");

  return (
    <button type={type} className={classes} {...rest}>
      {children}
    </button>
  );
}
