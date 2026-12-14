// 목업 .tg: 켜기·끄기 스위치. 누르는 영역은 44px
export default function Toggle({ isOn, onChange, label, disabled = false }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={isOn}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!isOn)}
      className="grid min-h-11 flex-none place-items-center disabled:opacity-50"
    >
      <span
        className={`relative block h-7 w-[46px] rounded-full transition-colors ${
          isOn ? "bg-pri" : "bg-[#b9bfb8]"
        }`}
      >
        <span
          className={`absolute top-[3px] size-[22px] rounded-full bg-white transition-all ${
            isOn ? "left-[21px]" : "left-[3px]"
          }`}
        />
      </span>
    </button>
  );
}
