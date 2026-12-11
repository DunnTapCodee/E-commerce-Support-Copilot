import {
  GatewayResponse,
  PolicyAuditLogEntry,
  PolicyFilterResult,
  RetrievedDocument,
  SessionSummaryRecord,
} from '../types';

const RAW_API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
export const API_BASE = `${RAW_API_BASE_URL}/api/v1/copilot`;

export function getResolvedApiBaseDisplay(): string {
  if (RAW_API_BASE_URL) {
    return `${RAW_API_BASE_URL}/api/v1/copilot`;
  }
  if (typeof window !== 'undefined') {
    return `${window.location.origin}/api/v1/copilot (proxy)`;
  }
  return '/api/v1/copilot';
}

export const apiClient = {
  // Fast Buffer Acknowledgement (< 50ms)
  async getFastAck(query: string, sessionId: string, customerId?: string): Promise<{ customer_acknowledgement: string; intent: string }> {
    try {
      const res = await fetch(`${API_BASE}/fast_ack`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, session_id: sessionId, customer_id: customerId }),
      });
      if (res.ok) {
        return await res.json();
      }
    } catch (err) {
      console.warn('Fast ack fetch error, using local fallback:', err);
    }
    return {
      customer_acknowledgement: 'Dạ em đã ghi nhận thông tin của anh/chị và đang kiểm tra hỗ trợ ngay đây ạ! Quý khách đợi em trong giây lát nhé.',
      intent: 'general_inquiry',
    };
  },

  // Persistent Session & Turn Management in SQLite
  async listSessions(customerId?: string): Promise<SessionSummaryRecord[]> {
    try {
      const url = customerId ? `${API_BASE}/sessions?customer_id=${customerId}` : `${API_BASE}/sessions`;
      const res = await fetch(url);
      if (res.ok) {
        return await res.json();
      }
    } catch (err) {
      console.warn('List sessions error:', err);
    }
    return [];
  },

  async getSessionDetails(sessionId: string): Promise<any | null> {
    try {
      const res = await fetch(`${API_BASE}/session/${sessionId}/details`);
      if (res.ok) {
        return await res.json();
      }
    } catch (err) {
      console.warn('Get session details error:', err);
    }
    return null;
  },

  async createSession(sessionId: string, customerId: string, title?: string): Promise<void> {
    try {
      await fetch(`${API_BASE}/session`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, customer_id: customerId, title: title || 'Hội thoại mới' }),
      });
    } catch (err) {
      console.warn('Create session error:', err);
    }
  },

  async deleteSession(sessionId: string): Promise<void> {
    try {
      await fetch(`${API_BASE}/session/${sessionId}`, { method: 'DELETE' });
    } catch (err) {
      console.warn('Delete session error:', err);
    }
  },

  async updateSessionTitle(sessionId: string, title: string): Promise<void> {
    try {
      await fetch(`${API_BASE}/session/${sessionId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title }),
      });
    } catch (err) {
      console.warn('Update session title error:', err);
    }
  },

  async clearSessionDraft(sessionId: string, interactionId?: string): Promise<void> {
    try {
      await fetch(`${API_BASE}/session/${sessionId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          clear_draft: true,
          ...(interactionId ? { interaction_id: interactionId } : {}),
        }),
      });
    } catch (err) {
      console.warn('Clear session draft error:', err);
    }
  },

  async toggleHandover(sessionId: string, isLiveChat: boolean, agentId = 'agent_01'): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/handover`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, is_live_chat: isLiveChat, agent_id: agentId }),
      });
      return res.ok;
    } catch (err) {
      console.warn('Toggle handover error:', err);
      return false;
    }
  },

  async saveMessage(
    sessionId: string,
    role: string,
    content: string,
    isAcknowledgement?: boolean,
    customerId?: string,
    interactionId?: string
  ): Promise<void> {
    try {
      await fetch(`${API_BASE}/message`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          customer_id: customerId,
          role,
          content,
          is_acknowledgement: Boolean(isAcknowledgement),
          ...(interactionId ? { interaction_id: interactionId } : {}),
        }),
      });
    } catch (err) {
      console.warn('Save message error:', err);
    }
  },

  // Chat & Copilot Ingress
  async sendQuery(query: string, sessionId: string, customerId?: string): Promise<GatewayResponse> {
    const res = await fetch(`${API_BASE}/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        session_id: sessionId,
        customer_id: customerId,
      }),
    });
    if (!res.ok) {
      throw new Error(`Gateway Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async queryCopilotStream(
    query: string,
    sessionId: string,
    customerId: string | undefined,
    callbacks: {
      onMeta?: (meta: any) => void;
      onToken?: (token: string) => void;
      onDone?: (data: Pick<GatewayResponse, 'draft_text'> & Partial<Pick<GatewayResponse,
        'interaction_id' | 'guardrail' | 'agent_guidance' | 'components_used' | 'generation_mode' | 'pending_action' | 'is_live_chat'>> & {
        guardrail_result?: GatewayResponse['guardrail'];
      }) => void;
      onError?: (err: any) => void;
    }
  ): Promise<void> {
    try {
      const res = await fetch(`${API_BASE}/query_stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query,
          session_id: sessionId,
          customer_id: customerId,
        }),
      });

      if (!res.ok || !res.body) {
        throw new Error(`Stream Error (${res.status}): ${await res.text()}`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        let currentEvent = '';
        for (const line of lines) {
          const trimmed = line.trim();
          if (trimmed.startsWith('event:')) {
            currentEvent = trimmed.slice(6).trim();
          } else if (trimmed.startsWith('data:')) {
            const dataStr = trimmed.slice(5).trim();
            if (!dataStr) continue;
            try {
              const parsed = JSON.parse(dataStr);
              if (currentEvent === 'meta' || parsed.type === 'meta') {
                callbacks.onMeta?.(parsed);
              } else if (currentEvent === 'token' || parsed.type === 'token') {
                callbacks.onToken?.(parsed.delta || '');
              } else if (currentEvent === 'done' || parsed.type === 'done') {
                callbacks.onDone?.(parsed);
              }
            } catch (jsonErr) {
              console.warn('SSE JSON parse error:', jsonErr, dataStr);
            }
          }
        }
      }
    } catch (err) {
      if (callbacks.onError) {
        callbacks.onError(err);
      } else {
        throw err;
      }
    }
  },

  async recordAction(payload: {
    interaction_id: string;
    action: 'APPROVE' | 'EDIT' | 'REJECT' | 'ESCALATE';
    final_text?: string;
    agent_notes?: string;
    handling_time_ms?: number;
  }): Promise<void> {
    await fetch(`${API_BASE}/action`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },

  // Document & Policy Lifecycle (Proxied through Gateway to Document Service)
  async filterPolicy(rawText: string, suggestedCategory?: string): Promise<PolicyFilterResult> {
    const res = await fetch(`${API_BASE}/policy/filter`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        raw_text: rawText,
        suggested_category: suggestedCategory,
      }),
    });
    if (!res.ok) {
      throw new Error(`Filter Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async filterPolicyBulk(rawText: string, suggestedCategory?: string): Promise<PolicyFilterResult[]> {
    const res = await fetch(`${API_BASE}/policy/filter-bulk`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        raw_text: rawText,
        suggested_category: suggestedCategory,
      }),
    });
    if (!res.ok) {
      throw new Error(`Bulk Filter Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async parseDocumentFile(file: File): Promise<{ filename: string; text: string; size: number }> {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(`${API_BASE}/policy/parse-file`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      throw new Error(`Parse File Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async createPolicy(policy: RetrievedDocument, reason?: string, staffId?: string): Promise<RetrievedDocument> {
    const res = await fetch(`${API_BASE}/policy/create`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        policy,
        performed_by: staffId || 'Nhân viên CSKH (Web)',
        updated_by_staff_id: staffId,
        reason: reason || 'Tạo mới qua Web UI',
      }),
    });
    if (!res.ok) {
      throw new Error(`Create Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async listPolicies(): Promise<RetrievedDocument[]> {
    const res = await fetch(`${API_BASE}/policies`);
    if (!res.ok) {
      throw new Error(`List Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async updatePolicy(docId: string, updates: Partial<RetrievedDocument>, staffId?: string): Promise<RetrievedDocument> {
    const res = await fetch(`${API_BASE}/policies/${docId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...updates,
        performed_by: staffId || 'Nhân viên CSKH (Web)',
        updated_by_staff_id: staffId,
      }),
    });
    if (!res.ok) {
      throw new Error(`Update Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async deletePolicy(docId: string, staffId?: string): Promise<void> {
    const query = staffId ? `?performed_by=${encodeURIComponent(staffId)}` : '';
    const res = await fetch(`${API_BASE}/policies/${docId}${query}`, {
      method: 'DELETE',
    });
    if (!res.ok) {
      throw new Error(`Delete Error (${res.status}): ${await res.text()}`);
    }
  },

  async listAuditLogs(): Promise<PolicyAuditLogEntry[]> {
    const res = await fetch(`${API_BASE}/policies/audit-logs`);
    if (!res.ok) {
      throw new Error(`Audit Logs Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async rollbackPolicy(logId: string): Promise<RetrievedDocument> {
    const res = await fetch(`${API_BASE}/policies/rollback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        log_id: logId,
        performed_by: 'Nhân viên CSKH (Rollback)',
        reason: `Hoàn tác qua Web UI theo Log ID ${logId}`,
      }),
    });
    if (!res.ok) {
      throw new Error(`Rollback Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async syncActiveStatus(): Promise<any> {
    const res = await fetch(`${API_BASE}/policies/sync-active-status`, {
      method: 'POST',
    });
    if (!res.ok) {
      throw new Error(`Sync Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async getStats(): Promise<any> {
    const res = await fetch(`${API_BASE}/stats`);
    if (!res.ok) {
      throw new Error(`Stats Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async getEvaluationSummary(): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/summary`);
    if (!res.ok) {
      throw new Error(`Evaluation Summary Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runLiveEvaluation(): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/run`, {
      method: 'POST',
    });
    if (!res.ok) {
      throw new Error(`Run Evaluation Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async probeEvaluation(query: string, customerId = 'demo-customer'): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/probe`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, customer_id: customerId }),
    });
    if (!res.ok) {
      throw new Error(`Probe Evaluation Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async getTier1Evaluation(dataset: string = 'human_100'): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/tier1?dataset=${encodeURIComponent(dataset)}`);
    if (!res.ok) {
      throw new Error(`Tier-1 Evaluation Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runTier1Evaluation(dataset: string = 'human_100'): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/tier1/run?dataset=${encodeURIComponent(dataset)}`, {
      method: 'POST',
    });
    if (!res.ok) {
      throw new Error(`Run Tier-1 Evaluation Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async getPairwiseNluComparison(params: {
    modelA?: string;
    modelB?: string;
    dataset?: string;
    commonIntentsOnly?: boolean;
  }): Promise<any> {
    const qs = new URLSearchParams();
    if (params.modelA) qs.set('model_a', params.modelA);
    if (params.modelB) qs.set('model_b', params.modelB);
    qs.set('dataset', params.dataset || 'human_100');
    qs.set('common_intents_only', String(params.commonIntentsOnly ?? true));
    const res = await fetch(`${API_BASE}/evaluation/nlu/compare?${qs.toString()}`);
    if (!res.ok) {
      throw new Error(`Pairwise NLU Comparison Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async getE2eEvaluation(): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/e2e`);
    if (!res.ok) {
      throw new Error(`E2E Evaluation Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runE2eEvaluation(): Promise<any> {
    const res = await fetch(`${API_BASE}/evaluation/e2e/run`, {
      method: 'POST',
    });
    if (!res.ok) {
      throw new Error(`Run E2E Evaluation Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runTestingItem(itemId: string): Promise<any> {
    const res = await fetch(`${API_BASE}/testing/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id: itemId }),
    });
    if (!res.ok) {
      throw new Error(`Run Testing Item Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runTestingGroup(groupId: string): Promise<any> {
    const res = await fetch(`${API_BASE}/testing/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ group_id: groupId }),
    });
    if (!res.ok) {
      throw new Error(`Run Testing Group Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runAllOfflineTesting(): Promise<any> {
    const res = await fetch(`${API_BASE}/testing/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_all: true }),
    });
    if (!res.ok) {
      throw new Error(`Run All Testing Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  async runTestingNode(nodeId: string): Promise<any> {
    const res = await fetch(`${API_BASE}/testing/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ node_id: nodeId }),
    });
    if (!res.ok) {
      throw new Error(`Run Testing Node Error (${res.status}): ${await res.text()}`);
    }
    return res.json();
  },

  // Role-Based Access & Entities (Staff & Customer)
  async listStaff(): Promise<Array<{ staff_id: string; name: string; email: string; role: string; department: string }>> {
    try {
      const res = await fetch(`${API_BASE}/staff`);
      if (res.ok) {
        const data = await res.json();
        return data.staff || [];
      }
    } catch (err) {
      console.warn('List staff error:', err);
    }
    return [];
  },

  async listCustomers(assignedStaffId?: string): Promise<Array<{
    customer_id: string;
    name: string;
    phone?: string;
    email?: string;
    assigned_staff_id?: string;
    assigned_staff_name?: string;
  }>> {
    try {
      const url = assignedStaffId
        ? `${API_BASE}/customers?assigned_staff_id=${encodeURIComponent(assignedStaffId)}`
        : `${API_BASE}/customers`;
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        return data.customers || [];
      }
    } catch (err) {
      console.warn('List customers error:', err);
    }
    return [];
  },

  async getCustomerOrders(customerId: string): Promise<Array<Record<string, any>>> {
    try {
      const res = await fetch(`${API_BASE}/customers/${encodeURIComponent(customerId)}/orders`);
      if (res.ok) {
        const data = await res.json();
        return data.orders || [];
      }
    } catch (err) {
      console.warn('Get customer orders error:', err);
    }
    return [];
  },

  async getCustomerOverview(customerId: string): Promise<any | null> {
    try {
      const res = await fetch(`${API_BASE}/customers/${encodeURIComponent(customerId)}/overview`);
      if (res.ok) {
        return await res.json();
      }
    } catch (err) {
      console.warn('Get customer overview error:', err);
    }
    return null;
  },

  // Dot 2: In-Chat Order Action Quick Approval
  async proposeOrderAction(proposal: Record<string, any>): Promise<any | null> {
    try {
      const res = await fetch(`${API_BASE}/orders/actions/propose`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(proposal),
      });
      if (res.ok) return await res.json();
    } catch (err) {
      console.warn('Propose order action error:', err);
    }
    return null;
  },

  async decideOrderAction(
    actionId: string,
    payload: { decision: 'APPROVE' | 'REJECT'; reason?: string; performed_by?: string }
  ): Promise<any> {
    const res = await fetch(`${API_BASE}/orders/actions/${encodeURIComponent(actionId)}/decide`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      let detail = '';
      try {
        const j = await res.json();
        detail = j.detail || '';
      } catch {
        detail = await res.text();
      }
      throw new Error(detail || `Decision failed (${res.status})`);
    }
    return res.json();
  },

  // Dot 2: Proactive Overdue Delay Agent & Incident Clustering
  async scanProactiveDelay(referenceDate?: string, minOverdueDays = 3): Promise<any> {
    const params = new URLSearchParams({ min_overdue_days: String(minOverdueDays) });
    if (referenceDate) params.set('reference_date', referenceDate);
    const res = await fetch(`${API_BASE}/proactive/delay/scan?${params.toString()}`, { method: 'POST' });
    if (!res.ok) throw new Error(`Delay scan failed (${res.status})`);
    return res.json();
  },

  async listDelayNotifications(): Promise<{ total: number; notifications: any[] }> {
    try {
      const res = await fetch(`${API_BASE}/proactive/delay/notifications`);
      if (res.ok) return await res.json();
    } catch (err) {
      console.warn('List delay notifications error:', err);
    }
    return { total: 0, notifications: [] };
  },

  async dispatchDelayNotifications(orderIds?: string[], performedBy = 'CS Staff'): Promise<any> {
    const res = await fetch(`${API_BASE}/proactive/delay/dispatch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ order_ids: orderIds, performed_by: performedBy }),
    });
    if (!res.ok) throw new Error(`Dispatch failed (${res.status})`);
    return res.json();
  },

  async getIncidentClusters(windowHours = 24, minClusterSize = 2): Promise<any> {
    try {
      const res = await fetch(
        `${API_BASE}/incidents/clusters?window_hours=${windowHours}&min_cluster_size=${minClusterSize}`
      );
      if (res.ok) return await res.json();
    } catch (err) {
      console.warn('Get incident clusters error:', err);
    }
    return { clusters: [], widespread_count: 0, recent_broadcasts: [] };
  },

  async broadcastIncident(payload: {
    cluster_id: string;
    issue_topic: string;
    message_text: string;
    performed_by?: string;
  }): Promise<any> {
    const res = await fetch(`${API_BASE}/incidents/broadcast`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`Broadcast failed (${res.status})`);
    return res.json();
  },

  // Group 5: Live Auto Fault Scanner, Multi-Fault Injection & Recovery Ops
  async runLiveOpsScan(): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/live-scan`);
    if (!res.ok) throw new Error(`Live scan failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async getRuntimeFaults(): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/faults`);
    if (!res.ok) throw new Error(`Get faults failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async updateRuntimeFaults(payload: {
    faults?: Record<string, boolean>;
    ttl_seconds?: number;
    reason?: string;
    reset_all?: boolean;
  }): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/faults`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`Update faults failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async resetAllRuntimeFaults(): Promise<any> {
    return this.updateRuntimeFaults({ reset_all: true });
  },

  async listReleaseSnapshots(): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/releases`);
    if (!res.ok) throw new Error(`List releases failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async createReleaseSnapshot(payload?: {
    notes?: string;
    created_by?: string;
    release_gate_status?: string;
    config?: Record<string, any>;
    version_id?: string;
  }): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/releases/snapshot`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    });
    if (!res.ok) throw new Error(`Create snapshot failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async getReleaseHealthGate(limit = 100): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/releases/health-gate?limit=${limit}`);
    if (!res.ok) throw new Error(`Health gate failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async submitIntentFeedback(interactionId: string, feedback: 'LIKE' | 'DISLIKE' | null): Promise<any> {
    const res = await fetch(`${API_BASE}/intent-feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ interaction_id: interactionId, feedback }),
    });
    if (!res.ok) throw new Error(`Intent feedback failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async getContinualLearningLive(limit = 50, dataset: 'correct' | 'incorrect' = 'correct'): Promise<any> {
    const res = await fetch(`${API_BASE}/continual-learning/live?limit=${limit}&dataset=${dataset}`);
    if (!res.ok) throw new Error(`Get continual learning failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  getContinualLearningDownloadUrl(dataset: 'correct' | 'incorrect' = 'correct'): string {
    return `${API_BASE}/continual-learning/download?dataset=${dataset}`;
  },

  async rollbackReleaseSnapshot(payload: {
    target_version_id?: string;
    reason: string;
    performed_by?: string;
  }): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/releases/rollback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      let detail = '';
      try {
        detail = (await res.json()).detail || '';
      } catch {
        detail = await res.text();
      }
      throw new Error(detail || `Rollback failed (${res.status})`);
    }
    return res.json();
  },

  async runIncidentReplay(payload?: { interaction_id?: string; session_id?: string }): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/replay`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    });
    if (!res.ok) {
      let detail = '';
      try {
        detail = (await res.json()).detail || '';
      } catch {
        detail = await res.text();
      }
      throw new Error(detail || `Replay failed (${res.status})`);
    }
    return res.json();
  },

  async getSecurityAndCapacitySummary(): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/security-capacity`);
    if (!res.ok) throw new Error(`Security/capacity failed (${res.status}): ${await res.text()}`);
    return res.json();
  },

  async runSecurityAuditNow(): Promise<any> {
    const res = await fetch(`${API_BASE}/ops/security-audit`, { method: 'POST' });
    if (!res.ok) throw new Error(`Security audit failed (${res.status}): ${await res.text()}`);
    return res.json();
  },
};

