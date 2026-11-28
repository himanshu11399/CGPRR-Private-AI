import { ArrowUp, Check, Copy, FileSearch, MessagesSquare, RotateCcw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Button, Card, CardHeader, EmptyState, ErrorState, Kbd, Sheet, Skeleton, Tip } from "@/components/ui/primitives";
import { api, REASON_LABEL, type AskResponse } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAsync } from "@/lib/useAsync";
import { AuditBody, AuditPanel } from "./AuditPanel";
import { Pipeline } from "./Pipeline";
import { AnswerText, STATUS_META, StatusBadge, useReveal } from "./shared";

const STATUS_LABEL = Object.fromEntries(Object.entries(STATUS_META).map(([k, v]) => [k, v.label]));

const MAX_LEN = 500;
export const ASK_EVENT = "cgprr:ask";

type Turn =
  | { id: number; question: string; state: "pending" }
  | { id: number; question: string; state: "error"; error: string }
  | { id: number; question: string; state: "done"; response: AskResponse; fresh: boolean };

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <Tip content={done ? "Copied" : "Copy answer"}>
      <Button variant="ghost" size="sm" aria-label="Copy answer" className="h-7 px-2"
        onClick={async e => {
          e.stopPropagation();
          try { await navigator.clipboard.writeText(text); setDone(true); window.setTimeout(() => setDone(false), 1500); }
          catch { /* clipboard blocked: nothing to do */ }
        }}>
        {done ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
      </Button>
    </Tip>
  );
}

