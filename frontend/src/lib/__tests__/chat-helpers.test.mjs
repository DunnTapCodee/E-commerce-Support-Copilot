import test, { after, before } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const frontendRoot = path.resolve(__dirname, '..', '..', '..');
const sourceFile = path.join(frontendRoot, 'src', 'lib', 'chat-helpers.ts');
const tscBin = path.join(frontendRoot, 'node_modules', 'typescript', 'bin', 'tsc');

let tmpOutDir;
let helpers;

before(async () => {
  tmpOutDir = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-helpers-unit-'));
  execFileSync(
    process.execPath,
    [
      tscBin,
      sourceFile,
      '--outDir',
      tmpOutDir,
      '--module',
      'esnext',
      '--target',
      'es2022',
      '--moduleResolution',
      'bundler',
      '--skipLibCheck',
    ],
    { cwd: frontendRoot, stdio: 'pipe' }
  );
  // tsc preserves directory structure under src/ or emits directly depending on rootDir
  const directOut = path.join(tmpOutDir, 'chat-helpers.js');
  const nestedOut = path.join(tmpOutDir, 'lib', 'chat-helpers.js');
  const compiledPath = fs.existsSync(directOut) ? directOut : nestedOut;
  helpers = await import(pathToFileURL(compiledPath).href);
});

after(() => {
  if (tmpOutDir && fs.existsSync(tmpOutDir)) {
    fs.rmSync(tmpOutDir, { recursive: true, force: true });
  }
});

test('findRepliedCustomerQuestion links bot/staff reply to exact preceding customer question', () => {
  const messages = [
    { id: '1', role: 'customer', content: 'Đơn hàng ORD-1100 của tôi đến đâu rồi?', timestamp: '10:00' },
    { id: '2', role: 'acknowledgement', content: 'Dạ em đang kiểm tra đơn cho mình ạ...', timestamp: '10:00' },
    { id: '3', role: 'agent', content: 'Dạ đơn ORD-1100 đã giao thành công theo [POL-ORD-001] ạ.', timestamp: '10:01' },
  ];

  const quotedForAck = helpers.findRepliedCustomerQuestion(messages, 1);
  assert.equal(quotedForAck?.id, '1');
  assert.equal(quotedForAck?.content, 'Đơn hàng ORD-1100 của tôi đến đâu rồi?');

  const quotedForAgent = helpers.findRepliedCustomerQuestion(messages, 2);
  assert.equal(quotedForAgent?.id, '1');

  assert.equal(helpers.findRepliedCustomerQuestion(messages, 0), null);
});

test('formatRepliedCustomerQuestionGroup collects consecutive customer messages for quote summary', () => {
  const messages = [
    { id: '1', role: 'customer', content: 'Cho hỏi đơn ORD-1002', timestamp: '10:00' },
    { id: '2', role: 'customer', content: 'Khi nào giao tới ạ?', timestamp: '10:01' },
    { id: '3', role: 'agent', content: 'Dạ đơn dự kiến giao hôm nay.', timestamp: '10:02' },
  ];
  assert.equal(
    helpers.formatRepliedCustomerQuestionGroup(messages, 2),
    'Cho hỏi đơn ORD-1002 • Khi nào giao tới ạ?'
  );
  assert.equal(helpers.formatRepliedCustomerQuestionGroup(messages, 0), null);
});

test('sortCustomersByNewestActivity sorts pending drafts first and supports both id and customer_id', () => {
  const activityMap = {
    'CUST-1100': { updatedAt: '2026-11-18T08:00:00Z', hasPendingDraft: false },
    'CUST-1002': { updatedAt: '2026-11-18T09:30:00Z', hasPendingDraft: false },
    'CUST-1001': { updatedAt: '2026-11-18T08:45:00Z', hasPendingDraft: true },
  };

  const sortedById = helpers.sortCustomersByNewestActivity(
    [{ id: 'CUST-1100' }, { id: 'CUST-1002' }, { id: 'CUST-1001' }],
    activityMap
  );
  assert.deepEqual(sortedById.map((c) => c.id), ['CUST-1001', 'CUST-1002', 'CUST-1100']);

  const sortedByCustomerId = helpers.sortCustomersByNewestActivity(
    [{ customer_id: 'CUST-1100' }, { customer_id: 'CUST-1002' }, { customer_id: 'CUST-1001' }],
    activityMap
  );
  assert.deepEqual(sortedByCustomerId.map((c) => c.customer_id), ['CUST-1001', 'CUST-1002', 'CUST-1100']);
});

