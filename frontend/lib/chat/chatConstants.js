// AI 약 상담(SCR-030) 상수. 값은 API 명세 CHT-01~05와 정책정의서 4번 그대로 쓴다.

// CHT-01 topic (질문 주제 6개, 화면 설계서 SCR-030 순서)
export const CHAT_TOPICS = [
  { topic: "MANAGE_MED", label: "약 등록·바꾸기·그만 먹기" },
  { topic: "RECORD_DOSE", label: "먹었어요 기록" },
  { topic: "COMBINATION", label: "같이 먹어도 돼요?" },
  { topic: "EXTRA_DOSE", label: "더 먹어도 돼요?" },
  { topic: "SYMPTOM", label: "몸이 안 좋아요" },
  { topic: "OTHER", label: "기타" },
];

export function getTopicLabel(topic) {
  return CHAT_TOPICS.find((item) => item.topic === topic)?.label ?? "";
}

// CHT-02 reply.responseType
export const RESPONSE_TYPES = {
  ANSWER: "ANSWER",
  NO_EVIDENCE: "NO_EVIDENCE",
  REFUSAL: "REFUSAL",
  EMERGENCY: "EMERGENCY",
  OFF_TOPIC: "OFF_TOPIC",
  ACTION_CARD: "ACTION_CARD",
};

// CHT-02 reply.cards[].cardType
export const CARD_TYPES = {
  CHECK_RESULT: "CHECK_RESULT",
  ACTION: "ACTION",
  SUMMARY: "SUMMARY",
  EMERGENCY: "EMERGENCY",
  TOPIC_SWITCH: "TOPIC_SWITCH",
  // 명세에 없음 (확인 필요): 새 약 등록 요청 → [약 추가하기] (화면 설계서 SCR-030, 12/11 결정).
  // 메인 서버가 이 카드를 줄 때까지 프론트는 이 이름으로 받는다.
  ADD_MEDICATION: "ADD_MEDICATION",
};

// CHT-02 reply.actionCard.actionType
// REPORT_SIDE_EFFECT는 최종 목업(부작용 의심 기록)에 있어 받는다. CHT-02/04 명세에는 아직 없다 (12/14: 부작용 기록 카드 없음).
export const ACTION_TYPES = {
  RECORD_DOSE: "RECORD_DOSE",
  CORRECT_DOSE: "CORRECT_DOSE",
  UPDATE_MEDICATION: "UPDATE_MEDICATION",
  STOP_MEDICATION: "STOP_MEDICATION",
  REGISTER_MEDICATION: "REGISTER_MEDICATION",
  REPORT_SIDE_EFFECT: "REPORT_SIDE_EFFECT",
};

// 확인 카드 버튼 문구 (CHT-02: actionType별로 다르다, 최종 목업 문구)
export const ACTION_CONFIRM_LABELS = {
  RECORD_DOSE: "기록할게요",
  CORRECT_DOSE: "바꿀게요",
  UPDATE_MEDICATION: "바꿀게요",
  STOP_MEDICATION: "그만 먹을게요",
  REGISTER_MEDICATION: "오늘의 복약에 등록",
  REPORT_SIDE_EFFECT: "기록할게요",
};
export const ACTION_REJECT_LABEL = "아니야";

// [확인] 뒤 카드에 남기는 문구 (CHT-04 응답 message와 같은 뜻, 공통 클라이언트는 data만 돌려준다)
export const ACTION_DONE_MESSAGES = {
  RECORD_DOSE: "기록했어요. 오늘 화면에도 반영했어요.",
  CORRECT_DOSE: "바꿨어요. 복용 기록에 반영했어요.",
  UPDATE_MEDICATION: "바꿨어요. 오늘 화면과 남은 알림에 반영했어요.",
  STOP_MEDICATION: "중단으로 기록하고 남은 알림을 멈췄어요.",
  REGISTER_MEDICATION: "오늘의 복약에 등록했어요.",
  REPORT_SIDE_EFFECT: "부작용 의심 증상으로 기록했어요.",
};

// 카드 제목이 비어 있을 때만 쓰는 기본 문구 (제목은 메인 서버가 종류별 틀로 만든다)
export const ACTION_FALLBACK_TITLES = {
  RECORD_DOSE: "먹은 것으로 기록할까요?",
  CORRECT_DOSE: "복용 기록을 바꿀까요?",
  UPDATE_MEDICATION: "바꿀 내용을 확인해 주세요",
  STOP_MEDICATION: "중단으로 기록할까요?",
  REGISTER_MEDICATION: "오늘의 복약에 등록할까요?",
  REPORT_SIDE_EFFECT: "진료 때 보여드릴 수 있게 기록해 둘까요?",
};

// chat_action 상태 (CHT-03~05). BLOCKED·UNAVAILABLE은 화면에서만 쓰는 상태
export const ACTION_STATUS = {
  PENDING: "PENDING",
  CONFIRMED: "CONFIRMED",
  REJECTED: "REJECTED",
  EXPIRED: "EXPIRED",
  // [확인]했지만 카드를 만든 뒤 대상이 바뀌어 반영하지 않음 (CHT-04 ACTION_NOT_FOUND, 12/14 결정)
  BLOCKED: "BLOCKED",
  // 다시 들어왔을 때 카드 내용(payload)을 받지 못해 다시 열 수 없음 (CHT-03에는 action 상태만 온다)
  UNAVAILABLE: "UNAVAILABLE",
};

// 정책정의서 4번 확인 카드: 만든 지 10분이 지나면 만료 (12/14 결정)
export const ACTION_EXPIRE_MS = 10 * 60 * 1000;

// 정책정의서 9번 상담 응답 시간: 10초, 사진이 있는 메시지는 20초 (12/9 결정).
// 서버도 같은 시간에 503을 주므로, 프론트는 서버 응답이 오는 시간만큼(2초) 더 기다린다.
const NETWORK_MARGIN_MS = 2000;
export const CHAT_TIMEOUT_MS = 10000 + NETWORK_MARGIN_MS;
export const CHAT_IMAGE_TIMEOUT_MS = 20000 + NETWORK_MARGIN_MS;

// CHT-02 content 1~500자, image JPG·PNG 10MB 1장
export const CHAT_CONTENT_MAX_LENGTH = 500;
export const CHAT_IMAGE_MAX_BYTES = 10 * 1024 * 1024;
export const CHAT_IMAGE_TYPES = ["image/jpeg", "image/png"];

// 정책정의서 8번 문구
export const MESSAGES = {
  loading: "답변을 만들고 있어요",
  retry: "잠시 후 다시 시도해 주세요.",
  noEvidence: "확인된 정보가 없어요. 약사에게 확인해 주세요.",
  emergency: "지금 바로 119에 전화하세요",
  invalidImage: "사진 파일(JPG, PNG)만 올릴 수 있어요.",
  sessionNotFound: "상담을 다시 시작해 주세요.",
};

// 경고 종류(SAF-01 warningType)별 색. 병용금기·알레르기·임부 금기는 빨강, 나머지는 주황
const RED_WARNING_TYPES = ["CONTRAINDICATION", "ALLERGY_INGREDIENT", "ALLERGY_CLASS", "PREGNANCY"];

export function getWarningTone(warningType) {
  return RED_WARNING_TYPES.includes(warningType) ? "red" : "orange";
}
