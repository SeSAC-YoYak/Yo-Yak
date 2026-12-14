// 목업 .card(기본), .card.t(목록용, 줄 사이 구분선), .dkc(어두운 강조 카드)
const VARIANT_CLASSES = {
  default: "flex flex-col gap-2.5 rounded-2xl border border-line bg-white px-4 py-3.5",
  list: "flex flex-col rounded-2xl border border-line bg-white px-4 py-1",
  dark: "flex flex-col gap-2.5 rounded-[18px] bg-dark p-4 text-white",
};

export default function Card({ variant = "default", as: Tag = "div", className = "", children }) {
  return (
    <Tag className={`${VARIANT_CLASSES[variant] ?? VARIANT_CLASSES.default} ${className}`}>
      {children}
    </Tag>
  );
}

// Card variant="list" 안에 넣는 한 줄 (목업 .row)
export function CardRow({ onClick, className = "", children }) {
  const classes = `flex w-full items-center gap-3 border-b border-[#eef0ec] py-3 text-left last:border-b-0 ${className}`;

  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={`${classes} min-h-11`}>
        {children}
      </button>
    );
  }
  return <div className={classes}>{children}</div>;
}
