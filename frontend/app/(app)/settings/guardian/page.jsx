"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import Card from "@/components/common/Card";
import ConfirmModal from "@/components/common/ConfirmModal";
import ScreenBody from "@/components/common/ScreenBody";
import ScreenHeader from "@/components/common/ScreenHeader";
import { ErrorState, LoadingState } from "@/components/common/ScreenState";
import Tag from "@/components/common/Tag";
import TextField from "@/components/common/TextField";
import { useToast } from "@/components/common/Toast";
import GuardianVisibilityCard from "@/components/guardian/GuardianVisibilityCard";
import InviteCodeCard from "@/components/guardian/InviteCodeCard";
import {
  connectGuardianLink,
  createInviteCode,
  disconnectGuardianLink,
  getMyGuardianLinks,
  getMyInviteCode,
} from "@/lib/api/guardianLinkApi";
import { GUARDIAN_LINKS_QUERY_KEY, INVITE_CODE_QUERY_KEY } from "@/lib/care/careQueryKeys";
import { useRestartRedirect } from "@/lib/care/useRestartRedirect";

// 초대 코드: 영문 대문자+숫자 8자 (GDN-01). 서버는 대소문자 구분 없이 비교한다 (GDN-03).
const INVITE_CODE_PATTERN = /^[A-Z0-9]{8}$/;

// 정책정의서 8번·GDN-03 안내 문구 (화면 설계서 SCR-072 문구와 맞춘다)
const CONNECT_ERROR_MESSAGES = {
  INVITE_CODE_INVALID: "초대 코드를 다시 확인해 주세요.",
  GUARDIAN_SHARE_NOT_AGREED: "상대방이 보호자 공유에 동의하지 않았어요.",
  GUARDIAN_ALREADY_CONNECTED: "이미 연결된 보호자가 있어요. 연결을 해제한 뒤 다시 시도해 주세요.",
};

// 입력한 코드의 공백·하이픈을 빼고 대문자로
function normalizeInviteCode(value) {
  return value.replace(/[\s-]/g, "").toUpperCase();
}

/**
 * SCR-072 보호자 연결 (보호자 연결은 이 화면에서만)
 * 내 초대 코드(GDN-01, 새로 만들기 GDN-02 Should), 연결된 사람(GDN-04) + [연결 해제](GDN-05, 확인 후),
 * 받은 초대 코드 입력 + [연결하기](GDN-03), 보호자에게 보이는 것 안내.
 * 복약자와 보호자는 1:1 (정책정의서 1번).
 */
