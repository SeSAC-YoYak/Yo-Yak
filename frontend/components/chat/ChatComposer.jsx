"use client";
/* eslint-disable @next/next/no-img-element -- 고른 사진 미리보기(blob URL)라 next/image를 쓰지 않는다 */

import { useEffect, useRef, useState } from "react";
import Icon from "@/components/common/Icon";
import { useToast } from "@/components/common/Toast";
import {
  CHAT_CONTENT_MAX_LENGTH,
  CHAT_IMAGE_MAX_BYTES,
  CHAT_IMAGE_TYPES,
  MESSAGES,
} from "@/lib/chat/chatConstants";

const COUNTER_FROM = CHAT_CONTENT_MAX_LENGTH - 100;

/**
 * 목업 .composer: 입력창·사진 첨부·보내기. 주제를 고르기 전에는 꺼져 있다 (SCR-030).
 * 사진은 1장, 문의용 (12/11 결정: 상담에서는 약을 등록하지 않음). JPG·PNG 10MB (CHT-02).
 */
export default function ChatComposer({ isEnabled, isSending, placeholder, onSend }) {
  const showToast = useToast();
  const fileInputRef = useRef(null);
  const [content, setContent] = useState("");
  const [image, setImage] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);

  useEffect(() => {
    if (!image) return undefined;
    const url = URL.createObjectURL(image);
    // 고른 파일(외부 객체)에 맞춰 미리보기 주소를 만든다
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPreviewUrl(url);
    return () => {
      URL.revokeObjectURL(url);
      setPreviewUrl(null);
    };
  }, [image]);

  const trimmed = content.trim();
  const canSend = isEnabled && !isSending && trimmed.length > 0;

  const handleFileChange = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!CHAT_IMAGE_TYPES.includes(file.type) || file.size > CHAT_IMAGE_MAX_BYTES) {
      showToast(MESSAGES.invalidImage);
      return;
    }
    setImage(file);
  };

  const handleSend = async () => {
    if (!canSend) return;
    const sentContent = trimmed;
    const sentImage = image;
    setContent("");
    setImage(null);
    await onSend({ content: sentContent, image: sentImage });
  };

  const handleKeyDown = (event) => {
    // 한글 조합 중 Enter는 보내지 않는다
    if (event.key === "Enter" && !event.nativeEvent.isComposing) {
      event.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex flex-none flex-col gap-2 border-t border-line bg-white px-3 py-2.5">
      {image && previewUrl && (
        <div className="flex items-center gap-2.5 rounded-xl bg-muted px-2.5 py-2">
          <img
            src={previewUrl}
            alt="첨부할 사진"
            className="size-[52px] flex-none rounded-[10px] object-cover"
          />
          <p className="m-0 min-w-0 flex-1 text-sm text-ink2">
            사진은 약 이름을 읽는 데만 쓰고 저장하지 않아요. 이름·연락처가 보이면 OpenAI로 전송될 수
            있어요.
          </p>
          <button
            type="button"
            aria-label="첨부한 사진 빼기"
            onClick={() => setImage(null)}
            className="grid size-11 flex-none place-items-center rounded-xl hover:bg-black/5"
          >
            <Icon name="close" />
          </button>
        </div>
      )}
      <div className="flex items-center gap-2">
        <input
          ref={fileInputRef}
          type="file"
          accept={CHAT_IMAGE_TYPES.join(",")}
          className="hidden"
          onChange={handleFileChange}
          tabIndex={-1}
          aria-hidden="true"
        />
        <button
          type="button"
          aria-label={image ? "사진 바꾸기" : "약 상자 사진 첨부 (1장)"}
          onClick={() => fileInputRef.current?.click()}
          disabled={!isEnabled || isSending}
          className="grid size-11 flex-none place-items-center rounded-full text-ink2 hover:bg-black/5 disabled:cursor-not-allowed disabled:text-line2"
        >
          <Icon name="upload" />
        </button>
        <input
          type="text"
          value={content}
          onChange={(event) => setContent(event.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!isEnabled}
          maxLength={CHAT_CONTENT_MAX_LENGTH}
          placeholder={placeholder}
          aria-label="메시지"
          enterKeyHint="send"
          className="min-h-11 min-w-0 flex-1 rounded-full border border-line2 bg-[#f4f5f2] px-4 text-base text-ink disabled:cursor-not-allowed disabled:text-sub"
        />
        <button
          type="button"
          aria-label="보내기"
          onClick={handleSend}
          disabled={!canSend}
          className="grid size-11 flex-none place-items-center rounded-full bg-dark text-white disabled:cursor-not-allowed disabled:bg-disabled disabled:text-disabled-ink"
        >
          <Icon name="send" />
        </button>
      </div>
      {content.length >= COUNTER_FROM && (
        <span className="self-end text-sm text-sub">
          {content.length}/{CHAT_CONTENT_MAX_LENGTH}
        </span>
      )}
      {image && !trimmed && isEnabled && (
        <span className="text-sm text-sub">궁금한 점을 함께 적어 주세요.</span>
      )}
    </div>
  );
}
