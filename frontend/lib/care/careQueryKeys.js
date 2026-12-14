// 복용 기록·보호자·건강 정보 화면의 TanStack Query 키
// guardianLinks는 설정(SCR-070)과 같은 키를 써서 연결·해제 뒤 함께 새로 고친다.
export const GUARDIAN_LINKS_QUERY_KEY = ["guardianLinks"];
export const INVITE_CODE_QUERY_KEY = ["inviteCode"];
export const GUARDIAN_DASHBOARD_QUERY_KEY = ["guardian", "dashboard"];
export const guardianDayQueryKey = (date) => ["guardian", "day", date];
export const monthlyRecordsQueryKey = (month) => ["records", "month", month];
export const dayRecordQueryKey = (date) => ["records", "day", date];
export const HEALTH_QUERY_KEY = ["health"];
export const PROCEDURES_QUERY_KEY = ["procedures"];
export const EMERGENCY_CARD_QUERY_KEY = ["emergencyCard"];

// 연결 안 됨(403)은 다시 시도해도 같으므로 재시도하지 않는다
export function retryUnlessForbidden(failureCount, error) {
  if (error?.status === 401 || error?.status === 403 || error?.status === 400) return false;
  return failureCount < 1;
}
