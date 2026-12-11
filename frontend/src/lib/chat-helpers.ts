import type { ChatMessage, GatewayResponse, IntentPredictionResponse } from '../types';

export interface CustomerActivityMeta {
  updatedAt: string;
  hasPendingDraft: boolean;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  guardrailAction?: string | null;
  predictedIntent?: string | null;
  generationMode?: string | null;
  lastTitle?: string;
  messageCount?: number;
}

export type SessionAttentionKind =
  | 'live_chat'
  | 'needs_reconciliation'
  | 'needs_attention'
  | 'pending_draft'
  | 'idle';

export interface SessionAttentionStatus {
  kind: SessionAttentionKind;
  shortLabel: string;
  customerBannerLabel: string;
  requiresAction: boolean;
}

export interface SessionBadgeItem {
  kind: Exclude<SessionAttentionKind, 'idle'>;
  shortLabel: string;
  bannerLabel: string;
}

const RECONCILIATION_INTENTS = new Set([
  'request_refund',
  'payment_issue',
  'cancel_order',
  'return_product',
]);

export function hasReconciliationInResponse(resp?: Partial<GatewayResponse> | null): boolean {
  if (!resp) return false;
  return (
    resp.guardrail?.action_type === 'DIRECT_REFUND_FORM' ||
    Boolean(resp.pending_action) ||
    RECONCILIATION_INTENTS.has(String(resp.intent?.intent || ''))
  );
}

/**
 * Derive parallel operational badges (communication channel + pending business task):
 * - 'live_chat': customer asked for human agent or staff enabled live chat mode
 * - 'needs_reconciliation': financial lock (DIRECT_REFUND_FORM) or return/cancel/refund order check
 * - 'needs_attention': non-live-chat safety escalation (ESCALATE_HUMAN)
 * - 'pending_draft': normal AI Copilot draft ready for staff review
 */
export function resolveSessionBadges(input: {
  hasPendingDraft?: boolean;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  guardrailAction?: string | null;
  predictedIntent?: string | null;
  generationMode?: string | null;
  hasPendingOrderAction?: boolean;
}): SessionBadgeItem[] {
  const badges: SessionBadgeItem[] = [];
  const isLive =
    Boolean(input.isLiveChat) ||
    input.generationMode === 'live_chat_handover' ||
    (input.guardrailAction === 'ESCALATE_HUMAN' && input.predictedIntent === 'human_agent');

  const needsRecon =
    Boolean(input.needsReconciliation) ||
    input.guardrailAction === 'DIRECT_REFUND_FORM' ||
    Boolean(input.hasPendingOrderAction) ||
    RECONCILIATION_INTENTS.has(String(input.predictedIntent || ''));

  const hasDraft = Boolean(input.hasPendingDraft);
  const needsAttn =
    Boolean(input.needsAttention) ||
    (hasDraft &&
      input.guardrailAction === 'ESCALATE_HUMAN' &&
      input.predictedIntent !== 'human_agent' &&
      input.generationMode !== 'live_chat_handover');

  if (isLive) {
    badges.push({
      kind: 'live_chat',
      shortLabel: 'Chat trực tiếp',
      bannerLabel: 'Đang chat trực tiếp với nhân viên',
    });
  }
  if (needsRecon) {
    badges.push({
      kind: 'needs_reconciliation',
      shortLabel: 'Cần đối soát',
      bannerLabel: 'Cần nhân viên đối soát đơn / hoàn tiền',
    });
  } else if (needsAttn) {
    badges.push({
      kind: 'needs_attention',
      shortLabel: 'Cần xử lý',
      bannerLabel: 'Cần nhân viên xử lý trực tiếp',
    });
  } else if (hasDraft && !isLive) {
    badges.push({
      kind: 'pending_draft',
      shortLabel: 'Chờ duyệt',
      bannerLabel: 'Có bản nháp chờ duyệt',
    });
  }

  return badges;
}

