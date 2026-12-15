import Icon from "./Icon";

// 목업 .box: 네모 체크 (동의 항목 등). 누르는 영역은 44px
export default function CheckBox({ isChecked, onChange, label }) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={isChecked}
      aria-label={label}
      onClick={() => onChange(!isChecked)}
      className="grid size-11 flex-none place-items-center"
    >
      <span
        className={`grid size-6 place-items-center rounded-[7px] border-2 text-white ${
          isChecked ? "border-pri bg-pri" : "border-line2 bg-white"
        }`}
      >
        {isChecked && <Icon name="check" size={16} />}
      </span>
    </button>
  );
}
