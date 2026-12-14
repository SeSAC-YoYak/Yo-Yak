"use client";

import { useEffect, useRef } from "react";

const MASK_COLOR = "#111111";

/**
 * SCR-011 미리보기·가리기: 잘라낸 사진 위에 손가락으로 칠해 개인정보를 가린다 (기기 안 canvas).
 * isPainting일 때만 칠하고, 아닐 때는 화면을 스크롤할 수 있다.
 * resetKey가 바뀌면 칠한 것을 지우고 잘라낸 사진을 다시 그린다.
 * onCanvasReady로 실제 canvas를 넘겨 부모가 업로드할 사진을 만든다.
 */
export default function RxMasker({ sourceCanvas, resetKey, isPainting, onCanvasReady, onPaint }) {
  const canvasRef = useRef(null);
  const isDrawingRef = useRef(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !sourceCanvas) {
      return;
    }
    canvas.width = sourceCanvas.width;
    canvas.height = sourceCanvas.height;
    canvas.getContext("2d").drawImage(sourceCanvas, 0, 0);
    onCanvasReady?.(canvas);
  }, [sourceCanvas, resetKey, onCanvasReady]);

  const getPoint = (event) => {
    const canvas = canvasRef.current;
    const box = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - box.left) * canvas.width) / box.width,
      y: ((event.clientY - box.top) * canvas.height) / box.height,
    };
  };

  const handlePointerDown = (event) => {
    if (!isPainting) {
      return;
    }
    event.preventDefault();
    const canvas = canvasRef.current;
    canvas.setPointerCapture(event.pointerId);
    const context = canvas.getContext("2d");
    context.strokeStyle = MASK_COLOR;
    context.lineCap = "round";
    context.lineJoin = "round";
    context.lineWidth = Math.max(18, canvas.width * 0.05);
    const point = getPoint(event);
    context.beginPath();
    context.moveTo(point.x, point.y);
    context.lineTo(point.x + 0.1, point.y + 0.1);
    context.stroke();
    isDrawingRef.current = true;
    onPaint?.();
  };

  const handlePointerMove = (event) => {
    if (!isDrawingRef.current) {
      return;
    }
    const context = canvasRef.current.getContext("2d");
    const point = getPoint(event);
    context.lineTo(point.x, point.y);
    context.stroke();
  };

  const handlePointerUp = () => {
    isDrawingRef.current = false;
  };

  return (
    <canvas
      ref={canvasRef}
      aria-label="잘라낸 약봉투 사진 미리보기"
      role="img"
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
      className={`block h-auto w-full rounded-xl border border-line bg-white ${
        isPainting ? "cursor-crosshair touch-none outline-[3px] outline-pri outline-solid" : ""
      }`}
    />
  );
}