/**
 * Primary single-status summary derived from resolveSessionBadges().
 */
export function resolveSessionAttentionStatus(input: {
  hasPendingDraft?: boolean;
  isLiveChat?: boolean;
  needsReconciliation?: boolean;
  needsAttention?: boolean;
  guardrailAction?: string | null;
  predictedIntent?: string | null;
  generationMode?: string | null;
  hasPendingOrderAction?: boolean;
}): SessionAttentionStatus {
  const badges = resolveSessionBadges(input);
  if (badges.length === 0) {
    return {
      kind: 'idle',
      shortLabel: '',
      customerBannerLabel: '',
      requiresAction: false,
    };
  }
  const primary = badges[0];
  return {
    kind: primary.kind,
    shortLabel: primary.shortLabel,
    customerBannerLabel: primary.bannerLabel,
    requiresAction: true,
  };
}

/**
 * Format Intent confidence honestly:
 * - Calibrated ML backend shows temperature-scaled probability (%)
 * - Primary LLM backend shows qualitative clarity ('Rõ ý' / 'Mơ hồ') instead of pseudo-probabilities
 */
export function formatIntentConfidenceLabel(
  intent?: Partial<IntentPredictionResponse> | null
): string {
  if (!intent) return '—';
  const modelLow = String(intent.model_name || '').toLowerCase();
  const isCalibratedMl =
    intent.confidence_source === 'calibrated_ml' ||
    modelLow.includes('tfidf') ||
    modelLow.includes('numpy') ||
    modelLow.includes('onnx') ||
    modelLow.includes('sklearn') ||
    modelLow.includes('legacy_baseline');

  const conf = Number(intent.confidence ?? 0);
  if (isCalibratedMl) {
    return `${Math.round(conf * 100)}% (ML calibrated)`;
  }
  if (!intent.is_in_scope || intent.intent === 'out_of_scope') {
    return 'Ngoài phạm vi (LLM)';
  }
  return conf >= 0.6 ? 'Rõ ý (LLM)' : 'Mơ hồ (LLM)';
}

/**
 * Find the most recent preceding customer message that a staff/agent/bot message is replying to.
 * Used to render the Messenger-style faded quoted question above each reply bubble.
 */
export function findRepliedCustomerQuestion(
  msgs: ChatMessage[],
  currentIdx: number
): ChatMessage | null {
  for (let i = currentIdx - 1; i >= 0; i--) {
    if (msgs[i]?.role === 'customer') {
      return msgs[i];
    }
  }
  return null;
}

/**
 * Summarize consecutive preceding customer questions joined with ' • ' for Customer Portal quote previews.
 */
export function formatRepliedCustomerQuestionGroup(
  msgs: ChatMessage[],
  currentIdx: number
): string | null {
  const collected: string[] = [];
  for (let i = currentIdx - 1; i >= 0; i--) {
    const m = msgs[i];
    if (m?.role === 'customer') {
      collected.unshift(m.content);
    } else if (collected.length > 0) {
      break;
    }
  }
  return collected.length > 0 ? collected.join(' • ') : null;
}

/**
 * Sort customers so that:
 * 1. Customers with a pending Copilot draft / unanswered question appear FIRST.
 * 2. Customers with the newest question/session `updatedAt` appear next (descending).
 */
export function sortCustomersByNewestActivity<T extends { id?: string; customer_id?: string }>(
  customers: T[],
  activityMap: Record<string, CustomerActivityMeta>
): T[] {
  const getKey = (item: T) => item.id ?? item.customer_id ?? '';
  return [...customers].sort((a, b) => {
    const actA = activityMap[getKey(a)];
    const actB = activityMap[getKey(b)];
    const attA = actA ? resolveSessionAttentionStatus(actA).requiresAction : false;
    const attB = actB ? resolveSessionAttentionStatus(actB).requiresAction : false;
    if (attA && !attB) return -1;
    if (!attA && attB) return 1;
    const timeA = actA?.updatedAt ? new Date(actA.updatedAt).getTime() : 0;
    const timeB = actB?.updatedAt ? new Date(actB.updatedAt).getTime() : 0;
    if (timeA !== timeB) return timeB - timeA;
    return 0;
  });
}

