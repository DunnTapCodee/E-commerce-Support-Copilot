import React, { useRef, useState } from 'react';
import { apiClient } from '../../../lib/api-client';
import { extractPolicyCodes, hasReconciliationInResponse, hasUnansweredWaitingAck } from '../../../lib/chat-helpers';
import { formatSystemTime } from '../../../lib/time';
import {
  ChatMessage,
  ConversationSession,
  CustomerProfile,
  PendingDraftItem,
} from '../../../types';
import { DEFAULT_WAITING_ACK } from '../constants';

interface UseCopilotInferenceOptions {
  selectedCustomerId: string;
  currentCustomer: CustomerProfile;
  activeSession: ConversationSession | null;
  setSessionsByCustomer: React.Dispatch<React.SetStateAction<Record<string, ConversationSession[]>>>;
}

function upsertPendingDraft(
  existingQueue: PendingDraftItem[],
  newItem: PendingDraftItem
): PendingDraftItem[] {
  const matchIndex = existingQueue.findIndex(
    (d) =>
      d.interactionId === newItem.interactionId ||
      Boolean(
        d.customerQuestion &&
          newItem.customerQuestion &&
          d.customerQuestion.trim() === newItem.customerQuestion.trim()
      )
  );
  return matchIndex >= 0
    ? existingQueue.map((d, idx) => (idx === matchIndex ? newItem : d))
    : [...existingQueue, newItem];
}

