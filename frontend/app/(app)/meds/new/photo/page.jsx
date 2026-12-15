"use client";

import { Suspense, useEffect } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import Note from "@/components/common/Note";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenFooter from "@/components/common/ScreenFooter";
import ScreenHeader from "@/components/common/ScreenHeader";
import { LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import TextButton from "@/components/common/TextButton";
import { useToast } from "@/components/common/Toast";
import CheckNote from "@/components/meds/CheckNote";
import { useRegContext } from "@/lib/meds/useRegContext";

// 주소: /meds/new/photo?type=box (약 상자) / ?type=supplement (영양제)
export default function PhotoPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <PhotoFlow />
    </Suspense>
  );
}

const SCREEN_ONLY_MESSAGE = "화면만 있는 흐름이에요";

/**
 * SCR-018 약 상자·영양제 사진 등록 (화면만)
 * 화면 흐름만 보여주고 API를 부르지 않는다. 예시 결과는 실제 데이터가 아니다.
 */
function PhotoFlow() {
  const router = useRouter();
  const showToast = useToast();
  const { buildUrl, searchParams } = useRegContext();
  const isSupplement = searchParams.get("type") === "supplement";

  // 화면 설계서 SCR-018: 들어오면 '화면만' 흐름임을 알린다
  useEffect(() => {
    showToast(SCREEN_ONLY_MESSAGE);
  }, [showToast]);

  const handlePickPhoto = () => {
    showToast(SCREEN_ONLY_MESSAGE);
  };

  return (
    <>
      <ScreenHeader
        hasBack
        title={isSupplement ? "영양제 등록" : "약 상자 사진 올리기"}
        right={<Tag tone="blue">화면만</Tag>}
      />
      <ScreenBody>
        <h1 className="m-0 text-[23px] leading-[1.38] font-bold">
          {isSupplement ? "영양·기능정보 표 사진을" : "약 상자 앞면 사진을"}
          <br />
          올려 주세요
        </h1>

        <button
          type="button"
          onClick={handlePickPhoto}
          className="flex min-h-[120px] flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line2 bg-white text-ink2"
        >
          <Icon name="upload" size={28} />
          <b className="text-base">사진 고르기</b>
          <span className="text-sm text-sub">화면만 있는 기능이라 사진을 올리지 않아요</span>
        </button>

        <Card>
          <div className="flex items-center gap-2">
            <b className="flex-1 text-base">예시 인식 결과</b>
            <Tag tone="blue">예시</Tag>
          </div>
          {isSupplement ? (
            <>
              <b className="text-[17px]">예시 영양제 A</b>
              <span className="text-sm text-sub">1일 1회 1정 (예시)</span>
              <div className="h-px bg-line" />
              <div className="flex justify-between text-[15px]">
                <span className="text-sub">예시 성분 가</span>
                <b>100mg</b>
              </div>
              <div className="flex justify-between text-[15px]">
                <span className="text-sub">예시 성분 나</span>
                <b>10µg</b>
              </div>
            </>
          ) : (
            <>
              <b className="text-[17px]">예시 상자약 A</b>
              <span className="text-sm text-sub">성분 · 예시 성분 다 (예시)</span>
            </>
          )}
        </Card>

        <h2 className="m-0 text-[15px] font-bold text-ink2">등록 전 확인 예시</h2>
        <div className="flex flex-col gap-1.5">
          <CheckNote tone="green" title={isSupplement ? "원재료 알레르기" : "같은 성분"}>
            예시 결과예요. 실제로 확인하지 않았어요.
          </CheckNote>
          <CheckNote tone="orange" title={isSupplement ? "약 주의" : "알레르기"}>
            예시 결과예요. 실제 등록에서는 지금 드시는 약·건강 정보로 확인해요.
          </CheckNote>
        </div>

        <Note tone="gray" icon="info">
          {isSupplement
            ? "영양제 사진 등록은 화면만 있는 기능이에요. 저장하지 않아요."
            : "약 상자 사진으로 등록하는 기능은 나중에 추가할 기능이에요. 지금은 이름으로 검색해서 등록해 주세요."}
        </Note>
      </ScreenBody>
      <ScreenFooter>
        {isSupplement ? (
          <Button
            fullWidth
            onClick={() => {
              showToast("화면만 있는 흐름이라 저장하지 않았어요");
              router.replace("/drawer");
            }}
          >
            등록하기
          </Button>
        ) : (
          <Button fullWidth onClick={() => router.push(buildUrl("/meds/new/otc"))}>
            이름으로 검색하기
          </Button>
        )}
        <TextButton onClick={() => router.back()}>닫기</TextButton>
      </ScreenFooter>
    </>
  );
}