export default function GuardianLinkPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const showToast = useToast();
  const [codeInput, setCodeInput] = useState("");
  const [connectError, setConnectError] = useState("");
  // { kind: "newCode" } | { kind: "unlink", linkId, name, role: "patient" | "guardian" }
  const [confirmTarget, setConfirmTarget] = useState(null);

  const inviteQuery = useQuery({ queryKey: INVITE_CODE_QUERY_KEY, queryFn: getMyInviteCode });
  const linksQuery = useQuery({ queryKey: GUARDIAN_LINKS_QUERY_KEY, queryFn: getMyGuardianLinks });
  useRestartRedirect(inviteQuery.error ?? linksQuery.error);

  const refreshLinks = () => {
    queryClient.invalidateQueries({ queryKey: GUARDIAN_LINKS_QUERY_KEY });
    // 연결이 바뀌면 보호자 화면 캐시도 버린다
    queryClient.removeQueries({ queryKey: ["guardian"] });
  };

  const createCodeMutation = useMutation({
    mutationFn: createInviteCode,
    onSuccess: (data) => {
      queryClient.setQueryData(INVITE_CODE_QUERY_KEY, (prev) => ({ ...prev, ...data }));
      showToast("새 초대 코드를 만들었어요");
    },
    onError: (error) => showToast(error.message),
    onSettled: () => setConfirmTarget(null),
  });

  const connectMutation = useMutation({
    mutationFn: (inviteCode) => connectGuardianLink(inviteCode),
    onSuccess: ({ patient }) => {
      setCodeInput("");
      setConnectError("");
      refreshLinks();
      showToast(`${patient.name} 님과 연결했어요. 기록 탭에서 복약 현황을 볼 수 있어요`);
    },
    onError: (error) => {
      setConnectError(CONNECT_ERROR_MESSAGES[error.errorCode] ?? error.message);
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: (linkId) => disconnectGuardianLink(linkId),
    onSuccess: () => {
      refreshLinks();
      showToast("연결을 해제했어요");
    },
    onError: (error) => {
      showToast(error.message);
      if (["LINK_NOT_FOUND", "ALREADY_DISCONNECTED"].includes(error.errorCode)) {
        refreshLinks();
      }
    },
    onSettled: () => setConfirmTarget(null),
  });

  const handleConnect = () => {
    const inviteCode = normalizeInviteCode(codeInput);
    if (!INVITE_CODE_PATTERN.test(inviteCode)) {
      setConnectError(CONNECT_ERROR_MESSAGES.INVITE_CODE_INVALID);
      return;
    }
    connectMutation.mutate(inviteCode);
  };

  const handleConfirm = () => {
    if (confirmTarget?.kind === "newCode") {
      createCodeMutation.mutate();
      return;
    }
    if (confirmTarget?.kind === "unlink") {
      disconnectMutation.mutate(confirmTarget.linkId);
    }
  };

  const isPending = inviteQuery.isPending || linksQuery.isPending;
  const failedQuery = [inviteQuery, linksQuery].find((query) => query.isError);
  const links = linksQuery.data;
  const asPatient = links?.asPatient;
  const asGuardian = links?.asGuardian;

  return (
    <>
      <ScreenHeader hasBack title="보호자 연결" />
      <ScreenBody>
        {isPending && <LoadingState />}
        {!isPending && failedQuery && (
          <ErrorState
            message={failedQuery.error.message}
            onRetry={() => {
              inviteQuery.refetch();
              linksQuery.refetch();
            }}
          />
        )}
        {!isPending && !failedQuery && (
          <>
            <InviteCodeCard
              invite={inviteQuery.data}
              isCreating={createCodeMutation.isPending}
              onRequestCreate={() => setConfirmTarget({ kind: "newCode" })}
            />

            <Card>
              <h2 className="m-0 text-[15px] font-bold text-ink2">나를 챙기는 보호자</h2>
              {asPatient ? (
                <>
                  <LinkedPerson name={asPatient.guardianName} role="보호자" />
                  <span className="text-sm text-sub">
                    보호자는 1명만 연결할 수 있어요. 바꾸려면 연결을 해제한 뒤 새로 연결해요.
                  </span>
                  <Button
                    variant="dangerOutline"
                    size="sm"
                    onClick={() =>
                      setConfirmTarget({
                        kind: "unlink",
                        linkId: asPatient.linkId,
                        name: asPatient.guardianName,
                        role: "patient",
                      })
                    }
                  >
                    연결 해제
                  </Button>
                </>
              ) : (
                <span className="text-[15px] text-sub">
                  아직 연결된 보호자가 없어요. 보호자는 1명만 연결할 수 있어요.
                </span>
              )}
            </Card>

            <GuardianVisibilityCard />

            {asGuardian && (
              <Card>
                <h2 className="m-0 text-[15px] font-bold text-ink2">내가 보호자인 사람</h2>
                <LinkedPerson name={asGuardian.patientName} role="복약자" />
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    className="flex-1"
                    onClick={() => router.push("/guardian")}
                  >
                    복약 현황 보기
                  </Button>
                  <Button
                    variant="dangerOutline"
                    size="sm"
                    className="flex-1"
                    onClick={() =>
                      setConfirmTarget({
                        kind: "unlink",
                        linkId: asGuardian.linkId,
                        name: asGuardian.patientName,
                        role: "guardian",
                      })
                    }
                  >
                    연결 해제
                  </Button>
                </div>
              </Card>
            )}

            <Card>
              <h2 className="m-0 text-[15px] font-bold text-ink2">다른 사람의 보호자 되기</h2>
              <p className="m-0 text-[15px] text-sub">
                {asGuardian
                  ? "보호자와 복약자는 1:1로만 연결해요. 다른 사람과 연결하려면 지금 연결을 해제한 뒤 다시 연결해요."
                  : "복약자가 설정에서 확인한 초대 코드를 입력하면 그 사람의 보호자가 돼요."}
              </p>
              <TextField
                id="inviteCode"
                label="받은 초대 코드"
                placeholder="예: AB12CD34"
                autoCapitalize="characters"
                autoComplete="off"
                maxLength={12}
                value={codeInput}
                error={connectError}
                onChange={(event) => {
                  setCodeInput(event.target.value);
                  setConnectError("");
                }}
              />
              <Button
                size="sm"
                disabled={!codeInput.trim() || connectMutation.isPending}
                onClick={handleConnect}
              >
                {connectMutation.isPending ? "연결하는 중이에요" : "연결하기"}
              </Button>
            </Card>
          </>
        )}
      </ScreenBody>

      <ConfirmModal
        isOpen={confirmTarget?.kind === "newCode"}
        title="새 초대 코드를 만들까요?"
        description="지금 코드는 더 이상 쓸 수 없어요. 이미 연결된 보호자는 그대로예요."
        confirmLabel={createCodeMutation.isPending ? "만드는 중이에요" : "새로 만들기"}
        isPending={createCodeMutation.isPending}
        onConfirm={handleConfirm}
        onCancel={() => setConfirmTarget(null)}
      />
      <ConfirmModal
        isOpen={confirmTarget?.kind === "unlink"}
        title={`${confirmTarget?.name ?? ""} 님과 연결을 해제할까요?`}
        description={
          confirmTarget?.role === "patient"
            ? `${confirmTarget?.name ?? ""} 님이 더 이상 내 복약 현황을 볼 수 없고, 보호자 알림도 가지 않아요.`
            : `${confirmTarget?.name ?? ""} 님의 복약 현황을 더 이상 볼 수 없고, 보호자 알림도 받지 않아요.`
        }
        confirmLabel={disconnectMutation.isPending ? "해제하는 중이에요" : "연결 해제"}
        tone="danger"
        isPending={disconnectMutation.isPending}
        onConfirm={handleConfirm}
        onCancel={() => setConfirmTarget(null)}
      />
    </>
  );
}

function LinkedPerson({ name, role }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="font-bold">
        {name} <span className="font-normal text-sub">({role})</span>
      </span>
      <Tag tone="green" className="self-center">
        연결됨
      </Tag>
    </div>
  );
}