test('extractPolicyCodes extracts unique uppercase [POL-XXX] badges', () => {
  const msg = 'Dạ theo quy định [POL-RET-001] và (pol-ship-002), đơn hàng áp dụng [POL-RET-001] đổi trả 30 ngày.';
  assert.deepEqual(helpers.extractPolicyCodes(msg), ['POL-RET-001', 'POL-SHIP-002']);
  assert.deepEqual(helpers.extractPolicyCodes(''), []);
});

test('hasUnansweredWaitingAck detects duplicate waiting ack before real agent reply and resets after reply', () => {
  assert.equal(helpers.hasUnansweredWaitingAck([]), false);
  assert.equal(
    helpers.hasUnansweredWaitingAck([
      { id: '1', role: 'customer', content: 'Đơn hàng đến đâu rồi?', timestamp: '10:00' },
    ]),
    false
  );
  assert.equal(
    helpers.hasUnansweredWaitingAck([
      { id: '1', role: 'customer', content: 'Đơn hàng đến đâu rồi?', timestamp: '10:00' },
      { id: '2', role: 'acknowledgement', content: 'Dạ Tiki đã ghi nhận...', timestamp: '10:00', isAcknowledgement: true },
      { id: '3', role: 'customer', content: 'Kiểm tra giúp mình nhanh nhé', timestamp: '10:01' },
    ]),
    true
  );
  assert.equal(
    helpers.hasUnansweredWaitingAck([
      { id: '1', role: 'customer', content: 'Đơn hàng đến đâu rồi?', timestamp: '10:00' },
      { id: '2', role: 'acknowledgement', content: 'Dạ Tiki đã ghi nhận...', timestamp: '10:00', isAcknowledgement: true },
      { id: '3', role: 'agent', content: 'Dạ đơn đang giao hôm nay ạ.', timestamp: '10:02', isAcknowledgement: false },
      { id: '4', role: 'customer', content: 'Cảm ơn, cho hỏi thêm chính sách đổi trả', timestamp: '10:03' },
    ]),
    false
  );
});

test('paginateItems clamps pages and handles 5/10/20 and all-items mode', () => {
  const data = Array.from({ length: 12 }, (_, idx) => idx + 1);
  const p1 = helpers.paginateItems(data, 1, 5);
  assert.deepEqual(p1.items, [1, 2, 3, 4, 5]);
  assert.equal(p1.totalPages, 3);
  assert.equal(p1.startIndex, 1);
  assert.equal(p1.endIndex, 5);

  const pOverflow = helpers.paginateItems(data, 99, 5);
  assert.equal(pOverflow.page, 3);
  assert.deepEqual(pOverflow.items, [11, 12]);
  assert.equal(pOverflow.startIndex, 11);
  assert.equal(pOverflow.endIndex, 12);

  const all = helpers.paginateItems(data, 1, 0);
  assert.equal(all.items.length, 12);
  assert.equal(all.totalPages, 1);

  const empty = helpers.paginateItems([], 2, 5);
  assert.equal(empty.items.length, 0);
  assert.equal(empty.page, 1);
  assert.equal(empty.startIndex, 0);
});

test('sortPolicies and groupPoliciesByCategory sort and group consistently', () => {
  const policies = [
    { doc_id: 'POL-SHIP-02', title: 'Giao nhanh', category: 'shipping', is_active: false },
    { doc_id: 'POL-RET-01', title: 'Đổi trả 30 ngày', category: 'return_refund', is_active: true },
    { doc_id: 'POL-SHIP-01', title: 'Phí giao hàng', category: 'shipping', is_active: true },
  ];

  const activeFirst = helpers.sortPolicies(policies, 'active_first');
  assert.deepEqual(activeFirst.map((p) => p.doc_id), ['POL-RET-01', 'POL-SHIP-01', 'POL-SHIP-02']);

  const grouped = helpers.groupPoliciesByCategory(policies, 'doc_id_asc');
  assert.equal(grouped.length, 2);
  assert.equal(grouped[0].category, 'return_refund');
  assert.equal(grouped[1].category, 'shipping');
  assert.deepEqual(grouped[1].items.map((p) => p.doc_id), ['POL-SHIP-01', 'POL-SHIP-02']);
});

