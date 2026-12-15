"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/components/common/Toast";
import { useApiErrorRedirect } from "@/hooks/useApiErrorRedirect";
import {
  confirmChatAction,
  getChatMessages,
  rejectChatAction,
  sendChatMessage,
  startChatSession,
} from "@/lib/api/chatApi";
import { ACTION_DONE_MESSAGES, ACTION_STATUS, MESSAGES } from "./chatConstants";
import { fromHistory, fromReply, isActionExpired } from "./chatMessages";
import {
  cacheSessionInfo,
  clearStoredSession,
  getCachedSessionInfo,
  loadStoredSessionId,
  storeSessionId,
} from "./chatSession";

const HISTORY_LIMIT = 30;
const EXPIRE_TICK_MS = 15000;

// 실패해도 카드를 그대로 두고 다시 누를 수 있는 오류 (값을 고쳐서 다시 확인)
const RETRYABLE_ACTION_ERRORS = ["DOSAGE_LIMIT_EXCEEDED", "INVALID_INPUT"];

/**
 * SCR-030 상담 상태.
 * phase: restoring(CHT-03으로 다시 불러오는 중) / restoreError / home(주제 고르기) / session(주제 안 대화)
 */
export function useChatSession() {
  const queryClient = useQueryClient();
  const showToast = useToast();
  const redirectOnError = useApiErrorRedirect();

  const [phase, setPhase] = useState("restoring");
  const [session, setSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [hasMore, setHasMore] = useState(false);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [startingTopic, setStartingTopic] = useState(null);
  const [actionStates, setActionStates] = useState({});
  const [now, setNow] = useState(() => Date.now());
  // 새 메시지가 붙을 때만 늘어난다 (맨 아래로 스크롤)
  const [scrollSignal, setScrollSignal] = useState(0);

  const localIdRef = useRef(0);
  const objectUrlsRef = useRef(new Set());

  const revokeObjectUrls = useCallback(() => {
    objectUrlsRef.current.forEach((url) => URL.revokeObjectURL(url));
    objectUrlsRef.current.clear();
  }, []);

  useEffect(() => revokeObjectUrls, [revokeObjectUrls]);

  const resetToHome = useCallback(() => {
    clearStoredSession();
    revokeObjectUrls();
    setSession(null);
    setMessages([]);
    setHasMore(false);
    setActionStates({});
    setPhase("home");
  }, [revokeObjectUrls]);

  const loadHistory = useCallback(
    async (sessionId) => {
      setPhase("restoring");
      try {
        const data = await getChatMessages(sessionId, { limit: HISTORY_LIMIT });
        const { items, actionStates: restoredStates } = fromHistory(data.messages);
        const info = getCachedSessionInfo(sessionId);
        setSession({
          sessionId,
          topic: data.topic,
          greeting: info?.greeting ?? "",
          scopeNotice: info?.scopeNotice ?? "",
        });
        setMessages(items);
        setHasMore(Boolean(data.hasMore));
        setActionStates(restoredStates);
        setPhase("session");
        setScrollSignal((value) => value + 1);
      } catch (error) {
        if (redirectOnError(error)) return;
        // 없거나 보관 기간이 지난 세션 → 상담 홈에서 다시 시작
        if (error.status === 404 || error.status === 403) {
          resetToHome();
          return;
        }
        setPhase("restoreError");
      }
    },
    [redirectOnError, resetToHome],
  );

  useEffect(() => {
    const storedId = loadStoredSessionId();
    if (storedId) {
      // 마운트 때 한 번 CHT-03으로 이전 대화를 불러온다 (외부 저장소와 동기화)
      loadHistory(storedId);
    } else {
      setPhase("home");
    }
  }, [loadHistory]);

  // 카드 10분 만료를 화면에 반영하기 위한 시계
  useEffect(() => {
    if (phase !== "session") return undefined;
    const timer = setInterval(() => setNow(Date.now()), EXPIRE_TICK_MS);
    return () => clearInterval(timer);
  }, [phase]);

  const retryRestore = useCallback(() => {
    const storedId = loadStoredSessionId();
    if (storedId) loadHistory(storedId);
    else setPhase("home");
  }, [loadHistory]);

  // CHT-01
  const startTopic = useCallback(
    async (topic) => {
      if (startingTopic) return;
      setStartingTopic(topic);
      try {
        const data = await startChatSession(topic);
        // 주제를 바꾸면 이전 세션을 나간 것으로 본다 (이전 카드는 서버가 만료 처리)
        clearStoredSession();
        revokeObjectUrls();
        storeSessionId(data.sessionId);
        cacheSessionInfo(data.sessionId, {
          greeting: data.greeting,
          scopeNotice: data.scopeNotice,
        });
        setSession({
          sessionId: data.sessionId,
          topic: data.topic ?? topic,
          greeting: data.greeting ?? "",
          scopeNotice: data.scopeNotice ?? "",
        });
        setMessages([]);
        setHasMore(false);
        setActionStates({});
        setNow(Date.now());
        setPhase("session");
      } catch (error) {
        if (!redirectOnError(error)) showToast(error.message);
      } finally {
        setStartingTopic(null);
      }
    },
    [redirectOnError, revokeObjectUrls, showToast, startingTopic],
  );

  // CHT-02
  const sendMessage = useCallback(
    async ({ content, image }) => {
      if (!session || isSending) return false;
      localIdRef.current += 1;
      const localKey = `local-${localIdRef.current}`;
      let imageUrl = null;
      if (image) {
        imageUrl = URL.createObjectURL(image);
        objectUrlsRef.current.add(imageUrl);
      }
      const userMessage = {
        key: localKey,
        role: "USER",
        content,
        image,
        imageUrl,
        sendState: "sending",
        createdAt: Date.now(),
      };
      setMessages((prev) => [...prev, userMessage]);
      setIsSending(true);
      setScrollSignal((value) => value + 1);

      try {
        const data = await sendChatMessage(session.sessionId, { content, image });
        const reply = fromReply(data.reply);
        setMessages((prev) => [
          ...prev.map((message) =>
            message.key === localKey
              ? {
                  ...message,
                  key: `m${data.userMessageId}`,
                  messageId: data.userMessageId,
                  sendState: "sent",
                  image: null,
                }
              : message,
          ),
          reply,
        ]);
        if (reply.actionCard?.actionId) {
          // 같은 세션에서 새 카드가 나오면 이전 카드는 만료 (CHT-04, 12/14)
          setActionStates((prev) => {
            const next = {};
            Object.entries(prev).forEach(([actionId, state]) => {
              next[actionId] =
                state.status === ACTION_STATUS.PENDING
                  ? { ...state, status: ACTION_STATUS.EXPIRED }
                  : state;
            });
            next[reply.actionCard.actionId] = { status: ACTION_STATUS.PENDING };
            return next;
          });
        }
        setNow(Date.now());
        setScrollSignal((value) => value + 1);
      } catch (error) {
        if (redirectOnError(error)) return false;
        if (error.errorCode === "CHAT_SESSION_NOT_FOUND") {
          showToast(error.message || MESSAGES.sessionNotFound);
          resetToHome();
          return false;
        }
        // 503·시간 초과: 사용자 메시지도 저장되지 않는다 (CHT-02). [다시 보내기]를 보여준다
        const isInputError = ["INVALID_INPUT", "INVALID_IMAGE"].includes(error.errorCode);
        setMessages((prev) =>
          prev.map((message) =>
            message.key === localKey
              ? {
                  ...message,
                  sendState: "failed",
                  errorMessage: isInputError ? error.message : MESSAGES.retry,
                  canRetry: !isInputError,
                }
              : message,
          ),
        );
        setScrollSignal((value) => value + 1);
      } finally {
        setIsSending(false);
      }
      return true;
    },
    [isSending, redirectOnError, resetToHome, session, showToast],
  );

  const removeMessage = useCallback((key) => {
    setMessages((prev) => prev.filter((message) => message.key !== key));
  }, []);

  const retryMessage = useCallback(
    (key) => {
      const failed = messages.find((message) => message.key === key);
      if (!failed || isSending) return;
      removeMessage(key);
      sendMessage({ content: failed.content, image: failed.image });
    },
    [isSending, messages, removeMessage, sendMessage],
  );

  // CHT-03 이전 대화 더 보기
  const loadMore = useCallback(async () => {
    const firstId = messages.find((message) => message.messageId)?.messageId;
    if (!session || !firstId || isLoadingMore) return;
    setIsLoadingMore(true);
    try {
      const data = await getChatMessages(session.sessionId, {
        beforeId: firstId,
        limit: HISTORY_LIMIT,
      });
      const { items, actionStates: olderStates } = fromHistory(data.messages);
      setMessages((prev) => [...items, ...prev]);
      setActionStates((prev) => ({ ...olderStates, ...prev }));
      setHasMore(Boolean(data.hasMore));
    } catch (error) {
      if (!redirectOnError(error)) showToast(error.message);
    } finally {
      setIsLoadingMore(false);
    }
  }, [isLoadingMore, messages, redirectOnError, session, showToast]);

  const updateActionState = useCallback((actionId, patch) => {
    setActionStates((prev) => ({ ...prev, [actionId]: { ...prev[actionId], ...patch } }));
  }, []);

  // CHT-04
  const confirmAction = useCallback(
    async (message, { edits, extra } = {}) => {
      const { actionId, actionType } = message.actionCard;
      if (isActionExpired(message, Date.now())) {
        updateActionState(actionId, { status: ACTION_STATUS.EXPIRED });
        return;
      }
      updateActionState(actionId, { isBusy: true, errorMessage: "" });
      try {
        await confirmChatAction(actionId, { ...extra, ...(edits ? { edits } : {}) });
        updateActionState(actionId, {
          status: ACTION_STATUS.CONFIRMED,
          isBusy: false,
          note: ACTION_DONE_MESSAGES[actionType] ?? "저장했어요.",
        });
        // 오늘 화면·약 서랍·기록이 바뀌었을 수 있다
        queryClient.invalidateQueries();
      } catch (error) {
        if (redirectOnError(error)) return;
        if (error.errorCode === "ACTION_NOT_FOUND") {
          // 카드를 만든 뒤 대상이 바뀜 (미복용 처리, 약 중단·삭제, 다른 화면에서 이미 바꿈, 12/14)
          updateActionState(actionId, {
            status: ACTION_STATUS.BLOCKED,
            isBusy: false,
            note: "카드를 만든 뒤 내용이 바뀌어서 저장하지 않았어요. 필요하면 다시 말씀해 주세요.",
          });
        } else if (error.errorCode === "ACTION_ALREADY_DECIDED") {
          updateActionState(actionId, {
            status: ACTION_STATUS.EXPIRED,
            isBusy: false,
            note: error.message,
          });
        } else if (error.errorCode === "ALREADY_RECORDED") {
          updateActionState(actionId, {
            status: ACTION_STATUS.CONFIRMED,
            isBusy: false,
            note: error.message,
          });
        } else if (error.errorCode === "DRUG_NOT_CONFIRMED" || error.errorCode === "FORBIDDEN") {
          updateActionState(actionId, {
            status: ACTION_STATUS.BLOCKED,
            isBusy: false,
            note: error.message,
          });
        } else {
          updateActionState(actionId, {
            isBusy: false,
            errorMessage: RETRYABLE_ACTION_ERRORS.includes(error.errorCode)
              ? error.message
              : MESSAGES.retry,
          });
        }
      }
    },
    [queryClient, redirectOnError, updateActionState],
  );

  // CHT-05
  const rejectAction = useCallback(
    async (message) => {
      const { actionId } = message.actionCard;
      updateActionState(actionId, { isBusy: true, errorMessage: "" });
      try {
        await rejectChatAction(actionId);
        updateActionState(actionId, {
          status: ACTION_STATUS.REJECTED,
          isBusy: false,
          note: "저장하지 않았어요.",
        });
      } catch (error) {
        if (redirectOnError(error)) return;
        if (
          error.errorCode === "ACTION_ALREADY_DECIDED" ||
          error.errorCode === "ACTION_NOT_FOUND"
        ) {
          updateActionState(actionId, {
            status: ACTION_STATUS.EXPIRED,
            isBusy: false,
            note: error.message,
          });
        } else {
          updateActionState(actionId, { isBusy: false, errorMessage: MESSAGES.retry });
        }
      }
    },
    [redirectOnError, updateActionState],
  );

  return {
    phase,
    session,
    messages,
    hasMore,
    isLoadingMore,
    isSending,
    startingTopic,
    actionStates,
    now,
    scrollSignal,
    startTopic,
    goHome: resetToHome,
    retryRestore,
    sendMessage,
    retryMessage,
    removeMessage,
    loadMore,
    confirmAction,
    rejectAction,
  };
}
