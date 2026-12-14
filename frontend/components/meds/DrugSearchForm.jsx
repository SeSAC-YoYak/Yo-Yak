"use client";

import Icon from "@/components/common/Icon";

// REG-05 q: 1~50자
export const DRUG_QUERY_MAX = 50;

// 약 이름 검색창 (목업 SCR-013 검색창). 엔터나 [검색]으로 찾는다.
export default function DrugSearchForm({ value, onChange, onSubmit, inputRef, autoFocus = false }) {
  const handleSubmit = (event) => {
    event.preventDefault();
    const term = value.trim();
    if (term) {
      onSubmit(term);
    }
  };

  return (
    <form
      role="search"
      onSubmit={handleSubmit}
      className="flex min-h-12 items-center gap-2 rounded-xl border-[1.5px] border-pri bg-white pr-1 pl-3"
    >
      <Icon name="search" className="flex-none text-sub" />
      <input
        ref={inputRef}
        type="search"
        enterKeyHint="search"
        value={value}
        maxLength={DRUG_QUERY_MAX}
        autoFocus={autoFocus}
        onChange={(event) => onChange(event.target.value)}
        placeholder="약 이름을 입력하세요"
        aria-label="약 이름 검색"
        className="min-h-11 min-w-0 flex-1 bg-transparent text-base outline-none"
      />
      <button
        type="submit"
        disabled={!value.trim()}
        className="min-h-10 flex-none rounded-[10px] bg-dark px-3 text-[15px] font-bold text-white disabled:bg-disabled disabled:text-disabled-ink"
      >
        검색
      </button>
    </form>
  );
}