/**
 * Extract unique uppercase policy document codes (e.g. ['POL-RET-001', 'POL-SHIP-001']) from message text.
 */
export function extractPolicyCodes(text: string): string[] {
  if (!text) return [];
  const matches = text.match(/POL-[A-Z0-9_-]+/gi) || [];
  return Array.from(new Set(matches.map((m) => m.toUpperCase())));
}

/**
 * Return true if the current unanswered customer turn block already has a waiting acknowledgement.
 * Scans backward from the newest message until hitting a real non-acknowledgement agent reply.
 */
export function hasUnansweredWaitingAck(messages: ChatMessage[]): boolean {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (!m) continue;
    if (m.role === 'acknowledgement' || Boolean(m.isAcknowledgement)) {
      return true;
    }
    if (m.role === 'agent' && !m.isAcknowledgement) {
      return false;
    }
  }
  return false;
}

export interface PaginatedSlice<T> {
  items: T[];
  page: number;
  pageSize: number;
  totalItems: number;
  totalPages: number;
  startIndex: number;
  endIndex: number;
}

/**
 * Slice any array into a clamped page window for 5 / 10 / 20 pagination controls.
 * Pass pageSize <= 0 to return all items on a single page.
 */
export function paginateItems<T>(items: T[], requestedPage: number, pageSize: number): PaginatedSlice<T> {
  const totalItems = items.length;
  if (totalItems === 0) {
    return {
      items: [],
      page: 1,
      pageSize,
      totalItems: 0,
      totalPages: 1,
      startIndex: 0,
      endIndex: 0,
    };
  }
  if (pageSize <= 0) {
    return {
      items: [...items],
      page: 1,
      pageSize: totalItems,
      totalItems,
      totalPages: 1,
      startIndex: 1,
      endIndex: totalItems,
    };
  }
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const page = Math.min(Math.max(1, requestedPage), totalPages);
  const offset = (page - 1) * pageSize;
  const sliced = items.slice(offset, offset + pageSize);
  return {
    items: sliced,
    page,
    pageSize,
    totalItems,
    totalPages,
    startIndex: offset + 1,
    endIndex: offset + sliced.length,
  };
}

export type PolicySortKey = 'category' | 'active_first' | 'doc_id_asc' | 'title_asc';

export const POLICY_CATEGORY_LABELS: Record<string, string> = {
  return_refund: 'Đổi trả & Hoàn tiền',
  shipping: 'Vận chuyển & Giao hàng',
  warranty: 'Bảo hành & Sửa chữa',
  payment: 'Thanh toán & Ví',
  promotions: 'Khuyến mãi & Voucher',
  account: 'Tài khoản & Bảo mật',
  support: 'Hỗ trợ chung',
};

export function getPolicyCategoryLabel(category?: string): string {
  const key = (category || 'support').trim();
  return POLICY_CATEGORY_LABELS[key] || key;
}

export function sortPolicies<
  T extends { doc_id: string; title: string; category?: string; is_active: boolean },
>(policies: T[], sortBy: PolicySortKey): T[] {
  return [...policies].sort((a, b) => {
    if (sortBy === 'category') {
      const catCmp = getPolicyCategoryLabel(a.category).localeCompare(getPolicyCategoryLabel(b.category), 'vi');
      if (catCmp !== 0) return catCmp;
      return a.doc_id.localeCompare(b.doc_id, 'vi');
    }
    if (sortBy === 'active_first') {
      if (a.is_active !== b.is_active) return a.is_active ? -1 : 1;
      return a.doc_id.localeCompare(b.doc_id, 'vi');
    }
    if (sortBy === 'title_asc') {
      return (a.title || '').localeCompare(b.title || '', 'vi');
    }
    return a.doc_id.localeCompare(b.doc_id, 'vi');
  });
}

