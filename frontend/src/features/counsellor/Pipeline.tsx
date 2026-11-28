import { Check, Minus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { LANG_LABEL, REASON_LABEL, type AskResponse } from "@/lib/api";
import { cn } from "@/lib/cn";

type StepState = "done" | "stop" | "fail" | "skip" | "active" | "idle";
interface Step { key: string; label: string; detail: string; state: StepState }

const STAGES = ["Understand", "Filter", "Retrieve", "Generate", "Verify"] as const;

// Where each refusal or block reason stops the pipeline (index into STAGES).
const STOP_AT: Record<string, { at: number; state: "stop" | "fail" }> = {
  broker_risk: { at: 0, state: "stop" }, unknown_session: { at: 0, state: "stop" }, out_of_scope: { at: 0, state: "stop" },
  "missing_entity:college": { at: 2, state: "stop" }, "missing_entity:state": { at: 2, state: "stop" },
  unsupported_quota: { at: 2, state: "stop" }, not_in_sources: { at: 2, state: "stop" },
  generator_declined: { at: 3, state: "stop" },
  numeric_guard: { at: 4, state: "fail" }, missing_figure: { at: 4, state: "fail" }, script_mismatch: { at: 4, state: "fail" },
};

function steps(r: AskResponse): Step[] {
  const f = r.filters;
  const where = [f.colleges[0] ?? f.states.join(", "), f.session].filter(Boolean).join(" · ");
  const details = [
    `${LANG_LABEL[r.lang]} · ${r.intent ?? "no intent"}`,
    where || "no entity filter",
    `${r.n_candidates} candidates → top ${r.retrieval.length}`,
    r.auto_cited ? `${r.generator.split("/").pop()} · ${r.auto_cited} auto-cited` : r.generator.replace("-extractive-stub", ""),
    r.guard ? `${r.guard.numbers_supported}/${r.guard.numbers_checked} figures verified` : "no figures",
  ];
  const stop = r.reason ? STOP_AT[r.reason] : undefined;
  return STAGES.map((label, i) => {
    let state: StepState = "done";
    let detail = details[i] ?? "";
    if (stop) {
      if (i === stop.at) { state = stop.state; detail = REASON_LABEL[r.reason] ?? r.reason; }
      else if (i > stop.at) { state = "skip"; detail = "not reached"; }
    }
    return { key: label, label, detail, state };
  });
}

const ICON: Partial<Record<StepState, typeof Check>> = { done: Check, fail: X, stop: Minus, skip: Minus };

/** The five stages a question goes through. Animates while the request is in flight. */
export function Pipeline({ response, pending }: { response?: AskResponse; pending: boolean }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!pending) return;
    setTick(0);
    const id = window.setInterval(() => setTick(t => Math.min(t + 1, STAGES.length - 1)), 180);
    return () => window.clearInterval(id);
  }, [pending]);

  const list: Step[] = response && !pending ? steps(response)
    : STAGES.map((label, i) => ({ key: label, label, detail: i < tick ? "done" : i === tick ? "working…" : "",
        state: i < tick ? "done" : i === tick ? "active" : "idle" }));

  return (
    <ol className="grid grid-cols-5 gap-1.5" aria-label="Answer pipeline">
      {list.map((s, i) => {
        const Icon = ICON[s.state];
        return (
          <li key={s.key} className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className={cn("grid size-5 shrink-0 place-items-center rounded-full border text-[10px] transition-colors duration-200",
                s.state === "done" && "border-primary bg-primary text-on-primary",
                s.state === "fail" && "border-danger bg-danger text-white",
                s.state === "stop" && "border-primary bg-surface text-text",
                s.state === "skip" && "border-dashed border-border-strong text-faint",
                s.state === "active" && "border-primary text-text",
                s.state === "idle" && "border-border text-faint")}>
                {Icon ? <Icon className="size-3" strokeWidth={3} aria-hidden />
                  : s.state === "active" ? <span className="size-1.5 animate-pulse-dot rounded-full bg-primary" /> : i + 1}
              </span>
              {i < list.length - 1 && (
                <span className={cn("h-px flex-1 transition-colors duration-200",
                  s.state === "done" ? "bg-primary" : "bg-border")} aria-hidden />
              )}
            </div>
            <p className={cn("mt-1.5 truncate text-[11px] font-semibold uppercase tracking-wide",
              s.state === "fail" ? "text-danger" : s.state === "skip" || s.state === "idle" ? "text-faint" : "text-text")}>
              {s.label}
            </p>
            <p className={cn("truncate text-[11px]", s.state === "fail" ? "text-danger" : "text-muted")} title={s.detail}>{s.detail}</p>
          </li>
        );
      })}
    </ol>
  );
}
