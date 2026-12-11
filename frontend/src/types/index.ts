export interface RetrievedDocument {
  doc_id: string;
  category?: string;
  title: string;
  content: string;
  version: string;
  is_active: boolean;
  policy_type: 'permanent' | 'temporary' | 'superseded';
  effective_date?: string | null;
  expiration_date?: string | null;
  tags: string[];
  score?: number;
}

export interface IntentPredictionResponse {
  intent: string;
  confidence: number;
  is_in_scope: boolean;
  all_probabilities?: Record<string, number>;
  language?: string;
  model_name?: string;
  confidence_source?: 'llm_clarity' | 'calibrated_ml' | 'semantic_fallback' | string | null;
  latency_ms?: number;
}

export interface GuardrailResult {
  allow_llm: boolean;
  action_type: string;
  reason: string;
  faithfulness_score?: number;
  hallucination_detected?: boolean;
  temporal_status?: string;
  is_hard_fail?: boolean;
  violations?: string[];
  ground_truth_hints?: string[];
}

export interface GatewayResponse {
  interaction_id: string;
  intent: IntentPredictionResponse;
  guardrail: GuardrailResult;
  citations: RetrievedDocument[];
  draft_text: string;
  order_data?: Record<string, any> | null;
  tool_calls: Array<Record<string, any>>;
  generation_mode: string;
  suggested_reply?: string;
  agent_guidance?: string;
  input_type?: string;
  active_facts: Record<string, any>;
  is_live_chat: boolean;
  customer_acknowledgement?: string;
  session_turns?: Array<Record<string, any>>;
  context_summary?: string;
  retrieval_status?: string;
  circuit_breaker_tripped?: boolean;
  components_used?: Record<string, string>;
  rewritten_query?: string;
  customer_question?: string;
  pending_action?: OrderActionProposal | null;
}

export type OrderActionType = 'cancel_order' | 'update_address' | 'update_receiver' | 'return_product';

export interface OrderActionProposal {
  action_id: string;
  interaction_id?: string | null;
  session_id?: string | null;
  order_id: string;
  customer_id: string;
  action_type: OrderActionType;
  before_values: Record<string, any>;
  proposed_values: Record<string, any>;
  eligible: boolean;
  ineligibility_reason?: string | null;
  customer_reason?: string | null;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  decision_reason?: string | null;
  performed_by?: string | null;
  created_at?: string | null;
  decided_at?: string | null;
}

export interface DelayNotificationRecord {
  order_id: string;
  customer_id: string;
  customer_name?: string | null;
  promised_delivery_date: string;
  days_overdue: number;
  voucher_code: string;
  voucher_amount: number;
  message_text: string;
  status: 'PENDING_SEND' | 'SENT';
  created_at?: string | null;
  sent_at?: string | null;
}

export interface IncidentClusterSummary {
  cluster_id: string;
  predicted_intent: string;
  issue_topic: string;
  count: number;
  is_widespread: boolean;
  sample_queries: string[];
  suggested_broadcast: string;
  latest_timestamp?: string | null;
}

export interface PendingDraftItem {
  interactionId: string;
  customerQuestion: string;
  copilotDraft: string;
  copilotResponse: GatewayResponse | null;
  createdAt?: string;
}

export interface PolicyAuditLogEntry {
  log_id: string;
  timestamp: string;
  doc_id: string;
  doc_title?: string;
  action: 'CREATE' | 'UPDATE' | 'SUPERSEDE' | 'AUTO_EXPIRE' | 'AUTO_ACTIVATE' | 'ROLLBACK' | 'DELETE';
  performed_by: string;
  reason?: string;
  before_snapshot?: Record<string, any> | null;
  after_snapshot?: Record<string, any> | null;
}

export interface PolicyFilterResult {
  extracted_policy: RetrievedDocument;
  warnings: string[];
  confidence_score: number;
}

export interface ChatMessage {
  id: string;
  role: 'customer' | 'agent' | 'system' | 'acknowledgement';
  content: string;
  timestamp: string;
  citations?: RetrievedDocument[];
  isAcknowledgement?: boolean;
}

export interface CustomerOrderRecord {
  order_id: string;
  customer_id?: string;
  customer_name?: string;
  phone?: string;
  product_name?: string;
  items?: Array<{ product_id?: string; name: string; quantity?: number; price?: number }>;
  total_amount?: number;
  order_status?: string;
  status?: string;
  payment_method?: string;
  payment_status?: string;
  carrier?: string;
  tracking_code?: string;
  estimated_delivery?: string;
  promised_delivery_date?: string;
  delivery_date?: string;
  shipping_address?: string;
  can_cancel?: boolean;
  eligible_for_return?: boolean;
  return_deadline?: string;
  warranty_active?: boolean;
  warranty_expiry?: string;
  shipping_timeline?: Array<{ time: string; status: string }>;
  created_at?: string;
}

export interface StaffProfile {
  staff_id: string;
  name: string;
  email: string;
  role: string;
  department: string;
  created_at?: string;
}

export interface CustomerProfileRecord {
  customer_id: string;
  name: string;
  phone?: string;
  email?: string;
  assigned_staff_id?: string;
  assigned_staff_name?: string;
  created_at?: string;
}

export interface CustomerOverviewResponse {
  customer: CustomerProfileRecord;
  orders: Array<Record<string, any>>;
  total_orders: number;
  chat_sessions: Array<{
    sessionId: string;
    customerId: string;
    title: string;
    createdAt: string;
    updatedAt: string;
    messageCount: number;
  }>;
}

export interface CustomerProfile {
  id: string;
  name: string;
  phone: string;
  email?: string;
  assignedStaffId?: string;
  orderId?: string;
  orderStatus?: string;
}

