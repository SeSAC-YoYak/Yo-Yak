"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { LoadingState } from "@/components/common/ScreenState";
import TextButton from "@/components/common/TextButton";
import { useToast } from "@/components/common/Toast";
import CropExample from "@/components/meds/CropExample";
import ProxyBanner from "@/components/meds/ProxyBanner";
import RxCropper, { INITIAL_CROP_RECT } from "@/components/meds/RxCropper";
import RxMasker from "@/components/meds/RxMasker";
import { recognizePrescription } from "@/lib/api/registrationApi";
import { STEPS, buildDraftJson, envelopeFromRecognition } from "@/lib/meds/draftJson";
import {
  ALLOWED_IMAGE_TYPES,
  INVALID_IMAGE_MESSAGE,
  MAX_IMAGE_BYTES,
  RECOGNIZE_TIMEOUT_MS,
  canvasToJpegBlob,
  cropImageToCanvas,
  formatFileSize,
  validateImageFile,
  withTimeout,
} from "@/lib/meds/imageTools";
import { useRegContext } from "@/lib/meds/useRegContext";
import { draftQueryKey, useSaveDraft } from "@/lib/meds/useRegistrationDraft";
import { ApiError } from "@/lib/api/client";

export default function RxUploadPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <RxUpload />
    </Suspense>
  );
}

const READ_ERROR_MESSAGES = {
  TIMEOUT: "약 정보를 읽는 데 시간이 오래 걸려요. 잠시 후 다시 시도해 주세요.",
};

/**
 * SCR-011 약봉투 사진 올리기
 * 사진 1장 고르기 → 약 표 부분만 자르기 → 미리보기 확인·칠해서 가리기 → [읽기]
 * 자르기·가리기는 기기 안(canvas)에서 하고, 잘라서 가린 사진만 REG-01로 보낸다. 원본은 올리지 않는다.
 */
