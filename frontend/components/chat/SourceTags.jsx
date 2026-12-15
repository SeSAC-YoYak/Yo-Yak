// 목업 .src: 답변 출처 태그 (CHT-02 reply.sources[]: itemSeq, itemName, sourceName, section)
// hideProductNames: 증상 문의는 성분명만 안내하고 제품명은 들지 않는다 (정책정의서 4번, 12/11)
function formatSource(source, hideProductNames) {
  const detail = [hideProductNames ? "" : source.itemName, source.section]
    .filter(Boolean)
    .join(" ");
  return [source.sourceName, detail].filter(Boolean).join(" · ");
}

export default function SourceTags({ sources = [], hideProductNames = false }) {
  const labels = [
    ...new Set(sources.map((source) => formatSource(source, hideProductNames))),
  ].filter(Boolean);
  if (labels.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-1" aria-label="출처">
      {labels.map((label) => (
        <span key={label} className="rounded-md bg-[#f1f3ef] px-1.5 py-0.5 text-[13px] text-sub">
          {label}
        </span>
      ))}
    </div>
  );
}
