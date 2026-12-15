import Icon from "@/components/common/Icon";
import { getWarningTone } from "@/lib/chat/chatConstants";

const TONE_CLASSES = {
  red: "bg-danger-s text-danger-d",
  orange: "bg-warn-s text-warn",
};

// 목업 .ck: 확인 결과 카드(CHECK_RESULT)·확인 카드의 경고 줄. warnings[]: { warningType, title, message }
export default function WarningList({ warnings = [] }) {
  if (warnings.length === 0) return null;

  return (
    <div className="flex flex-col gap-1.5">
      {warnings.map((warning, index) => (
        <div
          key={`${warning.warningType}-${index}`}
          className={`flex items-start gap-2.5 rounded-[14px] px-3.5 py-3 text-[15px] leading-normal ${
            TONE_CLASSES[getWarningTone(warning.warningType)]
          }`}
        >
          <Icon name="warn" className="mt-0.5" />
          <div className="min-w-0">
            {warning.title && <b className="mb-0.5 block text-base">{warning.title}</b>}
            {warning.message}
          </div>
        </div>
      ))}
    </div>
  );
}
