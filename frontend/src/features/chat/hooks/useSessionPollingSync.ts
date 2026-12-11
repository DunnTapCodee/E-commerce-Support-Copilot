import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { apiClient } from '../../../lib/api-client';
import { sortCustomersByNewestActivity } from '../../../lib/chat-helpers';
import { formatSystemTime } from '../../../lib/time';
import {
  ConversationSession,
  CustomerActivitySummary,
  CustomerOrderRecord,
  CustomerProfile,
  CustomerProfileRecord,
  PendingDraftItem,
  RetrievedDocument,
  SessionDetailsResponse,
  SessionSummaryRecord,
} from '../../../types';
import { MOCK_CUSTOMERS } from '../constants';

interface UseSessionPollingSyncOptions {
  selectedStaffId?: string;
  initialCustomerId?: string;
  initialSessionId?: string;
  draftMode: 'preview' | 'edit';
  isLoading: boolean;
}

export function useSessionPollingSync({
  selectedStaffId,
  initialCustomerId,
  initialSessionId,
  draftMode,
  isLoading,
}: UseSessionPollingSyncOptions) {
  const [allCustomers, setAllCustomers] = useState<CustomerProfile[]>(MOCK_CUSTOMERS);
  const [filterByStaff, setFilterByStaff] = useState<boolean>(false);
  const [customerOrders, setCustomerOrders] = useState<CustomerOrderRecord[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState<string>(() => {
    return initialCustomerId || localStorage.getItem('copilot_selected_cust') || 'CUST-1100';
  });
  const [sessionsByCustomer, setSessionsByCustomer] = useState<Record<string, ConversationSession[]>>({});
  const [activeSessionId, setActiveSessionId] = useState<string>(initialSessionId || '');
  const [isSyncing, setIsSyncing] = useState(false);
  const [allPolicies, setAllPolicies] = useState<RetrievedDocument[]>([]);
  const [customerActivity, setCustomerActivity] = useState<Record<string, CustomerActivitySummary>>({});

  useEffect(() => {
    if (initialCustomerId) {
      setSelectedCustomerId(initialCustomerId);
    }
    if (initialSessionId) {
      setActiveSessionId(initialSessionId);
    }
  }, [initialCustomerId, initialSessionId]);

  useEffect(() => {
    let mounted = true;
    const loadCustomersFromDb = async () => {
      try {
        const dbCusts: CustomerProfileRecord[] = await apiClient.listCustomers();
        if (mounted && dbCusts && dbCusts.length > 0) {
          const mapped: CustomerProfile[] = dbCusts.map((c) => {
            const mockMatch = MOCK_CUSTOMERS.find((m) => m.id === c.customer_id);
            return {
              id: c.customer_id,
              name: c.name,
              phone: c.phone || mockMatch?.phone || '',
              email: c.email || undefined,
              assignedStaffId: c.assigned_staff_id || mockMatch?.assignedStaffId,
              orderId: mockMatch?.orderId,
              orderStatus: mockMatch?.orderStatus,
            };
          });
          setAllCustomers(mapped);
        }
      } catch (e) {
        console.warn('Load customers error:', e);
      }
    };
    loadCustomersFromDb();
    apiClient
      .listPolicies()
      .then((pols) => {
        if (mounted && Array.isArray(pols)) {
          setAllPolicies(pols);
        }
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, []);

  const refreshAllCustomerActivity = useCallback(async () => {
    try {
      const allSess: SessionSummaryRecord[] = await apiClient.listSessions();
      if (!Array.isArray(allSess)) return;
      const map: Record<string, CustomerActivitySummary> = {};
      for (const s of allSess) {
        const cid = s.customerId;
        if (!cid) continue;
        const updatedAt = s.updatedAt || s.createdAt || '';
        const hasDraft = Boolean(s.copilotDraft && String(s.copilotDraft).trim());
        const existing = map[cid];
        if (!existing) {
          map[cid] = {
            updatedAt,
            hasPendingDraft: hasDraft,
            isLiveChat: Boolean(s.isLiveChat),
            needsReconciliation: Boolean(s.needsReconciliation),
            needsAttention: Boolean(s.needsAttention),
            guardrailAction: s.guardrailAction ?? null,
            predictedIntent: s.predictedIntent ?? null,
            generationMode: s.generationMode ?? null,
            lastTitle: s.title || 'Hội thoại mới',
            messageCount: s.messageCount || 0,
          };
        } else {
          if (s.isLiveChat) {
            existing.isLiveChat = true;
          }
          if (s.needsReconciliation) {
            existing.needsReconciliation = true;
          }
          if (s.needsAttention) {
            existing.needsAttention = true;
          }
          if (updatedAt > existing.updatedAt) {
            existing.updatedAt = updatedAt;
            existing.lastTitle = s.title || existing.lastTitle;
            existing.guardrailAction = s.guardrailAction ?? existing.guardrailAction;
            existing.predictedIntent = s.predictedIntent ?? existing.predictedIntent;
            existing.generationMode = s.generationMode ?? existing.generationMode;
          }
          if (hasDraft) {
            existing.hasPendingDraft = true;
            existing.lastTitle = s.title || existing.lastTitle;
            existing.guardrailAction = s.guardrailAction ?? existing.guardrailAction;
            existing.predictedIntent = s.predictedIntent ?? existing.predictedIntent;
            existing.generationMode = s.generationMode ?? existing.generationMode;
          }
          existing.messageCount += s.messageCount || 0;
        }
      }
      setCustomerActivity(map);
    } catch {
      // ignore background activity refresh errors
    }
  }, []);

  useEffect(() => {
    refreshAllCustomerActivity();
  }, [refreshAllCustomerActivity]);

  const displayedCustomers = useMemo(() => {
    let base = allCustomers;
    if (filterByStaff && selectedStaffId) {
      const filtered = allCustomers.filter((c) => c.assignedStaffId === selectedStaffId);
      if (filtered.length > 0) base = filtered;
    }
    return sortCustomersByNewestActivity(base, customerActivity);
  }, [allCustomers, filterByStaff, selectedStaffId, customerActivity]);

  useEffect(() => {
    localStorage.setItem('copilot_selected_cust', selectedCustomerId);
  }, [selectedCustomerId]);

  useEffect(() => {
    if (!selectedCustomerId) return;
    let mounted = true;
    const loadOrders = async () => {
      try {
        const orders = await apiClient.getCustomerOrders(selectedCustomerId);
        if (mounted) {
          setCustomerOrders((orders as CustomerOrderRecord[]) || []);
        }
      } catch (e) {
        console.warn('Load customer orders error:', e);
      }
    };
    loadOrders();
    return () => {
      mounted = false;
    };
  }, [selectedCustomerId]);

  useEffect(() => {
    if (!selectedCustomerId) return;
    let isMounted = true;
    const loadBackendSessions = async () => {
      try {
        const dbSessions: SessionSummaryRecord[] = await apiClient.listSessions(selectedCustomerId);
        if (!isMounted) return;

        if (dbSessions && dbSessions.length > 0) {
          setSessionsByCustomer((prev) => {
            const currentList = prev[selectedCustomerId] || [];
            const existingMap = new Map<string, ConversationSession>();
            currentList.forEach((s) => existingMap.set(s.sessionId, s));

            const syncedList: ConversationSession[] = dbSessions.map((ds) => {
              const prevSess = existingMap.get(ds.sessionId);
              return {
                sessionId: ds.sessionId,
                customerId: ds.customerId,
                title: ds.title || prevSess?.title || 'Hội thoại mới',
                createdAt: ds.createdAt ? formatSystemTime(ds.createdAt) : prevSess?.createdAt || formatSystemTime(),
                updatedAt: ds.updatedAt || prevSess?.updatedAt || new Date().toISOString(),
                messages: prevSess?.messages || [],
                copilotResponse: prevSess?.copilotResponse || null,
                editedDraft: prevSess?.isDraftDirty
                  ? prevSess.editedDraft
                  : (prevSess?.editedDraft || ds.copilotDraft || ''),
                isDraftDirty: prevSess?.isDraftDirty ?? false,
                activeDraftInteractionId: prevSess?.activeDraftInteractionId ?? null,
                pendingDrafts: prevSess?.pendingDrafts,
                messageCount: ds.messageCount ?? prevSess?.messages.length ?? 0,
                isLiveChat: ds.isLiveChat ?? prevSess?.isLiveChat,
                needsReconciliation: ds.needsReconciliation ?? prevSess?.needsReconciliation,
                needsAttention: ds.needsAttention ?? prevSess?.needsAttention,
                guardrailAction: ds.guardrailAction ?? prevSess?.guardrailAction,
                predictedIntent: ds.predictedIntent ?? prevSess?.predictedIntent,
                generationMode: ds.generationMode ?? prevSess?.generationMode,
              };
            });

            return {
              ...prev,
              [selectedCustomerId]: syncedList,
            };
          });

          setActiveSessionId((curr) => {
            if (initialSessionId && dbSessions.some((s) => s.sessionId === initialSessionId)) {
              return initialSessionId;
            }
            if (curr && dbSessions.some((s) => s.sessionId === curr)) {
              return curr;
            }
            return dbSessions[0].sessionId;
          });
        } else {
          const newSessId = `sess_${Math.random().toString(36).substring(2, 9)}`;
          const newSession: ConversationSession = {
            sessionId: newSessId,
            customerId: selectedCustomerId,
            title: 'Hội thoại mới',
            createdAt: formatSystemTime(),
            updatedAt: new Date().toISOString(),
            messages: [],
            copilotResponse: null,
            editedDraft: '',
            messageCount: 0,
          };
          setSessionsByCustomer((prev) => ({
            ...prev,
            [selectedCustomerId]: [newSession],
          }));
          setActiveSessionId(newSessId);
          await apiClient.createSession(newSessId, selectedCustomerId, 'Hội thoại mới');
        }
      } catch (err) {
        console.warn('Load backend sessions error:', err);
      }
    };
    loadBackendSessions();
    return () => {
      isMounted = false;
    };
  }, [selectedCustomerId, initialSessionId]);

  const syncSessionFromSqlite = useCallback(
    async (manual = false) => {
      if (!activeSessionId || !selectedCustomerId) return;
      if (isLoading && !manual) return;
      if (manual) setIsSyncing(true);
      try {
        const [dbSessions, details]: [SessionSummaryRecord[], SessionDetailsResponse | null] = await Promise.all([
          apiClient.listSessions(selectedCustomerId),
          apiClient.getSessionDetails(activeSessionId),
        ]);
        refreshAllCustomerActivity();

        setSessionsByCustomer((prev) => {
          const currentList = prev[selectedCustomerId] || [];
          const existingMap = new Map<string, ConversationSession>();
          currentList.forEach((s) => existingMap.set(s.sessionId, s));

          let baseList = currentList;
          if (dbSessions && dbSessions.length > 0) {
            baseList = dbSessions.map((ds) => {
              const prevSess = existingMap.get(ds.sessionId);
              return {
                sessionId: ds.sessionId,
                customerId: ds.customerId,
                title: ds.title || prevSess?.title || 'Hội thoại mới',
                createdAt: ds.createdAt ? formatSystemTime(ds.createdAt) : prevSess?.createdAt || formatSystemTime(),
                updatedAt: ds.updatedAt || prevSess?.updatedAt || new Date().toISOString(),
                messages: prevSess?.messages || [],
                copilotResponse: prevSess?.copilotResponse || null,
                editedDraft: prevSess?.isDraftDirty
                  ? prevSess.editedDraft
                  : (prevSess?.editedDraft || ds.copilotDraft || ''),
                isDraftDirty: prevSess?.isDraftDirty ?? false,
                activeDraftInteractionId: prevSess?.activeDraftInteractionId ?? null,
                pendingDrafts: prevSess?.pendingDrafts,
                messageCount: ds.messageCount ?? prevSess?.messages.length ?? 0,
                isLiveChat: ds.isLiveChat ?? prevSess?.isLiveChat,
                needsReconciliation: ds.needsReconciliation ?? prevSess?.needsReconciliation,
                needsAttention: ds.needsAttention ?? prevSess?.needsAttention,
                guardrailAction: ds.guardrailAction ?? prevSess?.guardrailAction,
                predictedIntent: ds.predictedIntent ?? prevSess?.predictedIntent,
                generationMode: ds.generationMode ?? prevSess?.generationMode,
              };
            });
          }

          if (details) {
            const pendingQueue: PendingDraftItem[] = Array.isArray(details.pendingDrafts)
              ? details.pendingDrafts
              : [];
            baseList = baseList.map((s) => {
              if (s.sessionId === activeSessionId) {
                if (pendingQueue.length > 0) {
                  const locked = s.activeDraftInteractionId
                    ? pendingQueue.find((d) => d.interactionId === s.activeDraftInteractionId)
                    : undefined;
                  const activeItem = locked || pendingQueue[0];
                  const isSameLocked = Boolean(
                    locked && s.activeDraftInteractionId === activeItem.interactionId
                  );
                  const preserveLocalEdit =
                    isSameLocked && (Boolean(s.isDraftDirty) || draftMode === 'edit' || Boolean(s.editedDraft?.trim()));
                  const nextDraft = preserveLocalEdit ? s.editedDraft : activeItem.copilotDraft;
                  const nextResp =
                    isSameLocked && s.copilotResponse
                      ? s.copilotResponse
                      : (activeItem.copilotResponse ?? details.copilotResponse ?? s.copilotResponse);
                  return {
                    ...s,
                    title: details.title || s.title,
                    messages: Array.isArray(details.messages) ? details.messages : s.messages,
                    pendingDrafts: pendingQueue,
                    activeDraftInteractionId: activeItem.interactionId,
                    editedDraft: nextDraft,
                    isDraftDirty: preserveLocalEdit ? Boolean(s.isDraftDirty) : false,
                    copilotResponse: nextResp,
                    isLiveChat: details.isLiveChat ?? s.isLiveChat,
                    needsReconciliation: details.needsReconciliation ?? s.needsReconciliation,
                    needsAttention: details.needsAttention ?? s.needsAttention,
                    messageCount: Array.isArray(details.messages) ? details.messages.length : s.messageCount,
                  };
                }
                const preserveLegacyEdit = Boolean(s.isDraftDirty) || (draftMode === 'edit' && Boolean(s.editedDraft));
                const nextDraft = preserveLegacyEdit
                  ? s.editedDraft
                  : details.copilotDraft !== undefined
                    ? details.copilotDraft
                    : s.editedDraft;
                return {
                  ...s,
                  title: details.title || s.title,
                  messages: Array.isArray(details.messages) ? details.messages : s.messages,
                  pendingDrafts: [],
                  activeDraftInteractionId: null,
                  editedDraft: nextDraft,
                  isDraftDirty: preserveLegacyEdit ? Boolean(s.isDraftDirty) : false,
                  copilotResponse:
                    details.copilotResponse !== undefined ? details.copilotResponse : s.copilotResponse,
                  isLiveChat: details.isLiveChat ?? s.isLiveChat,
                  needsReconciliation: details.needsReconciliation ?? s.needsReconciliation,
                  needsAttention: details.needsAttention ?? s.needsAttention,
                  messageCount: Array.isArray(details.messages) ? details.messages.length : s.messageCount,
                };
              }
              return s;
            });
          }

          return {
            ...prev,
            [selectedCustomerId]: baseList,
          };
        });
      } catch (err) {
        console.warn('Sync session history error:', err);
      } finally {
        if (manual) setIsSyncing(false);
      }
    },
    [activeSessionId, selectedCustomerId, isLoading, draftMode, refreshAllCustomerActivity]
  );

  useEffect(() => {
    if (!activeSessionId || !selectedCustomerId) return;
    syncSessionFromSqlite(false);
    const timer = setInterval(() => {
      syncSessionFromSqlite(false);
    }, 2500);
    return () => clearInterval(timer);
  }, [activeSessionId, selectedCustomerId, syncSessionFromSqlite]);

  const currentCustomer =
    allCustomers.find((c) => c.id === selectedCustomerId) ||
    MOCK_CUSTOMERS.find((c) => c.id === selectedCustomerId) ||
    allCustomers[0] ||
    MOCK_CUSTOMERS[0];

  const currentSessions = sessionsByCustomer[selectedCustomerId] || [];

  const activeSession =
    currentSessions.find((s) => s.sessionId === activeSessionId) ||
    currentSessions[0] ||
    null;

  const handleSelectCustomer = (customerId: string) => {
    setSelectedCustomerId(customerId);
    const existing = sessionsByCustomer[customerId] || [];
    if (existing.length > 0) {
      setActiveSessionId(existing[0].sessionId);
    } else {
      setActiveSessionId('');
    }
  };

  const handleCreateNewSession = () => {
    const newSessId = `sess_${Math.random().toString(36).substring(2, 9)}`;
    const count = (sessionsByCustomer[selectedCustomerId] || []).length + 1;
    const title = `Hội thoại #${count}`;
    const newSession: ConversationSession = {
      sessionId: newSessId,
      customerId: selectedCustomerId,
      title,
      createdAt: formatSystemTime(),
      updatedAt: new Date().toISOString(),
      messages: [],
      copilotResponse: null,
      editedDraft: '',
    };

    setSessionsByCustomer((prev) => ({
      ...prev,
      [selectedCustomerId]: [newSession, ...(prev[selectedCustomerId] || [])],
    }));
    setActiveSessionId(newSessId);
    apiClient.createSession(newSessId, selectedCustomerId, title);
  };

  const handleDeleteSession = (sessionIdToDelete: string, e: React.MouseEvent) => {
    e.stopPropagation();
    apiClient.deleteSession(sessionIdToDelete);

    const remaining = (sessionsByCustomer[selectedCustomerId] || []).filter(
      (s) => s.sessionId !== sessionIdToDelete
    );

    if (remaining.length === 0) {
      const newSessId = `sess_${Math.random().toString(36).substring(2, 9)}`;
      const newSession: ConversationSession = {
        sessionId: newSessId,
        customerId: selectedCustomerId,
        title: 'Hội thoại mới',
        createdAt: formatSystemTime(),
        updatedAt: new Date().toISOString(),
        messages: [],
        copilotResponse: null,
        editedDraft: '',
      };
      setSessionsByCustomer((prev) => ({
        ...prev,
        [selectedCustomerId]: [newSession],
      }));
      setActiveSessionId(newSessId);
      apiClient.createSession(newSessId, selectedCustomerId, 'Hội thoại mới');
    } else {
      setSessionsByCustomer((prev) => ({
        ...prev,
        [selectedCustomerId]: remaining,
      }));
      if (activeSessionId === sessionIdToDelete) {
        setActiveSessionId(remaining[0].sessionId);
      }
    }
  };

  const handleSaveRename = (sessionId: string, newTitle: string) => {
    const finalTitle = newTitle.trim();
    if (!finalTitle) return;
    setSessionsByCustomer((prev) => {
      const list = prev[selectedCustomerId] || [];
      return {
        ...prev,
        [selectedCustomerId]: list.map((s) => (s.sessionId === sessionId ? { ...s, title: finalTitle } : s)),
      };
    });
    apiClient.updateSessionTitle(sessionId, finalTitle);
  };

  return {
    allCustomers,
    displayedCustomers,
    filterByStaff,
    setFilterByStaff,
    customerOrders,
    setCustomerOrders,
    selectedCustomerId,
    sessionsByCustomer,
    setSessionsByCustomer,
    activeSessionId,
    setActiveSessionId,
    isSyncing,
    allPolicies,
    customerActivity,
    currentCustomer,
    currentSessions,
    activeSession,
    syncSessionFromSqlite,
    handleSelectCustomer,
    handleCreateNewSession,
    handleDeleteSession,
    handleSaveRename,
  };
}