export function useCopilotInference({
  selectedCustomerId,
  currentCustomer,
  activeSession,
  setSessionsByCustomer,
}: UseCopilotInferenceOptions) {
  const [isLoading, setIsLoading] = useState(false);
  const inFlightSessionsRef = useRef<Set<string>>(new Set());

  const triggerCopilotInference = async (
    queryText: string,
    currentSessionId: string,
    shouldPersistAck = false
  ) => {
    if (inFlightSessionsRef.current.has(currentSessionId)) {
      return;
    }
    inFlightSessionsRef.current.add(currentSessionId);
    setIsLoading(true);
    let streamedDraft = '';

    try {
      await apiClient.queryCopilotStream(
        queryText,
        currentSessionId,
        currentCustomer.id,
        {
          onMeta: (meta) => {
            setSessionsByCustomer((prev) => {
              const list = prev[selectedCustomerId] || [];
              return {
                ...prev,
                [selectedCustomerId]: list.map((s) => {
                  if (s.sessionId !== currentSessionId) return s;
                  return {
                    ...s,
                    copilotResponse: {
                      ...(s.copilotResponse || {}),
                      ...meta,
                      draft_text: streamedDraft || s.editedDraft,
                    },
                  };
                }),
              };
            });
          },
          onToken: (delta) => {
            streamedDraft += delta;
            setSessionsByCustomer((prev) => {
              const list = prev[selectedCustomerId] || [];
              return {
                ...prev,
                [selectedCustomerId]: list.map((s) =>
                  s.sessionId === currentSessionId ? { ...s, editedDraft: streamedDraft } : s
                ),
              };
            });
          },
          onDone: (data) => {
            const finalDraft = data.draft_text || streamedDraft;
            setSessionsByCustomer((prev) => {
              const list = prev[selectedCustomerId] || [];
              return {
                ...prev,
                [selectedCustomerId]: list.map((s) => {
                  if (s.sessionId !== currentSessionId) return s;
                  const doneResp = s.copilotResponse
                    ? {
                        ...s.copilotResponse,
                        ...data,
                        draft_text: finalDraft,
                        customer_question: queryText,
                        ...(data.guardrail_result ? { guardrail: data.guardrail_result } : {}),
                        ...(data.agent_guidance ? { agent_guidance: data.agent_guidance } : {}),
                        ...(data.components_used ? { components_used: data.components_used } : {}),
                      }
                    : null;
                  const newItem: PendingDraftItem = {
                    interactionId: data.interaction_id || doneResp?.interaction_id || `draft_${Date.now()}`,
                    customerQuestion: queryText,
                    copilotDraft: finalDraft,
                    copilotResponse: doneResp,
                  };
                  const updatedQueue = upsertPendingDraft(s.pendingDrafts || [], newItem);
                  const queueRecon = updatedQueue.some((d) => hasReconciliationInResponse(d.copilotResponse));
                  return {
                    ...s,
                    activeDraftInteractionId: s.activeDraftInteractionId || newItem.interactionId,
                    pendingDrafts: updatedQueue,
                    editedDraft: finalDraft,
                    copilotResponse: doneResp,
                    isLiveChat: Boolean(data.is_live_chat ?? doneResp?.is_live_chat ?? s.isLiveChat),
                    needsReconciliation: queueRecon || Boolean(s.needsReconciliation),
                    guardrailAction: doneResp?.guardrail?.action_type ?? s.guardrailAction,
                    predictedIntent: doneResp?.intent?.intent ?? s.predictedIntent,
                    generationMode: data.generation_mode ?? doneResp?.generation_mode ?? s.generationMode,
                  };
                }),
              };
            });
            setIsLoading(false);
          },
          onError: async (err) => {
            console.warn('Streaming failed, falling back to synchronous sendQuery:', err);
            const resp = await apiClient.sendQuery(queryText, currentSessionId, currentCustomer.id);
            setSessionsByCustomer((prev) => {
              const list = prev[selectedCustomerId] || [];
              return {
                ...prev,
                [selectedCustomerId]: list.map((s) => {
                  if (s.sessionId !== currentSessionId) return s;
                  const enriched = { ...resp, customer_question: queryText };
                  const newItem: PendingDraftItem = {
                    interactionId: resp.interaction_id,
                    customerQuestion: queryText,
                    copilotDraft: resp.draft_text || '',
                    copilotResponse: enriched,
                  };
                  const updatedQueue = upsertPendingDraft(s.pendingDrafts || [], newItem);
                  const queueRecon = updatedQueue.some((d) => hasReconciliationInResponse(d.copilotResponse));
                  return {
                    ...s,
                    activeDraftInteractionId: s.activeDraftInteractionId || newItem.interactionId,
                    pendingDrafts: updatedQueue,
                    copilotResponse: enriched,
                    editedDraft: resp.draft_text || '',
                    isLiveChat: Boolean(resp.is_live_chat ?? s.isLiveChat),
                    needsReconciliation: queueRecon || Boolean(s.needsReconciliation),
                    guardrailAction: resp.guardrail?.action_type ?? s.guardrailAction,
                    predictedIntent: resp.intent?.intent ?? s.predictedIntent,
                    generationMode: resp.generation_mode ?? s.generationMode,
                  };
                }),
              };
            });
          },
        }
      );

      if (shouldPersistAck) {
        await apiClient.saveMessage(
          currentSessionId,
          'acknowledgement',
          DEFAULT_WAITING_ACK,
          true,
          selectedCustomerId
        );
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      alert(`Không thể kết nối API Gateway: ${msg}.\nVui lòng đảm bảo các microservices đã được chạy.`);
    } finally {
      inFlightSessionsRef.current.delete(currentSessionId);
      setIsLoading(false);
    }
  };

  const handleSimulateCustomerAutoSend = async (
    userText: string,
    currentSessionId: string,
    updatedTitle: string,
    userMsg: ChatMessage,
    nowTime: string
  ) => {
    const alreadyHasAck = hasUnansweredWaitingAck(activeSession?.messages || []);
    const ackMsg: ChatMessage | null = alreadyHasAck
      ? null
      : {
          id: `ack_${Date.now()}`,
          role: 'agent',
          content: DEFAULT_WAITING_ACK,
          timestamp: nowTime,
          isAcknowledgement: true,
        };

    // Always use one unified waiting message and avoid duplicate waiting replies while awaiting staff response.
    setSessionsByCustomer((prev) => {
      const list = prev[selectedCustomerId] || [];
      const updated = list.map((s) => {
        if (s.sessionId !== currentSessionId) return s;
        return {
          ...s,
          title: updatedTitle,
          messages: ackMsg ? [...s.messages, userMsg, ackMsg] : [...s.messages, userMsg],
          updatedAt: new Date().toISOString(),
        };
      });
      const activeIdx = updated.findIndex((s) => s.sessionId === currentSessionId);
      if (activeIdx > 0) {
        const [moved] = updated.splice(activeIdx, 1);
        updated.unshift(moved);
      }
      return { ...prev, [selectedCustomerId]: updated };
    });

    await triggerCopilotInference(userText, currentSessionId, Boolean(ackMsg));
  };

  const handleManualRequestResponse = async () => {
    if (!activeSession) return;
    const currentSessionId = activeSession.sessionId;

    if (isLoading || inFlightSessionsRef.current.has(currentSessionId)) {
      return;
    }

    const recentCustomerMsgs: string[] = [];
    for (let i = activeSession.messages.length - 1; i >= 0; i--) {
      const m = activeSession.messages[i];
      if (m.role === 'customer') {
        recentCustomerMsgs.unshift(m.content);
      } else if (m.role === 'agent' && !m.isAcknowledgement) {
        break;
      }
    }

    if (recentCustomerMsgs.length === 0) return;
    const combinedQuery = recentCustomerMsgs.join(' \n ') || 'Yêu cầu hỗ trợ từ khách hàng';
    const latestCustomerMsg = recentCustomerMsgs[recentCustomerMsgs.length - 1];

    const alreadyHasPending = activeSession.pendingDrafts?.some(
      (d) =>
        (d.customerQuestion && d.customerQuestion.trim() === combinedQuery.trim()) ||
        (latestCustomerMsg && d.customerQuestion && d.customerQuestion.trim() === latestCustomerMsg.trim())
    );
    if (alreadyHasPending) {
      return;
    }

    const hasExistingAck = hasUnansweredWaitingAck(activeSession.messages);

    if (!hasExistingAck) {
      const nowTime = formatSystemTime();
      const ackMsg: ChatMessage = {
        id: `ack_${Date.now()}`,
        role: 'agent',
        content: DEFAULT_WAITING_ACK,
        timestamp: nowTime,
        isAcknowledgement: true,
      };

      setSessionsByCustomer((prev) => {
        const list = prev[selectedCustomerId] || [];
        return {
          ...prev,
          [selectedCustomerId]: list.map((s) =>
            s.sessionId === currentSessionId
              ? {
                  ...s,
                  messages: [...s.messages, ackMsg],
                  updatedAt: new Date().toISOString(),
                }
              : s
          ),
        };
      });

      apiClient.saveMessage(currentSessionId, 'acknowledgement', DEFAULT_WAITING_ACK, true, selectedCustomerId);
    }

    await triggerCopilotInference(combinedQuery, currentSessionId, false);
  };

  const handleApproveDraft = async () => {
    if (!activeSession) return;
    const finalContent = activeSession.editedDraft.trim();
    if (!finalContent) return;

    const currentSessionId = activeSession.sessionId;
    const copilotResp = activeSession.copilotResponse;
    const targetInteractionId =
      activeSession.activeDraftInteractionId || copilotResp?.interaction_id || undefined;

    const citedSet = new Set(extractPolicyCodes(finalContent));
    const activeCitations = (copilotResp?.citations || []).filter((c) =>
      citedSet.has(c.doc_id.toUpperCase())
    );

    const agentMsg: ChatMessage = {
      id: `agent_${Date.now()}`,
      role: 'agent',
      content: finalContent,
      timestamp: formatSystemTime(),
      citations: activeCitations,
      isAcknowledgement: false,
    };

    setSessionsByCustomer((prev) => {
      const list = prev[selectedCustomerId] || [];
      return {
        ...prev,
        [selectedCustomerId]: list.map((s) => {
          if (s.sessionId !== currentSessionId) return s;
          const remainingQueue = (s.pendingDrafts || []).filter((d) =>
            targetInteractionId ? d.interactionId !== targetInteractionId : false
          );
          const nextHead = remainingQueue[0] || null;
          return {
            ...s,
            messages: [...s.messages, agentMsg],
            pendingDrafts: remainingQueue,
            activeDraftInteractionId: nextHead?.interactionId || null,
            copilotResponse: nextHead?.copilotResponse || null,
            editedDraft: nextHead?.copilotDraft || '',
            isDraftDirty: false,
            updatedAt: new Date().toISOString(),
          };
        }),
      };
    });

    await apiClient.saveMessage(
      currentSessionId,
      'agent',
      finalContent,
      false,
      selectedCustomerId,
      targetInteractionId
    );

    if (copilotResp?.interaction_id) {
      try {
        await apiClient.recordAction({
          interaction_id: copilotResp.interaction_id,
          action: 'APPROVE',
          final_text: finalContent,
          handling_time_ms: 2500,
        });
      } catch (err) {
        console.warn('Record action telemetry error:', err);
      }
    }
  };

  const handleUpdateDraft = (val: string) => {
    if (!activeSession) return;
    setSessionsByCustomer((prev) => {
      const list = prev[selectedCustomerId] || [];
      return {
        ...prev,
        [selectedCustomerId]: list.map((s) =>
          s.sessionId === activeSession.sessionId
            ? { ...s, editedDraft: val, isDraftDirty: true }
            : s
        ),
      };
    });
  };

  const handleDismissDraft = () => {
    if (!activeSession) return;
    const sessId = activeSession.sessionId;
    const targetInteractionId =
      activeSession.activeDraftInteractionId ||
      activeSession.copilotResponse?.interaction_id ||
      undefined;
    setSessionsByCustomer((prev) => {
      const list = prev[selectedCustomerId] || [];
      return {
        ...prev,
        [selectedCustomerId]: list.map((s) => {
          if (s.sessionId !== sessId) return s;
          const remainingQueue = (s.pendingDrafts || []).filter((d) =>
            targetInteractionId ? d.interactionId !== targetInteractionId : false
          );
          const nextHead = remainingQueue[0] || null;
          return {
            ...s,
            pendingDrafts: remainingQueue,
            activeDraftInteractionId: nextHead?.interactionId || null,
            copilotResponse: nextHead?.copilotResponse || null,
            editedDraft: nextHead?.copilotDraft || '',
            isDraftDirty: false,
          };
        }),
      };
    });
    apiClient.clearSessionDraft(sessId, targetInteractionId);
  };

  const handleSelectQueuedDraft = (item: PendingDraftItem) => {
    if (!activeSession) return;
    const sessId = activeSession.sessionId;
    setSessionsByCustomer((prev) => {
      const list = prev[selectedCustomerId] || [];
      return {
        ...prev,
        [selectedCustomerId]: list.map((s) =>
          s.sessionId === sessId
            ? {
                ...s,
                activeDraftInteractionId: item.interactionId,
                copilotResponse: item.copilotResponse,
                editedDraft: item.copilotDraft,
                isDraftDirty: false,
              }
            : s
        ),
      };
    });
  };

  const submitChatMessage = async (params: {
    text: string;
    chatInputMode: 'staff_reply' | 'simulate_customer';
    autoTriggerCopilot: boolean;
    onClearInput: () => void;
  }) => {
    const userText = params.text.trim();
    if (!userText || isLoading || !activeSession) return;
    const currentSessionId = activeSession.sessionId;
    if (inFlightSessionsRef.current.has(currentSessionId)) return;
    const nowTime = formatSystemTime();

    if (params.chatInputMode === 'staff_reply') {
      const staffMsg: ChatMessage = {
        id: `agent_${Date.now()}`,
        role: 'agent',
        content: userText,
        timestamp: nowTime,
        isAcknowledgement: false,
      };
      setSessionsByCustomer((prev) => {
        const list = prev[selectedCustomerId] || [];
        return {
          ...prev,
          [selectedCustomerId]: list.map((s) =>
            s.sessionId === currentSessionId
              ? {
                  ...s,
                  messages: [...s.messages, staffMsg],
                  copilotResponse: null,
                  editedDraft: '',
                  updatedAt: new Date().toISOString(),
                }
              : s
          ),
        };
      });
      params.onClearInput();
      await apiClient.saveMessage(currentSessionId, 'agent', userText, false, selectedCustomerId);
      return;
    }

    const userMsg: ChatMessage = {
      id: `usr_${Date.now()}`,
      role: 'customer',
      content: userText,
      timestamp: nowTime,
    };
    const isFirstMsg = activeSession.messages.length === 0;
    const updatedTitle = isFirstMsg
      ? userText.length > 28
        ? `${userText.slice(0, 26)}...`
        : userText
      : activeSession.title;

    apiClient.saveMessage(currentSessionId, 'customer', userText, false, selectedCustomerId);
    params.onClearInput();

    if (!params.autoTriggerCopilot) {
      setSessionsByCustomer((prev) => {
        const list = prev[selectedCustomerId] || [];
        const updated = list.map((s) =>
          s.sessionId === currentSessionId
            ? {
                ...s,
                title: updatedTitle,
                messages: [...s.messages, userMsg],
                updatedAt: new Date().toISOString(),
              }
            : s
        );
        const activeIdx = updated.findIndex((s) => s.sessionId === currentSessionId);
        if (activeIdx > 0) {
          const [moved] = updated.splice(activeIdx, 1);
          updated.unshift(moved);
        }
        return { ...prev, [selectedCustomerId]: updated };
      });
      return;
    }

    await handleSimulateCustomerAutoSend(userText, currentSessionId, updatedTitle, userMsg, nowTime);
  };

  return {
    isLoading,
    inFlightSessionsRef,
    submitChatMessage,
    handleManualRequestResponse,
    handleApproveDraft,
    handleUpdateDraft,
    handleDismissDraft,
    handleSelectQueuedDraft,
  };
}
