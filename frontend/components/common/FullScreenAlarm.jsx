"use client";

import Icon from "./Icon";

/**
 * 전체 화면 복용 알림 (SCR-021, 목업 #alarm)
 * 화면 틀만 담당한다. 알림을 언제 띄울지(30초 폴링, ALM-01·04)와 버튼 동작은 알림 작업에서 붙인다.
 *
 * 어느 화면 위에도 뜨는 오버레이라 앱 틀(app/layout.jsx) 안을 꽉 채운다.
 * 화면 설계서 SCR-021 주요 UI: 시각, "복용 시간이에요", 상태 줄, [먹었어요], [미룰게요](다음 알림 시각)
 *
 * statusTone: "default"(두 번째 알림) | "warn"(30분 지남·마지막 알림·보호자 요청)
 * note가 있으면 [미룰게요] 대신 안내 문구를 보여준다 (마지막 알림, 미복용 처리 후).
 */
export default function FullScreenAlarm({
  isOpen,
  appLabel = "약 챙기기",
  dateLabel,
  timeLabel,
  title = "복용 시간이에요",
  status,
  statusTone = "default",
  subText,
  snoozeHint = "15분 뒤 다시 알려드려요",
  note,
  onTake,
  onSnooze,
}) {
  if (!isOpen) {
    return null;
  }

  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="full-screen-alarm-title"
      className="absolute inset-0 z-50 flex flex-col bg-gradient-to-b from-alarm from-0% to-alarm-d to-70% px-[22px] pt-[54px] pb-7 text-white"
    >
      <div className="flex justify-between text-sm text-alarm-sub">
        <span>{appLabel}</span>
        {dateLabel && <span>{dateLabel}</span>}
      </div>
      {timeLabel && (
        <div className="mt-1.5 text-[64px] leading-[1.1] font-bold tracking-[-1px]">
          {timeLabel}
        </div>
      )}

      <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
        <span className="grid size-[76px] place-items-center rounded-full bg-white/15">
          <Icon name="bell" size={40} />
        </span>
        <b id="full-screen-alarm-title" className="text-[34px] font-extrabold tracking-[-0.5px]">
          {title}
        </b>
        {status && (
          <span
            className={`rounded-xl px-3 py-2 text-sm font-bold ${
              statusTone === "warn" ? "bg-alarm-warn text-alarm-warn-ink" : "bg-white/10"
            }`}
          >
            {status}
          </span>
        )}
        {subText && <span className="text-base text-alarm-sub">{subText}</span>}
      </div>

      <div className="flex flex-col gap-2.5">
        <button
          type="button"
          onClick={onTake}
          className="min-h-16 rounded-[18px] bg-white text-[21px] font-extrabold text-alarm-d"
        >
          먹었어요
        </button>
        {note ? (
          <p className="m-0 text-center text-sm text-alarm-sub">{note}</p>
        ) : (
          <button
            type="button"
            onClick={onSnooze}
            className="flex min-h-[58px] flex-col items-center justify-center gap-px rounded-[18px] border-[1.5px] border-white/50 bg-transparent text-lg font-bold"
          >
            미룰게요
            {snoozeHint && (
              <span className="text-[13px] font-medium text-alarm-sub">{snoozeHint}</span>
            )}
          </button>
        )}
      </div>
    </div>
  );
}
