// 목업 .src: 출처 표시 (코드 컨벤션 7번: 답변·약 정보에는 출처를 붙인다)
export default function SourceTags({ sources = [] }) {
  const items = [...new Set(sources.filter(Boolean))];
  if (!items.length) {
    return null;
  }
  return (
    <div className="flex flex-wrap gap-1" aria-label="출처">
      {items.map((source) => (
        <span key={source} className="rounded-md bg-[#f1f3ef] px-1.5 py-0.5 text-[13px] text-sub">
          {source}
        </span>
      ))}
    </div>
  );
}
