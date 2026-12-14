// SCR-011 자르기 예시 그림: 개인정보 줄은 빼고 약 표 부분만 남긴다
export default function CropExample() {
  return (
    <div className="flex items-center gap-3 rounded-[14px] bg-muted px-3.5 py-3">
      <div
        aria-hidden="true"
        className="flex h-[96px] w-[72px] flex-none flex-col gap-1 rounded-md border border-line2 bg-white p-1.5"
      >
        <span className="h-2 rounded-sm bg-danger-s" />
        <span className="h-1.5 w-2/3 rounded-sm bg-danger-s" />
        <span className="flex flex-1 flex-col justify-center gap-1 rounded border-2 border-dashed border-pri bg-pri-s px-1">
          <span className="h-1 rounded-sm bg-pri/50" />
          <span className="h-1 rounded-sm bg-pri/50" />
          <span className="h-1 rounded-sm bg-pri/50" />
        </span>
        <span className="h-1.5 w-1/2 rounded-sm bg-danger-s" />
      </div>
      <p className="m-0 text-[15px] leading-normal text-ink2">
        <b className="text-danger-d">이름·주민번호·병원명</b>이 적힌 줄은 빼고,{" "}
        <b className="text-pri-d">약 이름과 복용법이 적힌 표</b>만 남겨 주세요.
      </p>
    </div>
  );
}
