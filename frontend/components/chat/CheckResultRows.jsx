// CHECK_RESULT 카드의 표 모양 결과. rows[]: { label, value, level } (CHT-06 cards[].rows)
// 증상 문의에서 성분별 주의할 점을 보여준다 (성분명만, 제품명 없음)
const LEVEL_CLASSES = {
  WARNING: "bg-warn-s text-warn",
};
const DEFAULT_CLASSES = "bg-muted text-ink2";

export default function CheckResultRows({ title, rows = [] }) {
  if (rows.length === 0) return null;

  return (
    <div className="flex flex-col gap-1.5">
      {title && <b className="text-base">{title}</b>}
      <dl className="m-0 flex flex-col gap-1.5">
        {rows.map((row, index) => (
          <div
            key={`${row.label}-${index}`}
            className={`rounded-[14px] px-3.5 py-3 text-base leading-normal ${
              LEVEL_CLASSES[row.level] ?? DEFAULT_CLASSES
            }`}
          >
            <dt className="font-bold">{row.label}</dt>
            <dd className="m-0">{row.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
