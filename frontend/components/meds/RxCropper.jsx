"use client";

import { useRef, useState } from "react";

// 처음 틀: 사진 가운데 넓게 (사용자가 약 표 부분만 남도록 조절)
export const INITIAL_CROP_RECT = { x: 0.06, y: 0.22, w: 0.88, h: 0.5 };
const MIN_SIZE = 0.12;

const CORNERS = [
  { mode: "nw", label: "왼쪽 위 모서리", className: "-top-[22px] -left-[22px]" },
  { mode: "ne", label: "오른쪽 위 모서리", className: "-top-[22px] -right-[22px]" },
  { mode: "sw", label: "왼쪽 아래 모서리", className: "-bottom-[22px] -left-[22px]" },
  { mode: "se", label: "오른쪽 아래 모서리", className: "-right-[22px] -bottom-[22px]" },
];

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function applyDrag(start, mode, dx, dy) {
  if (mode === "move") {
    return {
      ...start,
      x: clamp(start.x + dx, 0, 1 - start.w),
      y: clamp(start.y + dy, 0, 1 - start.h),
    };
  }
  let left = start.x;
  let top = start.y;
  let right = start.x + start.w;
  let bottom = start.y + start.h;
  if (mode.includes("w")) left = clamp(left + dx, 0, right - MIN_SIZE);
  if (mode.includes("e")) right = clamp(right + dx, left + MIN_SIZE, 1);
  if (mode.includes("n")) top = clamp(top + dy, 0, bottom - MIN_SIZE);
  if (mode.includes("s")) bottom = clamp(bottom + dy, top + MIN_SIZE, 1);
  return { x: left, y: top, w: right - left, h: bottom - top };
}

/**
 * SCR-011 자르기: 틀을 끌어 옮기고 모서리로 크기를 바꾼다. 실제 자르기는 부모가 imageRef로 한다.
 * 틀 밖은 어둡게 보여서 무엇이 빠지는지 알 수 있다.
 */
export default function RxCropper({ imageUrl, rect, onRectChange, imageRef }) {
  const containerRef = useRef(null);
  const dragRef = useRef(null);
  const [isLoaded, setIsLoaded] = useState(false);

  // 틀(move)과 모서리(nw·ne·sw·se)는 data-mode로 구분한다
  const handlePointerDown = (event) => {
    event.preventDefault();
    event.stopPropagation();
    const box = containerRef.current.getBoundingClientRect();
    dragRef.current = {
      mode: event.currentTarget.dataset.mode,
      startX: event.clientX,
      startY: event.clientY,
      startRect: rect,
      width: box.width,
      height: box.height,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event) => {
    const drag = dragRef.current;
    if (!drag) {
      return;
    }
    const dx = (event.clientX - drag.startX) / drag.width;
    const dy = (event.clientY - drag.startY) / drag.height;
    onRectChange(applyDrag(drag.startRect, drag.mode, dx, dy));
  };

  const handlePointerUp = () => {
    dragRef.current = null;
  };

  return (
    <div
      ref={containerRef}
      className="relative overflow-hidden rounded-xl bg-dark select-none"
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- 기기 안 사진(blob URL)이라 next/image를 쓰지 않는다 */}
      <img
        ref={imageRef}
        src={imageUrl}
        alt="고른 약봉투 사진"
        draggable={false}
        onLoad={() => setIsLoaded(true)}
        className="block h-auto w-full"
      />
      {isLoaded && (
        <div
          role="presentation"
          className="absolute cursor-move touch-none border-2 border-white"
          style={{
            left: `${rect.x * 100}%`,
            top: `${rect.y * 100}%`,
            width: `${rect.w * 100}%`,
            height: `${rect.h * 100}%`,
            boxShadow: "0 0 0 9999px rgba(20, 25, 22, 0.6)",
          }}
          data-mode="move"
          onPointerDown={handlePointerDown}
        >
          {CORNERS.map((corner) => (
            <span
              key={corner.mode}
              aria-label={corner.label}
              className={`absolute grid size-11 touch-none place-items-center ${corner.className}`}
              data-mode={corner.mode}
              onPointerDown={handlePointerDown}
            >
              <span className="size-[18px] rounded-[5px] border-2 border-pri bg-white" />
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
