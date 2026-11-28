import { Check, ClipboardCheck, FlaskConical, X } from "lucide-react";
import { useState } from "react";
import { Badge, Card, CardHeader, EmptyState, ErrorState, Segmented, Skeleton } from "@/components/ui/primitives";
import { api, REASON_LABEL, type EvalRun, type GateRow } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAsync } from "@/lib/useAsync";
import { StatusBadge } from "../counsellor/shared";

const LABEL: Record<string, string> = {
  "recall@5": "Recall@5", MRR: "MRR", citation_precision: "Citation precision",
  numeric_faithfulness_generated: "Figures correct as generated",
  numeric_faithfulness_shown: "Figures correct as shown",
  refusal_accuracy: "Refuses the unanswerable", false_refusal: "False refusals",
  answer_accuracy: "Answer accuracy", blocked_by_guard: "Answers blocked", auto_cited_claims: "Citations attached post hoc",
};
const HELP: Record<string, string> = {
  "recall@5": "Relevant documents found in the top 5.",
  citation_precision: "Cited documents that are actually relevant.",
  numeric_faithfulness_shown: "Figures in answers families see that are in a cited source. Must be 1.00.",
  refusal_accuracy: "Unanswerable questions that were refused or clarified.",
  false_refusal: "Answerable questions that got no answer. Lower is better.",
  answer_accuracy: "Answerable questions answered with every expected figure.",
};

function GateCard({ g, runs }: { g: GateRow; runs: EvalRun[] }) {
  const lowerIsBetter = g.op === "<=";
  return (
    <div className="rounded-[var(--radius-inner)] border border-border p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-[13px] font-semibold text-text">{LABEL[g.metric] ?? g.metric}</p>
          <p className="mt-0.5 text-[11.5px] text-muted">{HELP[g.metric]}</p>
        </div>
        <span className="shrink-0 rounded-[4px] bg-subtle px-1.5 py-0.5 font-mono text-[11px] text-muted">{g.op} {g.threshold.toFixed(2)}</span>
      </div>
      <div className="mt-4 space-y-3">
        {runs.map(r => {
          const rg = r.gate.find(x => x.metric === g.metric);
          if (!rg) return null;
          const v = Number.isNaN(rg.value) ? 0 : rg.value;
          return (
            <div key={r.tag}>
              <div className="mb-1 flex items-center justify-between gap-2 text-[12px]">
                <span className="truncate text-muted">{r.tag === "template" ? "Template" : "Local LLM"}</span>
                <span className={cn("flex items-center gap-1 font-semibold tabular-nums", rg.pass ? "text-text" : "text-danger")}>
                  {rg.pass ? <Check className="size-3.5" /> : <X className="size-3.5" />}{v.toFixed(2)}
                </span>
              </div>
              <div className="relative h-2 rounded-full bg-subtle" aria-hidden>
                <span className="absolute inset-y-0 left-0 rounded-full transition-[width] duration-500"
                  style={{ width: `${Math.min(v, 1) * 100}%`, background: rg.pass ? "var(--primary)" : "var(--danger)" }} />
                <span className="absolute -inset-y-1 w-0.5 rounded-full bg-text/70" style={{ left: `${g.threshold * 100}%` }}
                  title={`${lowerIsBetter ? "max" : "min"} ${g.threshold}`} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function EvalView() {
  const ev = useAsync(api.evaluation, []);
  const [run, setRun] = useState("template");
  if (ev.status === "error") return <Card><ErrorState message={ev.error} onRetry={ev.reload} /></Card>;
  if (ev.status === "loading") {
    return <Card><div className="grid gap-3 p-5 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-36" />)}</div></Card>;
  }
  const runs = ev.data.runs;
  if (!runs.length) {
    return <Card><EmptyState icon={FlaskConical} title="No evaluation results yet"
      description="Run the evaluation once; results are read from results/eval_rows_*.json."
      action={<code className="rounded-[var(--radius-chip)] bg-subtle px-3 py-1.5 font-mono text-[12px]">uv run cgprr-eval</code>} /></Card>;
  }
  const first = runs[0]!;
  const selected = runs.find(r => r.tag === run) ?? first;
  const extra = Object.keys(first.metrics).filter(k => !first.gate.some(g => g.metric === k));

  return (
    <div className="space-y-4 sm:space-y-6">
      <Card>
        <CardHeader icon={ClipboardCheck} title="Release gate"
          description={`${first.n} golden questions · ${first.roman} in Roman Hindi/Bengali · ${first.unanswerable} unanswerable. The tick on each bar is the threshold.`}
          actions={<div className="hidden flex-col items-end gap-1 sm:flex">{runs.map(r => (
            <Badge key={r.tag} tone={r.gate.every(g => g.pass) ? "solid" : "danger"} icon={r.gate.every(g => g.pass) ? Check : X}>
              {r.tag === "template" ? "Template" : "Local LLM"} {r.gate.every(g => g.pass) ? "passes" : "fails"}</Badge>))}</div>} />
        <div className="grid gap-3 p-4 sm:grid-cols-2 sm:p-5 xl:grid-cols-3">
          {first.gate.map(g => <GateCard key={g.metric} g={g} runs={runs} />)}
        </div>
        <div className="overflow-x-auto border-t border-border px-4 py-4 sm:px-5">
          <table className="w-full min-w-[480px] text-[13px]">
            <thead><tr className="text-[11px] uppercase tracking-wide text-faint">
              <th className="pb-2 text-left font-semibold">Diagnostic</th>
              {runs.map(r => <th key={r.tag} className="pb-2 text-right font-semibold">{r.label}</th>)}
            </tr></thead>
            <tbody className="divide-y divide-border">
              {extra.map(k => (
                <tr key={k}><td className="py-2 text-muted">{LABEL[k] ?? k}</td>
                  {runs.map(r => {
                    const v = r.metrics[k] ?? Number.NaN;
                    return <td key={r.tag} className="py-2 text-right tabular-nums text-text">
                      {k === "blocked_by_guard" || k === "auto_cited_claims" ? Math.round(v) : Number.isNaN(v) ? "n/a" : v.toFixed(2)}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <CardHeader title={`Questions handled wrongly (${selected.wrong.length})`}
          description="Each is a documented failure. Template Q19 is the one the case rule forbids fixing: a total that appears in no source."
          actions={runs.length > 1 && <Segmented size="sm" label="Run" value={selected.tag} onChange={setRun}
            items={runs.map(r => ({ value: r.tag, label: r.tag === "template" ? "Template" : "LLM" }))} />} />
        {selected.wrong.length === 0 ? <p className="p-5 text-[13px] text-muted">None.</p> : (
          <ul className="divide-y divide-border">
            {selected.wrong.map(w => (
              <li key={w.id} className="grid gap-2 px-4 py-3 sm:grid-cols-[52px_1fr_190px] sm:px-5">
                <span className="font-mono text-[12px] text-faint">{w.id} · {w.lang}</span>
                <div className="min-w-0">
                  <p className="text-[13px] font-medium text-text">{w.question}</p>
                  <p className="mt-1 line-clamp-3 text-[12px] text-muted">{w.answer}</p>
                </div>
                <div className="space-y-1">
                  <StatusBadge status={w.status} />
                  {w.reason && <p className="text-[12px] text-muted">{REASON_LABEL[w.reason] ?? w.reason}</p>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
