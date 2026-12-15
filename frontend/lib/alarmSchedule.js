// 복용 알림 시각 계산 (정책정의서 3번: 15·15·30분, 30분에 보호자 알림, 마지막 알림 15분 뒤 미복용)
// 화면에서 "이렇게 알려드릴게요" 미리보기에 쓴다. 실제 알림은 서버(ALM-03)가 만든다.

export const AFTER_MEAL_MINUTES = 30;

export function addMinutes(time, minutes) {
  const [hours, mins] = time.split(":").map(Number);
  const total = (((hours * 60 + mins + minutes) % 1440) + 1440) % 1440;
  const nextHours = String(Math.floor(total / 60)).padStart(2, "0");
  const nextMins = String(total % 60).padStart(2, "0");
  return `${nextHours}:${nextMins}`;
}

// 첫 알림 시각 → 다시 알림·보호자 알림·마지막 알림·미복용 처리 시각
export function getAlarmTimeline(firstAlarmTime) {
  return {
    first: firstAlarmTime,
    second: addMinutes(firstAlarmTime, 15),
    guardian: addMinutes(firstAlarmTime, 30),
    last: addMinutes(firstAlarmTime, 60),
    missed: addMinutes(firstAlarmTime, 75),
  };
}
