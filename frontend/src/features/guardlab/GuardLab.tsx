import { Check, FlaskConical, Library, Loader2, Search, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { Badge, Card, CardHeader, EmptyState, ErrorState, SectionLabel, Skeleton, Tip } from "@/components/ui/primitives";
import { api, type CorpusDoc, type GuardResponse } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAsync } from "@/lib/useAsync";
import { Highlighted } from "../counsellor/shared";

interface Preset { label: string; note: string; answer: string; docs: string[] }
const PRESETS: Preset[] = [
  { label: "Valid answer", note: "Every figure is in the document cited in its sentence.",
    answer: "The Haryana bond for 2026-27 is INR 10,00,000 with 5 years of service [BOND-HR-2026].", docs: ["BOND-HR-2026", "BOND-WB-2026"] },
  { label: "Incident 1", note: "West Bengal's ₹5 lakh, cited as the Haryana notice. Both notices are available, so checking all documents together would pass it.",
    answer: "The bond at the Haryana college is INR 5,00,000 [BOND-HR-2026].", docs: ["BOND-HR-2026", "BOND-WB-2026"] },
  { label: "Figure in words", note: "Spelled-out numbers are parsed, so words can't slip past.",
    answer: "The Haryana bond is five lakh rupees [BOND-HR-2026].", docs: ["BOND-HR-2026"] },
  { label: "Hindi number words", note: "'paanch lakh' = ₹5,00,000.",
    answer: "Haryana ka bond paanch lakh hai [BOND-HR-2026].", docs: ["BOND-HR-2026"] },
  { label: "Unit trick", note: "The source has '5 years'; that does not license '₹5'.",
    answer: "The bond is INR 5 [BOND-HR-2026].", docs: ["BOND-HR-2026"] },
  { label: "Wrong session", note: "2025-26 is not in the 2026-27 notice.",
    answer: "The Aravali tuition for 2025-26 is INR 15,40,000 [FEE-HR-ARV-2026].", docs: ["FEE-HR-ARV-2026", "FEE-HR-ARV-2025"] },
  { label: "No citation", note: "A sentence with a figure must cite something.",
    answer: "The Haryana bond is INR 10,00,000.", docs: ["BOND-HR-2026"] },
  { label: "Invented doc ID", note: "Measured on Qwen2.5-0.5B: it made up this ID.",
    answer: "The bond is INR 10,00,000 [ARAVALI-HR-2026].", docs: ["BOND-HR-2026"] },
  { label: "Withdrawn figure", note: "₹9,57,000 was the typo in the withdrawn notice; the corrigendum says ₹9,75,000.",
    answer: "Ganga Kinare tuition for 2026-27 is INR 9,57,000 [FEE-BR-GKM-2026-C1].", docs: ["FEE-BR-GKM-2026-C1"] },
];

/** Claim text with each figure marked: inverted = supported, red strike = not supported. */
function MarkedClaim({ text, mentions }: { text: string; mentions: GuardResponse["mentions"] }) {
  const out: ReactNode[] = [];
  let cursor = 0;
  for (const m of mentions) {
    const at = text.indexOf(m.raw, cursor);
    if (at < 0) continue;
    out.push(text.slice(cursor, at));
    out.push(
      <Tip key={at} content={<>{m.kind} · value {m.key}<br />{m.supported ? "found in a document cited in this sentence" : "not in any document cited in this sentence"}</>}>
        <span className={cn("cursor-help rounded-[3px] px-1 py-px font-medium",
          m.supported ? "bg-text text-bg" : "bg-danger-soft text-danger line-through decoration-2")}>{m.raw}</span>
      </Tip>,
    );
    cursor = at + m.raw.length;
  }
  out.push(text.slice(cursor));
  return <p className="text-[15px] leading-loose text-text">{out.map((n, i) => <Fragment key={i}>{n}</Fragment>)}</p>;
}