test('computeTourPopoverPosition places tooltip cleanly beside target and clamps inside viewport', () => {
  const viewport = { width: 1280, height: 720 };
  const popover = { width: 360, height: 220 };

  // Left sidebar -> fits cleanly on the right
  const rightPos = helpers.computeTourPopoverPosition(
    { top: 72, left: 16, width: 280, height: 600 },
    viewport,
    'right',
    popover
  );
  assert.equal(rightPos.placement, 'right');
  assert.ok(rightPos.left >= 296);
  assert.ok(rightPos.left + popover.width <= viewport.width - 16);

  // Right panel -> fits cleanly on the left
  const leftPos = helpers.computeTourPopoverPosition(
    { top: 72, left: 860, width: 400, height: 600 },
    viewport,
    'left',
    popover
  );
  assert.equal(leftPos.placement, 'left');
  assert.ok(leftPos.left + popover.width <= 860);
  assert.ok(leftPos.left >= 16);

  // Top navbar -> fits cleanly below
  const bottomPos = helpers.computeTourPopoverPosition(
    { top: 4, left: 320, width: 600, height: 52 },
    viewport,
    'bottom',
    popover
  );
  assert.equal(bottomPos.placement, 'bottom');
  assert.ok(bottomPos.top >= 56);

  // Full-screen target fallback -> stays clamped inside viewport margins
  const fallbackPos = helpers.computeTourPopoverPosition(
    { top: 8, left: 8, width: 1260, height: 700 },
    viewport,
    'right',
    popover
  );
  assert.ok(fallbackPos.left >= 16 && fallbackPos.left + popover.width <= viewport.width - 16);
  assert.ok(fallbackPos.top >= 16 && fallbackPos.top + popover.height <= viewport.height - 16);
});


test('resolveSessionAttentionStatus and resolveSessionBadges support parallel live_chat + needs_reconciliation', () => {
  const combinedBadges = helpers.resolveSessionBadges({
    hasPendingDraft: true,
    isLiveChat: true,
    needsReconciliation: true,
    predictedIntent: 'human_agent',
    guardrailAction: 'ESCALATE_HUMAN',
  });
  assert.deepEqual(
    combinedBadges.map((b) => b.shortLabel),
    ['Chat trực tiếp', 'Cần đối soát']
  );

  const liveOnlyBadges = helpers.resolveSessionBadges({
    hasPendingDraft: true,
    isLiveChat: true,
    needsReconciliation: false,
    predictedIntent: 'human_agent',
    guardrailAction: 'ESCALATE_HUMAN',
  });
  assert.deepEqual(liveOnlyBadges.map((b) => b.shortLabel), ['Chat trực tiếp']);

  const refundStatus = helpers.resolveSessionAttentionStatus({
    hasPendingDraft: true,
    isLiveChat: false,
    guardrailAction: 'DIRECT_REFUND_FORM',
  });
  assert.equal(refundStatus.kind, 'needs_reconciliation');
  assert.equal(refundStatus.shortLabel, 'Cần đối soát');

  const escStatus = helpers.resolveSessionAttentionStatus({
    hasPendingDraft: true,
    isLiveChat: false,
    guardrailAction: 'ESCALATE_HUMAN',
    predictedIntent: 'track_order',
  });
  assert.equal(escStatus.kind, 'needs_attention');
  assert.equal(escStatus.shortLabel, 'Cần xử lý');

  const draftStatus = helpers.resolveSessionAttentionStatus({
    hasPendingDraft: true,
    isLiveChat: false,
    guardrailAction: 'PROCEED_TO_LLM',
  });
  assert.equal(draftStatus.kind, 'pending_draft');
  assert.equal(draftStatus.shortLabel, 'Chờ duyệt');
});

test('formatIntentConfidenceLabel distinguishes LLM clarity from calibrated ML probability', () => {
  assert.equal(
    helpers.formatIntentConfidenceLabel({
      intent: 'track_order',
      confidence: 1.0,
      is_in_scope: true,
      model_name: 'huutantv1/deepseek-v4.1-flash',
      confidence_source: 'llm_clarity',
    }),
    'Rõ ý (LLM)'
  );
  assert.equal(
    helpers.formatIntentConfidenceLabel({
      intent: 'track_order',
      confidence: 0.45,
      is_in_scope: true,
      model_name: 'huutantv1/deepseek-v4.1-flash',
      confidence_source: 'llm_clarity',
    }),
    'Mơ hồ (LLM)'
  );
  assert.equal(
    helpers.formatIntentConfidenceLabel({
      intent: 'track_order',
      confidence: 0.78,
      is_in_scope: true,
      model_name: 'tfidf_logreg_numpy_vi',
      confidence_source: 'calibrated_ml',
    }),
    '78% (ML calibrated)'
  );
});