function RxUpload() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const { targetUserId, isProxy, buildUrl } = useRegContext();
  const saveDraftMutation = useSaveDraft(targetUserId);

  const fileInputRef = useRef(null);
  const imageRef = useRef(null);
  const maskCanvasRef = useRef(null);

  const [step, setStep] = useState("pick");
  const [fileInfo, setFileInfo] = useState(null);
  const [fileError, setFileError] = useState(null);
  const [imageUrl, setImageUrl] = useState(null);
  const [cropRect, setCropRect] = useState(INITIAL_CROP_RECT);
  const [croppedCanvas, setCroppedCanvas] = useState(null);
  const [maskResetKey, setMaskResetKey] = useState(0);
  const [isPainting, setIsPainting] = useState(false);
  const [hasPainted, setHasPainted] = useState(false);

  // 고른 사진은 이 화면 안에서만 쓰고 바로 놓아준다
  useEffect(() => {
    if (!imageUrl) {
      return undefined;
    }
    return () => URL.revokeObjectURL(imageUrl);
  }, [imageUrl]);

  const handleCanvasReady = useCallback((canvas) => {
    maskCanvasRef.current = canvas;
  }, []);

  const readMutation = useMutation({
    mutationFn: async () => {
      const blob = await canvasToJpegBlob(maskCanvasRef.current);
      if (blob.size > MAX_IMAGE_BYTES) {
        throw new ApiError(INVALID_IMAGE_MESSAGE, { errorCode: "INVALID_IMAGE" });
      }
      const data = await withTimeout(
        recognizePrescription({ image: blob, targetUserId }),
        RECOGNIZE_TIMEOUT_MS,
      );
      const draftJson = buildDraftJson({ envelope: envelopeFromRecognition(data) });
      try {
        // REG-01이 만든 작성 중 등록을 화면 형식(draftJson version 1)으로 다시 저장한다
        await saveDraftMutation.mutateAsync({
          draftSource: "ENVELOPE",
          currentStep: STEPS.RX_CONFIRM,
          draftJson,
        });
      } catch {
        // 저장이 안 돼도 확인 화면은 읽은 결과로 이어간다 (확인 화면에서 다시 저장)
        queryClient.setQueryData(draftQueryKey(targetUserId), {
          draft: {
            draftId: data.draftId,
            targetUserId,
            draftSource: "ENVELOPE",
            currentStep: STEPS.RX_CONFIRM,
            draftJson,
          },
        });
      }
      return data;
    },
    onSuccess: () => {
      showToast("약 정보를 읽었어요");
      router.push(buildUrl("/meds/new/rx/confirm"));
    },
    onError: (error) => {
      if (error.errorCode === "RECOGNITION_FAILED") {
        showToast("약 이름을 읽지 못했어요. 이름으로 검색해 주세요");
        router.push(buildUrl("/meds/new/otc"));
      }
    },
  });

  const handlePickClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = (event) => {
    const file = event.target.files?.[0];
    // 같은 파일을 다시 골라도 change가 오게 비운다
    event.target.value = "";
    if (!file) {
      return;
    }
    const error = validateImageFile(file);
    setFileError(error);
    if (error) {
      return;
    }
    readMutation.reset();
    setFileInfo({ name: file.name, size: file.size, type: file.type });
    setImageUrl(URL.createObjectURL(file));
    setCropRect(INITIAL_CROP_RECT);
    setCroppedCanvas(null);
    setHasPainted(false);
    setIsPainting(false);
    setStep("crop");
  };

  const handleCrop = () => {
    const image = imageRef.current;
    if (!image?.naturalWidth) {
      return;
    }
    setCroppedCanvas(cropImageToCanvas(image, cropRect));
    // 앞에서 잘못 고른 파일의 안내가 정상 사진의 미리보기에 남지 않게 지운다
    setFileError(null);
    setHasPainted(false);
    setIsPainting(false);
    setMaskResetKey((key) => key + 1);
    setStep("preview");
  };

  const handleRecrop = () => {
    readMutation.reset();
    setIsPainting(false);
    setStep("crop");
  };

  const handleClearMask = () => {
    setHasPainted(false);
    setMaskResetKey((key) => key + 1);
  };

  const handleBack = () => {
    if (readMutation.isPending) {
      return;
    }
    if (step === "preview") {
      handleRecrop();
      return;
    }
    if (step === "crop") {
      setStep("pick");
      return;
    }
    router.back();
  };

  const readError =
    readMutation.isError && readMutation.error.errorCode !== "RECOGNITION_FAILED"
      ? (READ_ERROR_MESSAGES[readMutation.error.errorCode] ?? readMutation.error.message)
      : null;

  return (
    <>
      <ScreenHeader hasBack title="약봉투 사진 올리기" onBack={handleBack} />
      <input
        ref={fileInputRef}
        type="file"
        accept={ALLOWED_IMAGE_TYPES.join(",")}
        className="hidden"
        onChange={handleFileChange}
      />

      {step === "pick" && (
        <>
          <ScreenBody>
            <ProxyBanner isProxy={isProxy} />
            <h1 className="m-0 text-[23px] leading-[1.38] font-bold">
              약봉투 사진을
              <br />한 장 골라 주세요
            </h1>
            <p className="m-0 text-sub">
              카메라 촬영이 아니라 사진 파일을 올려요. 한 번에 1장씩 올릴 수 있어요.
            </p>
            <button
              type="button"
              onClick={handlePickClick}
              className="flex min-h-[120px] flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line2 bg-white text-ink2"
            >
              <Icon name="upload" size={28} />
              <b className="text-base">사진 파일 고르기</b>
              <span className="text-sm text-sub">JPG, PNG · 장당 10MB까지</span>
            </button>
            {fileError && (
              <Note tone="red" icon="warn" title={fileError.title}>
                {fileError.detail}
              </Note>
            )}
            <CropExample />
            <Note tone="green" icon="shield">
              사진은 저장하지 않고 약 정보만 읽어요. 고른 사진은 기기 안에서 잘라서 보내요.
            </Note>
            <p className="m-0 text-sm text-sub">
              약 이름과 복용법이 적힌 면이 잘 보이게, 밝은 곳에서 찍은 사진이 잘 읽혀요.
            </p>
          </ScreenBody>
          <ScreenFooter>
            <Button fullWidth onClick={handlePickClick}>
              <Icon name="upload" />
              사진 고르기
            </Button>
          </ScreenFooter>
        </>
      )}

      {step === "crop" && imageUrl && (
        <>
          <ScreenBody>
            <h1 className="m-0 text-[23px] leading-[1.38] font-bold">약 표 부분만 남겨 주세요</h1>
            <p className="m-0 text-sub">
              틀을 끌어 옮기고 모서리를 끌어 크기를 바꿔요. 이름·주민번호·병원명은 틀 밖으로 빼
              주세요.
            </p>
            <RxCropper
              key={imageUrl}
              imageUrl={imageUrl}
              rect={cropRect}
              onRectChange={setCropRect}
              imageRef={imageRef}
            />
            {fileInfo && (
              <Card className="flex-row items-center">
                <div className="flex min-w-0 flex-1 flex-col">
                  <b className="truncate">{fileInfo.name}</b>
                  <span className="text-sm text-sub">
                    {fileInfo.type === "image/png" ? "PNG" : "JPG"} ·{" "}
                    {formatFileSize(fileInfo.size)}
                  </span>
                </div>
                <TextButton onClick={handlePickClick}>사진 바꾸기</TextButton>
              </Card>
            )}
            {fileError && (
              <Note tone="red" icon="warn" title={fileError.title}>
                {fileError.detail}
              </Note>
            )}
            <CropExample />
          </ScreenBody>
          <ScreenFooter>
            <Button fullWidth onClick={handleCrop}>
              이 부분만 남기기
            </Button>
          </ScreenFooter>
        </>
      )}

      {step === "preview" && croppedCanvas && (
        <>
          <ScreenBody>
            <ProxyBanner isProxy={isProxy} />
            <h1 className="m-0 text-[23px] leading-[1.38] font-bold">
              이름·주민번호·병원명이
              <br />
              보이지 않나요?
            </h1>
            <p className="m-0 text-sub">
              보이면 [다시 자르기]를 누르거나, 손가락으로 칠해서 가려 주세요. 가리기 어려우면 다른
              사진을 골라 주세요. 이 사진만 보내요.
            </p>
            <RxMasker
              sourceCanvas={croppedCanvas}
              resetKey={maskResetKey}
              isPainting={isPainting}
              onCanvasReady={handleCanvasReady}
              onPaint={() => setHasPainted(true)}
            />
            <div className="grid grid-cols-2 gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={readMutation.isPending}
                onClick={handleRecrop}
              >
                다시 자르기
              </Button>
              <Button
                variant={isPainting ? "primary" : "secondary"}
                size="sm"
                aria-pressed={isPainting}
                disabled={readMutation.isPending}
                onClick={() => setIsPainting((prev) => !prev)}
              >
                {isPainting ? "칠하기 끝" : "칠해서 가리기"}
              </Button>
            </div>
            {isPainting && (
              <p className="m-0 text-sm text-sub">
                가릴 곳을 손가락으로 문질러 주세요. 다 칠했으면 [칠하기 끝]을 눌러요.
              </p>
            )}
            {hasPainted && (
              <TextButton className="self-start px-0" onClick={handleClearMask}>
                칠한 것 모두 지우기
              </TextButton>
            )}
            {/* 개인정보가 약 표 가운데에 있어 자르거나 칠하기 어려울 때 (12/28 결정: 다시 자르기·가리기·다시 찍기 안내) */}
            <Button
              variant="secondary"
              size="sm"
              fullWidth
              disabled={readMutation.isPending}
              onClick={handlePickClick}
            >
              다른 사진 고르기
            </Button>
            {fileError && (
              <Note tone="red" icon="warn" title={fileError.title}>
                {fileError.detail}
              </Note>
            )}
            <Note tone="green" icon="shield">
              사진은 저장하지 않고 약 정보만 읽어요. 원본 사진은 올리지 않아요.
            </Note>
            <Note tone="orange" icon="warn">
              개인정보가 보이면 OpenAI로 전송될 수 있어요. 보내기 전에 꼭 확인해 주세요.
            </Note>
            {readMutation.isPending && (
              <LoadingState message="약 정보를 읽는 중이에요 (최대 30초)" />
            )}
            {readError && (
              <Note tone="red" icon="warn" title="사진을 읽지 못했어요">
                {readError}
              </Note>
            )}
          </ScreenBody>
          <ScreenFooter>
            <Button
              fullWidth
              disabled={readMutation.isPending}
              onClick={() => {
                setIsPainting(false);
                readMutation.mutate();
              }}
            >
              {readMutation.isPending ? "읽는 중이에요" : readError ? "다시 읽기" : "읽기"}
            </Button>
          </ScreenFooter>
        </>
      )}
    </>
  );
}
