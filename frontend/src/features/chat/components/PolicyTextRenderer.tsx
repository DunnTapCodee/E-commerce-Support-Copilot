import React from 'react';
import { FileText } from 'lucide-react';
import { RetrievedDocument } from '../../../types';

export function parseMarkdownBold(rawText: string, keyPrefix: string, isDarkBubble = false): React.ReactNode[] {
  const boldRegex = /\*\*([^*]+)\*\*/g;
  const nodes: React.ReactNode[] = [];
  let lastIdx = 0;
  let bMatch: RegExpExecArray | null;

  while ((bMatch = boldRegex.exec(rawText)) !== null) {
    if (bMatch.index > lastIdx) {
      nodes.push(rawText.slice(lastIdx, bMatch.index));
    }
    nodes.push(
      <strong
        key={`${keyPrefix}-b-${bMatch.index}`}
        className={isDarkBubble ? 'font-bold text-white underline decoration-blue-200/60' : 'font-bold text-slate-900'}
      >
        {bMatch[1]}
      </strong>
    );
    lastIdx = bMatch.index + bMatch[0].length;
  }
  if (lastIdx < rawText.length) {
    nodes.push(rawText.slice(lastIdx));
  }
  return nodes;
}

export function renderTextWithPolicyLinks(
  text: string,
  citations: RetrievedDocument[] | undefined,
  onOpenPolicyDoc: (docId: string, citations?: RetrievedDocument[]) => void,
  isDarkBubble = false
): React.ReactNode {
  if (!text) return null;
  const regex = /((?:\[|\()?(POL-[A-Z0-9_-]+)(?:\]|\))?)/g;
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    const fullMatch = match[1];
    const docCode = match[2];
    const matchStart = match.index;

    if (matchStart > lastIndex) {
      const textChunk = text.slice(lastIndex, matchStart);
      parts.push(...parseMarkdownBold(textChunk, `pre-${matchStart}`, isDarkBubble));
    }

    parts.push(
      <button
        key={`policy-${matchStart}-${docCode}`}
        type="button"
        onClick={() => onOpenPolicyDoc(docCode, citations)}
        className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 mx-0.5 rounded-md font-mono text-[11px] font-bold cursor-pointer transition-colors shadow-2xs align-baseline ${
          isDarkBubble
            ? 'text-blue-700 bg-white hover:bg-blue-50 border border-blue-200'
            : 'text-blue-700 bg-blue-100 hover:bg-blue-200 border border-blue-300/80'
        }`}
        title={`Click để mở xem toàn văn bản quy định ${docCode}`}
      >
        <FileText className="w-2.5 h-2.5 text-blue-600 inline mr-0.5" />
        <span>{docCode}</span>
      </button>
    );

    lastIndex = matchStart + fullMatch.length;
  }

  if (lastIndex < text.length) {
    const textChunk = text.slice(lastIndex);
    parts.push(...parseMarkdownBold(textChunk, `post-${lastIndex}`, isDarkBubble));
  }

  return parts;
}
