import * as HoverCard from "@radix-ui/react-hover-card";
import { Ban, CheckCircle2, CircleHelp, ShieldX, type LucideIcon } from "lucide-react";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { Badge, type Tone } from "@/components/ui/primitives";
import type { Source, Status } from "@/lib/api";
import { cn } from "@/lib/cn";

export const STATUS_META: Record<Status, { tone: Tone; icon: LucideIcon; label: string }> = {
  answered: { tone: "solid", icon: CheckCircle2, label: "Answered" },
  refused: { tone: "outline", icon: Ban, label: "Refused" },
  clarify: { tone: "subtle", icon: CircleHelp, label: "Needs detail" },
  blocked: { tone: "danger", icon: ShieldX, label: "Blocked" },
};

export function StatusBadge({ status }: { status: Status }) {
  const m = STATUS_META[status];
  return <Badge tone={m.tone} icon={m.icon}>{m.label}</Badge>;
}

const CITATION = /\[([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?:\s*[,;]\s*[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)*)\]/g;

/** Reveal text word by word (cut before an unfinished "[" so citations never flash half-typed). */
export function useReveal(text: string, enabled: boolean): string {
  const [n, setN] = useState(enabled ? 0 : text.length);
  useEffect(() => {
    if (!enabled || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { setN(text.length); return; }
    setN(0);
    const step = Math.max(3, Math.ceil(text.length / 45));
    const id = window.setInterval(() => setN(v => {
      if (v >= text.length) { window.clearInterval(id); return v; }
      return Math.min(text.length, v + step);
    }), 16);
    return () => window.clearInterval(id);
  }, [text, enabled]);
  let shown = text.slice(0, n);
  const open = shown.lastIndexOf("[");
  if (open > shown.lastIndexOf("]")) shown = shown.slice(0, open);
  return shown;
}

/** Source text with each figure that also appears in the answer shown inverted. */
export function Highlighted({ text, marks, className }: { text: string; marks: string[]; className?: string }) {
  const base = cn("text-[13px] leading-relaxed text-muted", className);
  if (!marks.length) return <p className={base}>{text}</p>;
  const escaped = marks.map(s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pieces = text.split(new RegExp(`(${escaped.join("|")})`, "g"));
  const set = new Set(marks);
  return (
    <p className={base}>
      {pieces.map((p, i) => set.has(p)
        ? <mark key={i} className="rounded-[3px] bg-text px-1 py-px font-medium text-bg">{p}</mark>
        : <Fragment key={i}>{p}</Fragment>)}
    </p>
  );
}

function CitationChip({ id, active, source, onCite }: {
  id: string; active: boolean; source?: Source; onCite?: (id: string) => void;
}) {
  const chip = (
    <button type="button" onClick={e => { e.stopPropagation(); onCite?.(id); }} aria-label={`Open source ${id}`}
      className={cn("mx-0.5 inline-flex h-5 items-center rounded-[4px] border px-1.5 align-baseline font-mono text-[11px] transition-colors duration-150",
        active ? "border-primary bg-primary text-on-primary" : "border-border-strong bg-subtle text-text hover:border-primary")}>
      {id}
    </button>
  );
  if (!source) return chip;
  return (
    <HoverCard.Root openDelay={250} closeDelay={80}>
      <HoverCard.Trigger asChild>{chip}</HoverCard.Trigger>
      <HoverCard.Portal>
        <HoverCard.Content side="top" sideOffset={8} collisionPadding={12}
          className="z-50 w-[min(380px,calc(100vw-24px))] animate-fade-up rounded-[var(--radius-inner)] border border-border bg-surface p-4">
          <p className="font-mono text-[11px] text-muted">{source.doc_id}</p>
          <p className="mt-0.5 text-[13px] font-semibold text-text">{source.title}</p>
          <p className="mb-2 text-[11px] text-faint">{source.issuer} · issued {source.issued_on}</p>
          <Highlighted text={source.text} marks={source.highlights} className="text-[12.5px]" />
          <p className="mt-3 text-[11px] text-faint">Click to pin in the audit trail</p>
        </HoverCard.Content>
      </HoverCard.Portal>
    </HoverCard.Root>
  );
}

/** Answer text with "[DOC-ID]" markers rendered as citation chips with hover previews. */
export function AnswerText({ text, onCite, activeId, sources }: {
  text: string; onCite?: (docId: string) => void; activeId?: string | null; sources?: Source[];
}) {
  const byId = new Map((sources ?? []).map(s => [s.doc_id, s]));
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(CITATION)) {
    parts.push(text.slice(last, m.index));
    for (const id of (m[1] ?? "").split(/[,;]\s*/).map(s => s.trim())) {
      parts.push(<CitationChip key={`${m.index}-${id}`} id={id} active={activeId === id} source={byId.get(id)} onCite={onCite} />);
    }
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return <p className="text-[14px] leading-relaxed text-text">{parts.map((p, i) => <Fragment key={i}>{p}</Fragment>)}</p>;
}
