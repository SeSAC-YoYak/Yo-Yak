import ScreenHeader from "@/components/common/ScreenHeader";
import StepProgress from "@/components/common/StepProgress";
import Tag from "@/components/common/Tag";

// 온보딩 1/3 ~ 3/3 공통 헤더: 뒤로 + 진행 표시 (+ 3단계는 '선택' 태그)
export default function OnboardingHeader({ step, isOptional = false }) {
  return (
    <ScreenHeader hasBack>
      <StepProgress current={step} total={3} />
      {isOptional && <Tag className="self-center">선택</Tag>}
    </ScreenHeader>
  );
}
