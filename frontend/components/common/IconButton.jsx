import Icon from "./Icon";

/**
 * 목업 .ib: 헤더의 아이콘 버튼 (44px). variant="fill": 어두운 원형 [+] 버튼 (오늘·약 서랍의 약 추가)
 * 아이콘만 있으므로 label(aria-label)을 꼭 넣는다.
 */
export default function IconButton({ icon, label, variant = "plain", type = "button", ...rest }) {
  const classes =
    variant === "fill"
      ? "size-10 bg-dark text-white"
      : "size-11 bg-transparent text-inherit hover:bg-black/5";

  return (
    <button
      type={type}
      aria-label={label}
      className={`grid flex-none place-items-center rounded-xl ${classes}`}
      {...rest}
    >
      <Icon name={icon} />
    </button>
  );
}
