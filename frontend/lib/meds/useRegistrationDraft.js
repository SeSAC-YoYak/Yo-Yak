"use client";

import { useCallback, useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteRegistrationDraft,
  getRegistrationDraft,
  saveRegistrationDraft,
} from "@/lib/api/registrationApi";

export function draftQueryKey(targetUserId) {
  return ["registrationDraft", targetUserId ?? "self"];
}

// REG-02 작성 중 등록. data는 draft 객체 또는 null
export function useRegistrationDraft(targetUserId, { enabled = true } = {}) {
  return useQuery({
    queryKey: draftQueryKey(targetUserId),
    queryFn: () => getRegistrationDraft(targetUserId),
    select: (data) => data?.draft ?? null,
    staleTime: 30000,
    enabled,
  });
}

// REG-03 저장. 성공하면 캐시의 draft도 바꿔서 다음 화면이 바로 읽게 한다.
export function useSaveDraft(targetUserId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input) => saveRegistrationDraft({ targetUserId, ...input }),
    onSuccess: (data, input) => {
      queryClient.setQueryData(draftQueryKey(targetUserId), (prev) => ({
        draft: {
          ...(prev?.draft ?? {}),
          targetUserId,
          draftSource: input.draftSource,
          currentStep: input.currentStep,
          draftJson: input.draftJson,
          draftId: data?.draftId ?? prev?.draft?.draftId,
          expiresAt: data?.expiresAt ?? prev?.draft?.expiresAt,
        },
      }));
    },
  });
}

// REG-04 삭제. 캐시도 비운다.
export function useDeleteDraft(targetUserId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (draftId) => deleteRegistrationDraft(draftId),
    onSettled: () => {
      queryClient.setQueryData(draftQueryKey(targetUserId), { draft: null });
    },
  });
}

const AUTOSAVE_DELAY_MS = 1200;

/**
 * 값을 바꿀 때 디바운스 저장 (REG-03 호출 시점: 화면을 넘길 때, 값을 바꿀 때)
 * payload가 바뀔 때만 저장하고, 처음 그린 값은 저장하지 않는다.
 * 돌려주는 stopAutosave()는 화면을 넘기는 저장·등록(MED-02) 직전에 불러서,
 * 늦게 도착한 자동 저장이 단계를 되돌리거나 지워진 작성 중 등록을 다시 만들지 않게 한다.
 */
export function useDraftAutosave(saveDraft, payload, { enabled = true } = {}) {
  const serialized = JSON.stringify(payload);
  const lastSavedRef = useRef(serialized);
  const saveRef = useRef(saveDraft);
  const timerRef = useRef(null);
  const isStoppedRef = useRef(false);

  useEffect(() => {
    saveRef.current = saveDraft;
  }, [saveDraft]);

  useEffect(() => {
    if (!enabled || isStoppedRef.current || serialized === lastSavedRef.current) {
      return undefined;
    }
    timerRef.current = setTimeout(() => {
      lastSavedRef.current = serialized;
      // 자동 저장 실패는 화면을 막지 않는다. 화면을 넘길 때 다시 저장한다.
      saveRef.current(JSON.parse(serialized));
    }, AUTOSAVE_DELAY_MS);
    return () => clearTimeout(timerRef.current);
  }, [serialized, enabled]);

  return useCallback(() => {
    isStoppedRef.current = true;
    clearTimeout(timerRef.current);
  }, []);
}
