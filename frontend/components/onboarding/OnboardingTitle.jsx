// 온보딩 화면 제목(목업 .h1, 23px)과 설명
export default function OnboardingTitle({ title, description }) {
  return (
    <>
      <h1 className="m-0 text-[23px] leading-[1.38] font-bold tracking-[-0.3px] whitespace-pre-line">
        {title}
      </h1>
      {description && <p className="m-0 text-sub">{description}</p>}
    </>
  );
}
