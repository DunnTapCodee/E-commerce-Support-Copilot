import React, { useRef, useState } from 'react';
import {
  ChatMessage,
  ConversationSession,
  CustomerProfile,
  RetrievedDocument,
} from '../../types';
import { MOCK_CUSTOMERS } from './constants';
import { useResizablePanels } from './hooks/useResizablePanels';
import { useSessionPollingSync } from './hooks/useSessionPollingSync';
import { useCopilotInference } from './hooks/useCopilotInference';
import { useOrderQuickApproval } from './hooks/useOrderQuickApproval';
import { CustomerSessionSidebar } from './components/CustomerSessionSidebar';
import { ConversationStreamPanel } from './components/ConversationStreamPanel';
import { CopilotWorkbenchPanel } from './components/CopilotWorkbenchPanel';
import { PolicyViewerModal } from './components/PolicyViewerModal';

export type { ChatMessage, CustomerProfile, ConversationSession };
export { MOCK_CUSTOMERS };

interface ChatViewProps {
  selectedStaffId?: string;
  selectedStaffName?: string;
  initialCustomerId?: string;
  initialSessionId?: string;
}

export const ChatView: React.FC<ChatViewProps> = ({
  selectedStaffId,
  selectedStaffName,
  initialCustomerId,
  initialSessionId,
}) => {
  const [inputQuery, setInputQuery] = useState('');
  const [chatInputMode, setChatInputMode] = useState<'staff_reply' | 'simulate_customer'>('simulate_customer');
  const [autoTriggerCopilot, setAutoTriggerCopilot] = useState<boolean>(true);
  const [showOrdersDrawer, setShowOrdersDrawer] = useState<boolean>(false);
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [tempTitle, setTempTitle] = useState('');
  const [viewingPolicy, setViewingPolicy] = useState<RetrievedDocument | null>(null);
  const [copiedPolicy, setCopiedPolicy] = useState(false);
  const [showAnalysisDetails, setShowAnalysisDetails] = useState(false);
  const [draftMode, setDraftMode] = useState<'preview' | 'edit'>('preview');

  const isLoadingRef = useRef(false);
  const resizer = useResizablePanels();

  const sessionSync = useSessionPollingSync({
    selectedStaffId,
    initialCustomerId,
    initialSessionId,
    draftMode,
    isLoading: isLoadingRef.current,
  });

  const inference = useCopilotInference({
    selectedCustomerId: sessionSync.selectedCustomerId,
    currentCustomer: sessionSync.currentCustomer,
    activeSession: sessionSync.activeSession,
    setSessionsByCustomer: sessionSync.setSessionsByCustomer,
  });

  isLoadingRef.current = inference.isLoading;

  const orderApproval = useOrderQuickApproval({
    selectedCustomerId: sessionSync.selectedCustomerId,
    selectedStaffName,
    activeSession: sessionSync.activeSession,
    setSessionsByCustomer: sessionSync.setSessionsByCustomer,
    setCustomerOrders: sessionSync.setCustomerOrders,
  });

  const messages = sessionSync.activeSession?.messages || [];
  const copilotResponse = sessionSync.activeSession?.copilotResponse;
  const editedDraft = sessionSync.activeSession?.editedDraft || '';
  const hasPendingCopilot = Boolean(
    copilotResponse ||
      editedDraft.trim() ||
      (sessionSync.activeSession?.pendingDrafts && sessionSync.activeSession.pendingDrafts.length > 0)
  );
  const isSessionGenerating =
    inference.isLoading ||
    Boolean(
      sessionSync.activeSession &&
        inference.inFlightSessionsRef.current.has(sessionSync.activeSession.sessionId)
    );

  const lastMessage = messages[messages.length - 1];
  const hasUnrespondedCustomerMsg =
    lastMessage?.role === 'customer' ||
    lastMessage?.role === 'acknowledgement' ||
    Boolean(lastMessage?.isAcknowledgement);

  const handleOpenPolicyDoc = (docId: string, citations?: RetrievedDocument[]) => {
    const cleanId = docId.replace(/[\[\]\(\)]/g, '').trim().toUpperCase();
    const found =
      citations?.find((c) => c.doc_id.toUpperCase() === cleanId) ||
      copilotResponse?.citations?.find((c) => c.doc_id.toUpperCase() === cleanId) ||
      sessionSync.allPolicies.find((p) => p.doc_id.toUpperCase() === cleanId);

    setViewingPolicy(
      found || {
        doc_id: cleanId,
        title: `Văn bản quy định [${cleanId}]`,
        content: `Tài liệu chính sách ${cleanId} của sàn thương mại điện tử Tiki.`,
        version: '2.0',
        is_active: true,
        policy_type: 'permanent',
        tags: [cleanId],
      }
    );
  };

  const handleCopyPolicy = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedPolicy(true);
    setTimeout(() => setCopiedPolicy(false), 2000);
  };

  return (
    <div
      ref={resizer.containerRef}
      className="flex flex-col lg:flex-row h-[calc(100vh-135px)] w-full overflow-hidden select-text gap-0 relative"
    >
      <CustomerSessionSidebar
        width={resizer.leftWidth}
        selectedStaffId={selectedStaffId}
        allCustomers={sessionSync.allCustomers}
        displayedCustomers={sessionSync.displayedCustomers}
        selectedCustomerId={sessionSync.selectedCustomerId}
        currentCustomer={sessionSync.currentCustomer}
        filterByStaff={sessionSync.filterByStaff}
        onToggleFilterByStaff={() => sessionSync.setFilterByStaff((v) => !v)}
        onSelectCustomer={sessionSync.handleSelectCustomer}
        customerActivity={sessionSync.customerActivity}
        customerOrders={sessionSync.customerOrders}
        showOrdersDrawer={showOrdersDrawer}
        onToggleOrdersDrawer={() => setShowOrdersDrawer((v) => !v)}
        currentSessions={sessionSync.currentSessions}
        activeSessionId={sessionSync.activeSessionId}
        onSelectSession={sessionSync.setActiveSessionId}
        onCreateNewSession={sessionSync.handleCreateNewSession}
        onDeleteSession={sessionSync.handleDeleteSession}
        editingSessionId={editingSessionId}
        tempTitle={tempTitle}
        onChangeTempTitle={setTempTitle}
        onStartRename={(s, e) => {
          e.stopPropagation();
          setEditingSessionId(s.sessionId);
          setTempTitle(s.title);
        }}
        onSaveRename={(sid, e) => {
          if (e) e.preventDefault();
          sessionSync.handleSaveRename(sid, tempTitle);
          setEditingSessionId(null);
        }}
        onCancelRename={() => setEditingSessionId(null)}
      />

      <div
        onMouseDown={resizer.startDragLeft}
        className="hidden lg:flex w-2.5 hover:w-2.5 items-center justify-center cursor-col-resize group z-20 transition-colors mx-0.5 select-none"
        title="Kéo sang trái/phải để mở rộng hoặc thu hẹp thanh hội thoại"
      >
        <div
          className={`w-1 rounded-full transition-all ${
            resizer.isDraggingLeft ? 'bg-blue-600 h-20' : 'bg-slate-200 group-hover:bg-blue-400 h-8 group-hover:h-14'
          }`}
        ></div>
      </div>

      <ConversationStreamPanel
        currentCustomer={sessionSync.currentCustomer}
        selectedStaffName={selectedStaffName}
        activeSession={sessionSync.activeSession}
        messages={messages}
        allPolicies={sessionSync.allPolicies}
        isSyncing={sessionSync.isSyncing}
        isLoading={inference.isLoading}
        isSessionGenerating={isSessionGenerating}
        hasPendingCopilot={hasPendingCopilot}
        hasUnrespondedCustomerMsg={hasUnrespondedCustomerMsg}
        chatInputMode={chatInputMode}
        autoTriggerCopilot={autoTriggerCopilot}
        inputQuery={inputQuery}
        onChangeChatInputMode={setChatInputMode}
        onToggleAutoTriggerCopilot={setAutoTriggerCopilot}
        onChangeInputQuery={setInputQuery}
        onSyncManual={() => sessionSync.syncSessionFromSqlite(true)}
        onSend={(e) => {
          e.preventDefault();
          inference.submitChatMessage({
            text: inputQuery,
            chatInputMode,
            autoTriggerCopilot,
            onClearInput: () => setInputQuery(''),
          });
        }}
        onManualRequestResponse={inference.handleManualRequestResponse}
        onOpenPolicyDoc={handleOpenPolicyDoc}
      />

      <div
        onMouseDown={resizer.startDragRight}
        className="hidden lg:flex w-2.5 hover:w-2.5 items-center justify-center cursor-col-resize group z-20 transition-colors mx-0.5 select-none"
        title="Kéo sang trái/phải để mở rộng hoặc thu hẹp khung làm việc Copilot"
      >
        <div
          className={`w-1 rounded-full transition-all ${
            resizer.isDraggingRight ? 'bg-blue-600 h-20' : 'bg-slate-200 group-hover:bg-blue-400 h-8 group-hover:h-14'
          }`}
        ></div>
      </div>

      <CopilotWorkbenchPanel
        width={resizer.rightWidth}
        activeSession={sessionSync.activeSession}
        currentCustomer={sessionSync.currentCustomer}
        messages={messages}
        copilotResponse={copilotResponse}
        editedDraft={editedDraft}
        hasPendingCopilot={hasPendingCopilot}
        hasUnrespondedCustomerMsg={hasUnrespondedCustomerMsg}
        isLoading={inference.isLoading}
        isSessionGenerating={isSessionGenerating}
        draftMode={draftMode}
        showAnalysisDetails={showAnalysisDetails}
        customerOrders={sessionSync.customerOrders}
        actionDecisionReason={orderApproval.actionDecisionReason}
        isDecidingOrderAction={orderApproval.isDecidingOrderAction}
        orderActionFeedback={orderApproval.orderActionFeedback}
        onChangeDraftMode={setDraftMode}
        onToggleAnalysisDetails={() => setShowAnalysisDetails((v) => !v)}
        onUpdateDraft={inference.handleUpdateDraft}
        onApproveDraft={inference.handleApproveDraft}
        onDismissDraft={inference.handleDismissDraft}
        onSelectQueuedDraft={inference.handleSelectQueuedDraft}
        onManualRequestResponse={inference.handleManualRequestResponse}
        onOpenPolicyDoc={handleOpenPolicyDoc}
        onViewPolicy={setViewingPolicy}
        onChangeActionDecisionReason={orderApproval.setActionDecisionReason}
        onDecideOrderAction={orderApproval.handleDecideOrderAction}
      />

      <PolicyViewerModal
        policy={viewingPolicy}
        copied={copiedPolicy}
        onCopy={handleCopyPolicy}
        onClose={() => setViewingPolicy(null)}
      />
    </div>
  );
};
