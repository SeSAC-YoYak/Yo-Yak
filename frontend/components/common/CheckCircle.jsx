import Icon from "./Icon";

// 목업 .chkc: 둥근 체크 표시. state: done(체크) / pending(점선, 알림 중) / missed(주황 테두리) / empty
export default function CheckCircle({ state = "empty", size = "md" }) {
  const sizeClass = size === "lg" ? "size-[30px]" : "size-7";
  const stateClass = {
    done: "border-pri bg-pri",
    pending: "border-dashed border-pri bg-white",
    missed: "border-[#c77a2e] bg-white",
    empty: "border-line2 bg-white",
  }[state];

  return (
    <span
      aria-hidden="true"
      className={`grid flex-none place-items-center rounded-full border-2 text-white ${sizeClass} ${stateClass}`}
    >
      {state === "done" && <Icon name="check" size={16} />}
    </span>
  );
}
