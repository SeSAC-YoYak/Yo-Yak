// 목업 .prog: 온보딩 진행 표시 (SCR-002~004의 1/3, 2/3, 3/3). ScreenHeader의 children으로 넣는다.
export default function StepProgress({ current, total }) {
  return (
    <div
      role="progressbar"
      aria-valuemin={1}
      aria-valuemax={total}
      aria-valuenow={current}
      aria-label={`${total}단계 중 ${current}단계`}
      className="mx-2 flex flex-1 gap-1"
    >
      {Array.from({ length: total }, (_, index) => (
        <i
          key={index}
          className={`h-1 flex-1 rounded-sm ${index < current ? "bg-pri" : "bg-line2"}`}
        />
      ))}
    </div>
  );
}