export interface PolicyCategoryGroup<T> {
  category: string;
  label: string;
  items: T[];
}

export function groupPoliciesByCategory<
  T extends { doc_id: string; title: string; category?: string; is_active: boolean },
>(policies: T[], sortBy: PolicySortKey = 'category'): PolicyCategoryGroup<T>[] {
  const map = new Map<string, T[]>();
  for (const p of policies) {
    const key = (p.category || 'support').trim() || 'support';
    const existing = map.get(key);
    if (existing) {
      existing.push(p);
    } else {
      map.set(key, [p]);
    }
  }

  return Array.from(map.entries())
    .map(([category, groupItems]) => ({
      category,
      label: getPolicyCategoryLabel(category),
      items: sortPolicies(groupItems, sortBy === 'category' ? 'doc_id_asc' : sortBy),
    }))
    .sort((a, b) => a.label.localeCompare(b.label, 'vi'));
}

export type TourPlacement = 'top' | 'bottom' | 'left' | 'right';

export interface TourRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

/**
 * Compute an in-viewport floating tooltip position next to a spotlight target rect.
 * Prefers the requested placement, falls back to other sides with room, and always clamps within viewport margins.
 */
export function computeTourPopoverPosition(
  target: TourRect,
  viewport: { width: number; height: number },
  preferred: TourPlacement,
  popover: { width: number; height: number } = { width: 360, height: 220 },
  gap = 16,
  margin = 16
): { top: number; left: number; placement: TourPlacement } {
  const clamp = (val: number, min: number, max: number) => Math.min(Math.max(val, min), Math.max(min, max));

  const maxLeft = Math.max(margin, viewport.width - popover.width - margin);
  const maxTop = Math.max(margin, viewport.height - popover.height - margin);

  const candidatesOrder: Record<TourPlacement, TourPlacement[]> = {
    bottom: ['bottom', 'top', 'right', 'left'],
    top: ['top', 'bottom', 'right', 'left'],
    right: ['right', 'left', 'bottom', 'top'],
    left: ['left', 'right', 'bottom', 'top'],
  };

  const tryPlace = (side: TourPlacement): { top: number; left: number; fits: boolean } => {
    const centeredLeft = target.left + (target.width - popover.width) / 2;
    const alignedTop = target.top + Math.min(40, Math.max(0, (target.height - popover.height) / 2));

    if (side === 'right') {
      const left = target.left + target.width + gap;
      return {
        left,
        top: clamp(alignedTop, margin, maxTop),
        fits: left + popover.width <= viewport.width - margin,
      };
    }
    if (side === 'left') {
      const left = target.left - popover.width - gap;
      return {
        left,
        top: clamp(alignedTop, margin, maxTop),
        fits: left >= margin,
      };
    }
    if (side === 'bottom') {
      const top = target.top + target.height + gap;
      return {
        left: clamp(centeredLeft, margin, maxLeft),
        top,
        fits: top + popover.height <= viewport.height - margin,
      };
    }
    const top = target.top - popover.height - gap;
    return {
      left: clamp(centeredLeft, margin, maxLeft),
      top,
      fits: top >= margin,
    };
  };

  for (const side of candidatesOrder[preferred]) {
    const res = tryPlace(side);
    if (res.fits) {
      return {
        left: clamp(res.left, margin, maxLeft),
        top: clamp(res.top, margin, maxTop),
        placement: side,
      };
    }
  }

  // Fallback when target fills most of the viewport: anchor cleanly near bottom-center inside viewport
  return {
    left: clamp((viewport.width - popover.width) / 2, margin, maxLeft),
    top: clamp(viewport.height - popover.height - margin - 8, margin, maxTop),
    placement: preferred,
  };
}
