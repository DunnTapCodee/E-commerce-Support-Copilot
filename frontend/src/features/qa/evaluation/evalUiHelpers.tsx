import React from 'react';
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert, XCircle } from 'lucide-react';

export function fmt2(v: number | null | undefined): string {
  const num = Number(v ?? 0);
  return Number.isFinite(num) ? num.toFixed(2) : '0.00';
}

export function fmtMs(v: number | null | undefined): string {
  const num = Number(v ?? 0);
  return Number.isFinite(num) ? Math.round(num).toLocaleString('en-US') : '0';
}

export function formatShortTimestamp(ts: unknown): string | null {
  if (!ts) return null;
  return String(ts).slice(0, 16).replace('T', ' ');
}

export const EvalStatusBadge: React.FC<{ status: string }> = ({ status }) => {
  if (status === 'PASS') {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
        <CheckCircle2 className="w-3.5 h-3.5" /> PASS
      </span>
    );
  }
  if (status === 'WARN') {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
        <AlertTriangle className="w-3.5 h-3.5" /> WARN
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
      <XCircle className="w-3.5 h-3.5" /> {status}
    </span>
  );
};

export const KpiCard: React.FC<{
  label: string;
  value: string;
  sub?: string;
  tone?: 'good' | 'warn' | 'bad' | 'neutral';
}> = ({ label, value, sub, tone = 'neutral' }) => {
  const toneBorder =
    tone === 'good'
      ? 'border-emerald-200 bg-emerald-50/40'
      : tone === 'warn'
        ? 'border-amber-200 bg-amber-50/40'
        : tone === 'bad'
          ? 'border-rose-200 bg-rose-50/40'
          : 'border-slate-200 bg-slate-50/50';
  return (
    <div className={`rounded-xl border p-4 space-y-1 ${toneBorder}`}>
      <p className="text-xs font-medium text-slate-600">{label}</p>
      <p className="text-2xl font-bold text-slate-950 tabular-nums">{value}</p>
      {sub && <p className="text-[11px] text-slate-500">{sub}</p>}
    </div>
  );
};

export const EvalLoadingState: React.FC<{ label: string }> = ({ label }) => (
  <div className="p-10 flex flex-col items-center justify-center gap-3 text-slate-600">
    <RefreshCw className="w-6 h-6 animate-spin text-blue-600" />
    <p className="text-sm font-medium">{label}</p>
  </div>
);

export const EvalErrorState: React.FC<{
  title: string;
  error: string;
  actionLabel: string;
  onAction: () => void;
  busy?: boolean;
}> = ({ title, error, actionLabel, onAction, busy }) => (
  <div className="p-6 m-6 rounded-xl border border-rose-200 bg-rose-50 text-rose-800 space-y-2.5">
    <div className="flex items-center gap-2 font-bold text-sm">
      <ShieldAlert className="w-4 h-4" />
      {title}
    </div>
    <p className="text-xs">{error}</p>
    <button
      type="button"
      onClick={onAction}
      disabled={busy}
      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-rose-700 text-white hover:bg-rose-800 disabled:opacity-60 cursor-pointer"
    >
      <RefreshCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} />
      {actionLabel}
    </button>
  </div>
);