export interface ConversationSession {
  sessionId: string;
  customerId: string;
  title: string;
  createdAt: string;
  updatedAt?: string;
  messages: ChatMessage[];
  copilotResponse: GatewayResponse | null;
  editedDraft: string;
  isDraftDirty?: boolean;
  activeDraftInteractionId?: string | null;
  pendingDrafts?: PendingDraftItem[];
  messageCount?: number;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  guardrailAction?: string | null;
  predictedIntent?: string | null;
  generationMode?: string | null;
}

export interface SessionSummaryRecord {
  sessionId: string;
  customerId: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  messageCount: number;
  copilotDraft?: string;
  pendingDraftCount?: number;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  guardrailAction?: string | null;
  predictedIntent?: string | null;
  generationMode?: string | null;
}

export interface SessionDetailsResponse {
  sessionId: string;
  customerId: string;
  title?: string;
  createdAt?: string;
  updatedAt?: string;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  messages?: ChatMessage[];
  copilotDraft?: string;
  copilotResponse?: GatewayResponse | null;
  pendingDrafts?: PendingDraftItem[];
}

export interface CustomerActivitySummary {
  updatedAt: string;
  hasPendingDraft: boolean;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  guardrailAction?: string | null;
  predictedIntent?: string | null;
  generationMode?: string | null;
  lastTitle: string;
  messageCount: number;
}

export type EvaluationModuleStatus = 'PASSED' | 'FAILED' | 'WARNING' | 'ERROR' | 'RUNNING';

export interface EvaluationTestDetail {
  test_name?: string;
  query?: string;
  expected?: unknown;
  predicted?: unknown;
  passed?: boolean;
  score?: number;
  reason?: string;
}

export interface EvaluationModule {
  id: string;
  name: string;
  category: string;
  total?: number;
  passed?: number;
  pass_rate?: number;
  status: EvaluationModuleStatus;
  description: string;
  error?: string;
  details?: EvaluationTestDetail[];
}

export interface EvaluationReleaseGate {
  decision?: 'GO' | 'NO_GO' | string;
  blockers?: string[];
  warnings?: string[];
}

export interface EvaluationSliceMetric {
  slice: string;
  sample_count: number;
  accuracy: number;
  macro_f1: number;
  mean_latency_ms: number;
}

export interface EvaluationKpiMetrics {
  model_accuracy?: string;
  financial_pii_guard_rate?: string;
  prompt_injection_blocked?: string;
  temporal_guard_rate?: string;
}

export interface EvaluationRunHistoryItem {
  timestamp?: string;
  overall_pass_rate?: number;
  overall_status?: string;
}

export interface EvaluationRunReport {
  overall_status?: string;
  overall_pass_rate?: number;
  passed_test_cases?: number;
  total_test_cases?: number;
  passed_modules?: number;
  total_modules?: number;
  duration_ms?: number;
  timestamp?: string;
  error?: string;
  kpi_metrics?: EvaluationKpiMetrics;
  release_gate?: EvaluationReleaseGate;
  slice_metrics?: EvaluationSliceMetric[];
  history?: EvaluationRunHistoryItem[];
  modules?: EvaluationModule[];
}

export interface EvaluationProbeCheck {
  check: string;
  verdict: string;
}

export interface EvaluationProbeResult {
  error?: string;
  overall_verdict?: string;
  latency_ms?: number;
  intent?: {
    intent?: string;
    confidence?: number;
  };
  checks?: EvaluationProbeCheck[];
}

export type TestingCheckStatus = 'PASS' | 'FAIL' | 'WARN' | 'PENDING';
export type TestingItemStatus = 'PASS' | 'FAIL' | 'WARN' | 'PENDING' | 'ERROR';

export interface TestingSpecimen {
  id: string;
  label?: string;
  input_data: string;
  expected: string;
  observed: string;
  status: TestingCheckStatus;
}
export interface TestingCheckRow {
  id: string;
  name: string;
  scope: string;
  status: TestingCheckStatus;
  detail: string;
  why_it_matters?: string;
  mlip_reference?: string;
  evidence: string[];
  dataset_source?: string;
  specimens?: TestingSpecimen[];
}

export interface TestingItemRunResult {
  item_id: string;
  code: string;
  title: string;
  group_id: string;
  status: TestingItemStatus;
  duration_ms: number;
  executed_at: string;
  purpose?: string;
  target_components?: string[];
  mlip_pillars?: string[];
  summary_metrics: Array<{ label: string; value: string }>;
  checks: TestingCheckRow[];
  metadata?: Record<string, any>;
  error?: string;
}

export interface TestingGroupRunResult {
  group_id: string;
  title: string;
  status: TestingItemStatus;
  duration_ms: number;
  executed_at: string;
  items: TestingItemRunResult[];
  error?: string;
}

export interface TestingSuiteOverviewRunResult {
  status: TestingItemStatus;
  duration_ms: number;
  executed_at: string;
  total_items: number;
  passed_items: number;
  total_checks: number;
  passed_checks: number;
  total_specimens: number;
  groups: TestingGroupRunResult[];
  error?: string;
}

export interface TreeFlowStepResult {
  step_id: string;
  title: string;
  input_summary: string;
  output_summary: string;
  status: TestingCheckStatus;
}

export interface TreeNodeCheckResult {
  node_id: string;
  status: TestingItemStatus;
  duration_ms: number;
  executed_at: string;
  summary: string;
  specimens: TestingSpecimen[];
  flow_steps: TreeFlowStepResult[];
}

export interface TreeRunResponse {
  target_id: string;
  status: TestingItemStatus;
  duration_ms: number;
  executed_at: string;
  node_results: Record<string, TreeNodeCheckResult>;
  error?: string;
}


