import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import Tag from "@/components/common/Tag";

// 정책정의서 4번 AI 약 상담 정책, 화면 설계서 SCR-077
const ANSWERS = [
  "같이 먹어도 되는지 (병용금기·같은 성분·알레르기·질환 주의, 영양제 주의)",
  "더 먹어도 되는지 (오늘 복용량과 하루 최대 용량 비교)",
  "술과 약 (먹는 약의 음주 주의)",
  // 최종 목업(시연판6) 문구. 부작용 기록은 정책정의서 12/14 결정('기록하지 않음')과 다르다 — 확인 필요
  "약 먹고 생긴 증상 (알려진 부작용 대조, 기록)",
  "말로 약 바꾸기·그만 먹기 기록, 복용 기록 (새 약 등록은 약 추가하기 화면에서)",
  "증상에 허가된 일반의약품 성분명 안내 (제품명은 말하지 않아요)",
];

const NOT_ANSWERS = [
  '진단 ("무슨 병이야?")',
  "처방약 용량을 바꾸거나 끊을지 판단",
  "특정 약·영양제 추천, 전문의약품 안내",
  '부작용의 원인 단정 ("이 약 때문이에요")',
];

/**
 * SCR-077 약 상담 답변 범위 (화면만, API 없음)
 * 답하는 것, 답하지 않는 것, 위험 증상 안내, 근거·출처 원칙
 */
export default function ChatScopePage() {
  return (
    <>
      <ScreenHeader hasBack title="약 상담 답변 범위" right={<Tag tone="blue">화면만</Tag>} />
      <ScreenBody>
        <Card className="border-[#c9ddd2]!">
          <h2 className="m-0 text-base font-bold text-pri-d">이런 건 답해 드려요</h2>
          <BulletList items={ANSWERS} />
        </Card>

        <Card className="border-danger-line!">
          <h2 className="m-0 text-base font-bold text-danger-d">이런 건 답하지 않아요</h2>
          <BulletList items={NOT_ANSWERS} />
          <p className="m-0 text-[15px] text-sub">이런 질문은 의사·약사에게 확인해 주세요.</p>
        </Card>

        <div className="flex items-start gap-2.5 rounded-[14px] bg-danger-s px-3.5 py-3 text-[15px] leading-normal text-danger-d">
          <Icon name="phone" className="mt-0.5" />
          <div>
            <b className="mb-0.5 block text-base">위험한 증상이면</b>
            가슴 통증, 숨쉬기 힘듦 같은 증상에는 약 정보 없이 119와 진료를 안내해요.
          </div>
        </div>

        <Note tone="gray" icon="shield" title="근거와 출처">
          공공 의약품 정보(식약처 허가 정보, DUR 정보) 안에서만 답하고 출처를 보여줘요. 근거가
          없으면 &quot;확인된 정보가 없어요&quot;라고 말하고 약사 확인을 권해요.
        </Note>

        <Note tone="gray" icon="info" title="개인정보">
          AI에 보내기 전에 이름, 주민번호, 연락처, 병원명을 가려요. 올린 사진은 약 이름을 읽는 데만
          쓰고 저장하지 않아요.
        </Note>
      </ScreenBody>
    </>
  );
}

function BulletList({ items }) {
  return (
    <ul className="m-0 flex list-none flex-col gap-1 p-0 text-ink">
      {items.map((item) => (
        <li key={item} className="flex gap-1.5">
          <span aria-hidden="true">·</span>
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}