function DocPicker({ docs, selected, onToggle }: { docs: CorpusDoc[]; selected: string[]; onToggle: (id: string) => void }) {
  const [q, setQ] = useState("");
  const list = docs.filter(d => !q || `${d.doc_id} ${d.title}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div>
      <div className="relative mb-2">
        <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden />
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Filter documents" aria-label="Filter documents"
          className="h-9 w-full rounded-[var(--radius-inner)] border border-border bg-surface pl-9 pr-3 text-[13px] text-text placeholder:text-faint focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/10" />
      </div>
      <ul className="max-h-[260px] space-y-1 overflow-y-auto pr-1">
        {list.map(d => {
          const on = selected.includes(d.doc_id);
          const retired = d.status !== "active";
          return (
            <li key={d.doc_id}>
              <button type="button" disabled={retired} onClick={() => onToggle(d.doc_id)} aria-pressed={on}
                title={retired ? `${d.status}: never indexed, so it can never be cited` : d.title}
                className={cn("flex w-full items-center gap-2.5 rounded-[var(--radius-chip)] px-2 py-1.5 text-left transition-colors duration-150",
                  on ? "bg-primary text-on-primary" : "hover:bg-subtle", retired && "cursor-not-allowed opacity-45")}>
                <span className={cn("grid size-4 shrink-0 place-items-center rounded-[4px] border",
                  on ? "border-on-primary" : "border-border-strong")}>{on && <Check className="size-3" strokeWidth={3} />}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-mono text-[11.5px]">{d.doc_id}</span>
                  <span className={cn("block truncate text-[11.5px]", on ? "opacity-70" : "text-muted")}>{d.title}</span>
                </span>
                {retired && <Badge tone="outline" className="h-5 text-[10px]">{d.status}</Badge>}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function GuardLab() {
  const docs = useAsync(api.documents, []);
  const [preset, setPreset] = useState(1);
  const [answer, setAnswer] = useState(PRESETS[1]!.answer);
  const [selected, setSelected] = useState<string[]>(PRESETS[1]!.docs);
  const [result, setResult] = useState<GuardResponse | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Live check: debounce typing, cancel stale requests.
  useEffect(() => {
    const ctrl = new AbortController();
    setChecking(true);
    const t = window.setTimeout(() => {
      api.guard(answer, selected, ctrl.signal)
        .then(r => { setResult(r); setError(null); setChecking(false); })
        .catch((e: unknown) => {
          if (e instanceof DOMException && e.name === "AbortError") return;
          setError(e instanceof Error ? e.message : String(e)); setChecking(false);
        });
    }, 250);
    return () => { window.clearTimeout(t); ctrl.abort(); };
  }, [answer, selected]);

  const byId = useMemo(() => new Map((docs.data ?? []).map(d => [d.doc_id, d])), [docs.data]);
  const supportedKeys = new Set((result?.mentions ?? []).filter(m => m.supported).map(m => m.raw));
  const choose = (i: number) => { const p = PRESETS[i]!; setPreset(i); setAnswer(p.answer); setSelected(p.docs); };
  const verdictOk = result?.ok ?? false;

  return (
    <div className="space-y-4 sm:space-y-6">
      <Card>
        <CardHeader icon={FlaskConical} title="Guard Lab"
          description="Write any draft answer and pick the documents it may cite. The numeric guard re-checks every figure as you type, with exactly the rules used in production." />
        <div className="border-b border-border px-4 py-3 sm:px-5">
          <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 scrollbar-none sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0">
            {PRESETS.map((p, i) => (
              <button key={p.label} type="button" onClick={() => choose(i)} aria-pressed={preset === i}
                className={cn("inline-flex h-8 shrink-0 items-center rounded-full border px-3 text-[12.5px] transition-colors duration-150",
                  preset === i ? "border-primary bg-primary text-on-primary" : "border-border text-text hover:border-primary")}>
                {p.label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-[12.5px] text-muted">{PRESETS[preset]?.note}</p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div className="space-y-5 border-b border-border p-4 sm:p-5 lg:border-b-0 lg:border-r">
            <div>
              <label htmlFor="draft" className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.08em] text-faint">Draft answer</label>
              <textarea id="draft" value={answer} rows={4} maxLength={1000}
                onChange={e => { setAnswer(e.target.value); setPreset(-1); }}
                className="w-full resize-y rounded-[var(--radius-inner)] border border-border-strong bg-surface px-3 py-2.5 font-mono text-[13px] leading-relaxed text-text transition-[border-color,box-shadow] duration-150 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/10" />
              <p className="mt-1 text-[12px] text-faint">Cite with [DOC-ID]. Try “ten lakh”, “₹10 lakh”, or a figure from another notice.</p>
            </div>
            <div>
              <SectionLabel className="flex items-center gap-1.5"><Library className="size-3.5" />Documents available to cite ({selected.length})</SectionLabel>
              {docs.status === "error" ? <ErrorState message={docs.error} onRetry={docs.reload} />
                : docs.status === "loading" ? <div className="space-y-1.5">{[0, 1, 2, 3, 4].map(i => <Skeleton key={i} className="h-10" />)}</div>
                : <DocPicker docs={docs.data} selected={selected}
                    onToggle={id => { setPreset(-1); setSelected(s => s.includes(id) ? s.filter(x => x !== id) : [...s, id].slice(-6)); }} />}
            </div>
          </div>

          <div className="space-y-5 p-4 sm:p-5" aria-live="polite">
            {error ? <ErrorState message={error} /> : !result ? <Skeleton className="h-24" /> : (
              <>
                <div className={cn("flex items-center gap-3 rounded-[var(--radius-inner)] border px-4 py-3 transition-colors duration-200",
                  verdictOk ? "border-primary bg-primary text-on-primary" : "border-danger bg-danger-soft text-danger")}>
                  {verdictOk ? <ShieldCheck className="size-5" /> : <ShieldAlert className="size-5" />}
                  <div className="flex-1">
                    <p className="text-[14px] font-semibold">{verdictOk ? "Passes the guard: this answer can be shown" : answer.trim() ? "Blocked: the family sees no answer" : "Type a draft answer"}</p>
                    <p className="text-[12px] opacity-80">{result.numbers_supported} of {result.numbers_checked} figures verified</p>
                  </div>
                  {checking && <Loader2 className="size-4 animate-spin" aria-label="Checking" />}
                </div>

                <div>
                  <SectionLabel>Figures, sentence by sentence</SectionLabel>
                  {result.claims.length === 0 ? <p className="text-[13px] text-muted">No sentences yet.</p> : (
                    <ol className="space-y-3">
                      {result.claims.map((c, i) => (
                        <li key={i} className="rounded-[var(--radius-inner)] border border-border px-4 py-3">
                          <MarkedClaim text={c.text} mentions={result.mentions.filter(m => m.claim === i)} />
                          <p className="mt-1 text-[11.5px] text-faint">
                            Cites: {c.citations.length ? c.citations.join(", ") : "nothing"}
                          </p>
                        </li>
                      ))}
                    </ol>
                  )}
                  <p className="mt-2 flex flex-wrap gap-3 text-[11.5px] text-muted">
                    <span className="flex items-center gap-1"><span className="rounded-[3px] bg-text px-1 text-bg">₹</span>verified</span>
                    <span className="flex items-center gap-1"><span className="rounded-[3px] bg-danger-soft px-1 text-danger line-through">₹</span>not in the cited source</span>
                  </p>
                </div>

                {result.violations.length > 0 && (
                  <div>
                    <SectionLabel>Why it is blocked</SectionLabel>
                    <ul className="space-y-1.5">
                      {result.violations.map((v, i) => (
                        <li key={i} className="flex gap-2 text-[12.5px] text-danger"><X className="mt-0.5 size-3.5 shrink-0" />
                          <span><span className="font-mono">{v.kind}</span>: {v.detail}</span></li>
                      ))}
                    </ul>
                  </div>
                )}

                <div>
                  <SectionLabel>Selected sources</SectionLabel>
                  {selected.length === 0 ? (
                    <EmptyState icon={Library} title="No documents selected" description="Pick at least one document the answer may cite." />
                  ) : (
                    <div className="space-y-2">
                      {selected.map(id => {
                        const d = byId.get(id);
                        return d ? (
                          <div key={id} className="rounded-[var(--radius-inner)] border border-border px-3 py-2.5">
                            <p className="mb-1 font-mono text-[11.5px] text-muted">{id}</p>
                            <Highlighted text={d.text} marks={[...supportedKeys].filter(k => d.text.includes(k))} className="text-[12.5px]" />
                          </div>
                        ) : null;
                      })}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
