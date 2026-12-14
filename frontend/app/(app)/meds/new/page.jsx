"use client";

import { Suspense } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import Icon from "@/components/common/Icon";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { AccessDeniedState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import TextButton from "@/components/common/TextButton";
import { useToast } from "@/components/common/Toast";
import DraftResumeModal from "@/components/meds/DraftResumeModal";
import ProxyBanner from "@/components/meds/ProxyBanner";
import { getResumeTarget } from "@/lib/meds/draftJson";
import { useRegContext } from "@/lib/meds/useRegContext";
import { useDeleteDraft, useRegistrationDraft } from "@/lib/meds/useRegistrationDraft";

// 주소: /meds/new (대신 등록: /meds/new?targetUserId=3&from=guardian, 서랍에서: ?from=drawer)
export default function AddMedicationPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <AddMedication />
    </Suspense>
  );
}

/**
 * SCR-010 약 추가하기
 * 등록 방법을 고른다. 작성 중인 등록(REG-02)이 있으면 먼저 이어서 할지 묻는다.
 */
function AddMedication() {
  const router = useRouter();
  const showToast = useToast();
  const { targetUserId, isProxy, buildUrl } = useRegContext();
  const draftQuery = useRegistrationDraft(targetUserId);
  const deleteMutation = useDeleteDraft(targetUserId);
  const draft = draftQuery.data;

  const handleResume = () => {
    const { path, extra } = getResumeTarget(draft);
    showToast("작성하던 곳부터 이어서 해요");
    router.push(buildUrl(path, extra));
  };

  const handleDelete = (successMessage) => {
    deleteMutation.mutate(draft.draftId, {
      onSuccess: () => showToast(successMessage),
      onError: (error) => {
        // 이미 만료된 건이면 지워진 것과 같다 (REG-04 DRAFT_NOT_FOUND)
        showToast(
          error.errorCode === "DRAFT_NOT_FOUND" ? "임시 저장된 내용이 없어요" : error.message,
        );
      },
    });
  };

  if (draftQuery.error?.errorCode === "GUARDIAN_NOT_CONNECTED") {
    return (
      <>
        <ScreenHeader hasBack title="약 추가하기" />
        <ScreenBody>
          <AccessDeniedState description="연결된 가족의 약만 대신 등록할 수 있어요." />
        </ScreenBody>
      </>
    );
  }

  return (
    <>
      <ScreenHeader hasBack title="약 추가하기" />
      <ScreenBody>
        <ProxyBanner
          isProxy={isProxy}
          description="화면은 같고, 저장하면 그 계정에 들어가 오늘 일정에 추가돼요."
        />
        <h1 className="m-0 text-[23px] leading-[1.38] font-bold">어떤 약을 등록할까요?</h1>

        {draftQuery.isPending && <LoadingState message="작성하던 약이 있는지 확인하고 있어요" />}

        {draftQuery.isError && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-[14px] bg-danger-s px-3.5 py-2 text-[15px] text-danger-d"
          >
            <Icon name="warn" />
            <span className="flex-1">
              작성하던 약을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.
            </span>
            <TextButton className="text-danger-d" onClick={() => draftQuery.refetch()}>
              다시 시도
            </TextButton>
          </div>
        )}

        {!draftQuery.isPending && (
          <>
            <Card>
              <MethodTitle
                icon="doc"
                title="병원에서 받은 약"
                description="약봉투 사진을 올리면 조제일, 약 이름, 용량, 횟수, 일수, 복용 시점을 읽어요."
              />
              <Button size="sm" fullWidth onClick={() => router.push(buildUrl("/meds/new/rx"))}>
                <Icon name="upload" />
                약봉투 사진 올리기
              </Button>
            </Card>

            <Card>
              <MethodTitle
                icon="pill"
                isMuted
                title="약국에서 산 약"
                description="일반의약품은 허가 용법 안에서 언제, 얼마 동안 먹을지 정해요."
              />
              <div className="grid grid-cols-2 gap-2">
                <MethodOption
                  icon="search"
                  label="이름으로 검색"
                  onClick={() => router.push(buildUrl("/meds/new/otc"))}
                />
                <MethodOption
                  icon="box"
                  label="약 상자 사진"
                  isScreenOnly
                  onClick={() => router.push(buildUrl("/meds/new/photo", { type: "box" }))}
                />
              </div>
            </Card>

            <Card>
              <MethodTitle
                icon="leaf"
                isMuted
                isScreenOnly
                title="영양제"
                description="영양·기능정보 표 사진으로 등록해요."
              />
              <Button
                variant="secondary"
                size="sm"
                fullWidth
                onClick={() => router.push(buildUrl("/meds/new/photo", { type: "supplement" }))}
              >
                <Icon name="upload" />
                영양·기능정보 표 사진 올리기
              </Button>
            </Card>
          </>
        )}
      </ScreenBody>

      <DraftResumeModal
        draft={draft}
        isPending={deleteMutation.isPending}
        onResume={handleResume}
        onRestart={() => handleDelete("작성 중 내용을 지웠어요. 새로 등록해요")}
        onDiscard={() => handleDelete("임시 저장한 내용을 지웠어요")}
      />
    </>
  );
}

function MethodTitle({ icon, title, description, isMuted = false, isScreenOnly = false }) {
  return (
    <div className="flex items-center gap-3">
      <span
        className={`grid size-11 flex-none place-items-center rounded-xl ${
          isMuted ? "bg-muted text-ink2" : "bg-pri-s text-pri-d"
        }`}
      >
        <Icon name={icon} />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <b className="flex items-center gap-1.5 text-base">
          {title}
          {isScreenOnly && <Tag tone="blue">화면만</Tag>}
        </b>
        <p className="m-0 text-sm text-sub">{description}</p>
      </div>
    </div>
  );
}

function MethodOption({ icon, label, isScreenOnly = false, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-14 flex-col items-center justify-center gap-1 rounded-[14px] border-[1.5px] border-line2 bg-white px-1.5 py-2 text-center"
    >
      <Icon name={icon} />
      <span className="flex items-center gap-1 text-[15px] font-bold">
        {label}
        {isScreenOnly && <Tag tone="blue">화면만</Tag>}
      </span>
    </button>
  );
}