function AnswerBubble({ turn, selected, activeSource, onSelect, onCite, onAudit, onRetry }: {
  turn: Extract<Turn, { state: "done" }>; selected: boolean; activeSource: string | null;
  onSelect: () => void; onCite: (id: string) => void; onAudit: () => void; onRetry: () => void;
}) {
  const r = turn.response;
  const shown = useReveal(r.answer, turn.fresh);
  return (
    // A labelled group, not role="button": it contains real buttons (citations, copy, audit),
    // and nesting interactive roles is invalid for screen readers. Click or Enter selects it.
    <div role="group" aria-label={`Answer: ${STATUS_LABEL[r.status]}`} aria-current={selected || undefined} tabIndex={0}
      onClick={onSelect} onKeyDown={e => { if (e.key === "Enter" && e.target === e.currentTarget) onSelect(); }}
      className={cn("group w-full max-w-[92%] animate-fade-up cursor-pointer rounded-[var(--radius-card)] rounded-bl-[4px] border bg-surface px-4 py-3 text-left transition-[border-color,box-shadow] duration-150",
        selected ? "border-primary ring-2 ring-primary/10" : "border-border hover:border-border-strong",
        r.status === "blocked" && "border-danger/50")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <StatusBadge status={r.status} />
        {r.reason && <span className="text-[12px] text-muted">{REASON_LABEL[r.reason] ?? r.reason}</span>}
      </div>
      <AnswerText text={shown} activeId={selected ? activeSource : null} onCite={onCite} sources={r.sources} />
      <div className="-mb-1 mt-2 flex items-center gap-0.5 opacity-100 transition-opacity duration-150 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
        <CopyButton text={r.answer} />
        <Tip content="Ask again"><Button variant="ghost" size="sm" className="h-7 px-2" aria-label="Ask again"
          onClick={e => { e.stopPropagation(); onRetry(); }}><RotateCcw className="size-3.5" /></Button></Tip>
        <Button variant="ghost" size="sm" className="h-7 px-2 text-[12px] lg:hidden" onClick={e => { e.stopPropagation(); onAudit(); }}>
          <FileSearch className="size-3.5" />Audit trail
        </Button>
      </div>
    </div>
  );
}

export function CounsellorView({ initialQuestion }: { initialQuestion?: string }) {
  const examples = useAsync(api.examples, []);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [activeSource, setActiveSource] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [input, setInput] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const nextId = useRef(1);
  const scroller = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const busy = turns.some(t => t.state === "pending");

  const ask = useCallback(async (raw: string) => {
    const question = raw.trim();
    if (!question) { setInputError("Type a question first."); inputRef.current?.focus(); return; }
    if (question.length > MAX_LEN) { setInputError(`Keep it under ${MAX_LEN} characters (now ${question.length}).`); return; }
    setInputError(null);
    setInput("");
    const id = nextId.current++;
    setTurns(ts => [...ts.map(t => t.state === "done" ? { ...t, fresh: false } : t), { id, question, state: "pending" }]);
    setSelected(id);
    setActiveSource(null);
    try {
      const response = await api.ask(question);
      setTurns(ts => ts.map(t => t.id === id ? { id, question, state: "done", response, fresh: true } : t));
    } catch (err) {
      setTurns(ts => ts.map(t => t.id === id
        ? { id, question, state: "error", error: err instanceof Error ? err.message : String(err) } : t));
    }
  }, []);

  // Deep link (#q=...): ask once, even though StrictMode runs effects twice in development.
  const askedInitial = useRef(false);
  useEffect(() => {
    if (initialQuestion && !askedInitial.current) { askedInitial.current = true; void ask(initialQuestion); }
  }, [initialQuestion, ask]);

  // Command palette and other views can ask through a window event.
  useEffect(() => {
    const onAsk = (e: Event) => void ask((e as CustomEvent<string>).detail);
    window.addEventListener(ASK_EVENT, onAsk);
    return () => window.removeEventListener(ASK_EVENT, onAsk);
  }, [ask]);

  // "/" focuses the question box from anywhere on the page.
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) { e.preventDefault(); inputRef.current?.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" }); }, [turns.length, busy]);

  const current = turns.find(t => t.id === selected);
  const onSubmit = (e: FormEvent) => { e.preventDefault(); if (!busy) void ask(input); };
  const onInputKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowUp" && !input) {  // recall the last question
      const last = [...turns].reverse()[0];
      if (last) { e.preventDefault(); setInput(last.question); }
    }
  };
  const openSource = (id: number, docId: string) => {
    setSelected(id); setActiveSource(docId);
    if (window.matchMedia("(max-width: 1023px)").matches) setSheetOpen(true);
  };

  return (
    <div className="grid grid-cols-1 items-start gap-4 sm:gap-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <Card className="flex min-h-[calc(100dvh-220px)] flex-col lg:min-h-[640px]">
        <CardHeader icon={MessagesSquare} title="Counsellor Assist"
          description="Every figure must appear in an official notice cited in the same sentence, or the answer is blocked."
          actions={turns.length > 0 && (
            <Tip content="Clear conversation"><Button variant="ghost" size="icon" aria-label="Clear conversation"
              onClick={() => { setTurns([]); setSelected(null); }}><Trash2 className="size-4" /></Button></Tip>
          )} />

        <div className="border-b border-border px-4 py-3 sm:px-5">
          <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 scrollbar-none sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0">
            {examples.status === "loading" && ["w-24", "w-28", "w-32", "w-24", "w-28", "w-20"].map((w, i) => <Skeleton key={i} className={cn("h-8 shrink-0", w)} />)}
            {examples.status === "error" && <p className="text-[13px] text-danger">{examples.error}</p>}
            {examples.status === "success" && examples.data.map(ex => (
              <button key={ex.label} type="button" title={ex.question} disabled={busy} onClick={() => void ask(ex.question)}
                className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border border-border bg-surface px-3 text-[12.5px] text-text transition-[background-color,border-color,color] duration-150 hover:border-primary hover:bg-primary hover:text-on-primary disabled:opacity-40">
                {ex.label}
                <span className="text-[10px] font-semibold uppercase opacity-60">{ex.lang}</span>
              </button>
            ))}
          </div>
        </div>

        {current && current.state !== "error" && (
          <div className="border-b border-border bg-dots px-4 py-3 sm:px-5">
            <Pipeline pending={current.state === "pending"} response={current.state === "done" ? current.response : undefined} />
          </div>
        )}

        <div ref={scroller} className="flex min-h-[280px] flex-1 flex-col gap-4 overflow-y-auto px-4 py-5 sm:px-5 lg:max-h-[52vh]" aria-live="polite">
          {turns.length === 0 ? (
            <div className="m-auto">
              <EmptyState icon={MessagesSquare} title="Ask about fees, bonds, seats or dates"
                description="English, or Hindi and Bengali typed in Roman script. Start with the Incident 1 question."
                action={<Button size="sm" onClick={() => void ask("What is the bond at Aravali?")}>
                  Try “What is the bond at Aravali?”</Button>} />
            </div>
          ) : turns.map(t => (
            <div key={t.id} className="flex flex-col gap-2">
              <div className="ml-auto max-w-[85%] animate-fade-up rounded-[var(--radius-card)] rounded-br-[4px] bg-primary px-4 py-2.5 text-[14px] text-on-primary">
                {t.question}
              </div>
              {t.state === "pending" && (
                <div className="w-full max-w-[92%] space-y-2 rounded-[var(--radius-card)] rounded-bl-[4px] border border-border bg-surface px-4 py-3" aria-busy="true">
                  <Skeleton className="h-6 w-24" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-11/12" /><Skeleton className="h-4 w-2/3" />
                </div>
              )}
              {t.state === "error" && (
                <div role="alert" className="flex max-w-[92%] items-start gap-3 rounded-[var(--radius-card)] rounded-bl-[4px] border border-danger/30 bg-danger-soft px-4 py-3">
                  <p className="flex-1 text-[13px] text-danger">{t.error}</p>
                  <Button size="sm" variant="outline" onClick={() => void ask(t.question)}><RotateCcw className="size-3.5" />Retry</Button>
                </div>
              )}
              {t.state === "done" && (
                <AnswerBubble turn={t} selected={selected === t.id} activeSource={activeSource}
                  onSelect={() => { setSelected(t.id); setActiveSource(null); }}
                  onCite={id => openSource(t.id, id)}
                  onAudit={() => { setSelected(t.id); setSheetOpen(true); }}
                  onRetry={() => void ask(t.question)} />
              )}
            </div>
          ))}
        </div>

        <form onSubmit={onSubmit} noValidate className="border-t border-border px-4 py-4 sm:px-5">
          <div className={cn("flex items-center gap-2 rounded-[var(--radius-card)] border bg-surface p-1.5 pl-3 transition-[border-color,box-shadow] duration-150 focus-within:ring-2",
            inputError ? "border-danger focus-within:ring-danger/20" : "border-border-strong focus-within:border-primary focus-within:ring-primary/10")}>
            <label htmlFor="question" className="sr-only">Question</label>
            <input id="question" ref={inputRef} value={input} autoComplete="off" onKeyDown={onInputKey}
              onChange={e => { setInput(e.target.value); if (inputError) setInputError(null); }}
              placeholder="Aravali ka bond kitna hai?"
              aria-invalid={inputError ? true : undefined} aria-describedby={inputError ? "question-error" : "question-hint"}
              className="h-9 min-w-0 flex-1 bg-transparent text-[14px] text-text placeholder:text-faint focus:outline-none" />
            <Button type="submit" disabled={busy} aria-label="Ask" className="h-9 rounded-[var(--radius-inner)] px-3 sm:px-4">
              <ArrowUp className="size-4" /><span className="hidden sm:inline">Ask</span>
            </Button>
          </div>
          <div className="mt-2 flex min-h-5 items-center justify-between gap-4 text-[12px]">
            {inputError ? <p id="question-error" className="text-danger">{inputError}</p> : (
              <span id="question-hint" className="hidden items-center gap-1.5 text-faint sm:flex">
                <Kbd>/</Kbd> focus <Kbd>↑</Kbd> last question <Kbd>Ctrl</Kbd><Kbd>K</Kbd> commands
              </span>
            )}
            {input.length > MAX_LEN * 0.8 && (
              <span className={cn("ml-auto tabular-nums", input.length > MAX_LEN ? "text-danger" : "text-faint")}>{input.length}/{MAX_LEN}</span>
            )}
          </div>
        </form>
      </Card>

      <div className="hidden lg:block">
        {current?.state === "error" ? (
          <Card><ErrorState message={current.error} onRetry={() => void ask(current.question)} /></Card>
        ) : (
          <AuditPanel pending={current?.state === "pending"} response={current?.state === "done" ? current.response : null}
            activeSource={activeSource} />
        )}
      </div>

      <Sheet open={sheetOpen && current?.state === "done"} onOpenChange={setSheetOpen} title="Audit trail"
        description="Why this answer, from which documents, and what the guard checked.">
        {current?.state === "done" && <AuditBody response={current.response} activeSource={activeSource} />}
      </Sheet>
    </div>
  );
}
