import { CornerDownRight, FileSearch, Info, ShieldAlert, ShieldCheck } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Card, CardHeader, EmptyState, SectionLabel, Skeleton, Tip } from "@/components/ui/primitives";
import { LANG_LABEL, REASON_LABEL, type AskResponse } from "@/lib/api";
import { cn } from "@/lib/cn";
import { Highlighted, StatusBadge } from "./shared";

const SESSION_HELP: Record<string, string> = {
  explicit: "The question named a session year.",
  relative: "Read from words like 'pichle saal' / 'last year'.",
  default: "No year given: the latest session is used, and the answer says so.",
};

function Row({ label, help, children }: { label: string; help?: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[104px_1fr] items-start gap-3 py-2 sm:grid-cols-[120px_1fr]">
      <dt className="flex items-center gap-1 text-[13px] text-muted">
        {label}
        {help && (
          <Tip content={help}>
            <button type="button" className="text-faint transition-colors duration-150 hover:text-text" aria-label={`About ${label}`}>
              <Info className="size-3.5" />
            </button>
          </Tip>
        )}
      </dt>
      <dd className="min-w-0 break-words text-[13px] text-text">{children}</dd>
    </div>
  );
}

export function AuditSkeleton() {
  return (
    <div className="space-y-6 p-4 sm:p-5" aria-busy="true" aria-label="Loading audit trail">
      <div className="space-y-3">
        {[0, 1, 2, 3, 4].map(i => (
          <div key={i} className="grid grid-cols-[120px_1fr] gap-3"><Skeleton className="h-4" /><Skeleton className="h-4 w-2/3" /></div>
        ))}
      </div>
      <Skeleton className="h-11" />
      <div className="space-y-2">{[0, 1, 2, 3, 4].map(i => <Skeleton key={i} className="h-10" />)}</div>
      <Skeleton className="h-28" />
    </div>
  );
}

export function AuditBody({ response, activeSource }: { response: AskResponse; activeSource: string | null }) {
  const sourceRefs = useRef<Record<string, HTMLElement | null>>({});
  useEffect(() => {
    if (activeSource) sourceRefs.current[activeSource]?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [activeSource]);
  const g = response.guard;

  return (
    <div className="space-y-7 p-4 sm:p-5">
      <dl className="divide-y divide-border">
        <Row label="Status"><span className="flex flex-wrap items-center gap-2"><StatusBadge status={response.status} />
          {response.reason && <span className="text-muted">{REASON_LABEL[response.reason] ?? response.reason}</span>}</span></Row>
        <Row label="Language">{LANG_LABEL[response.lang]}</Row>
        <Row label="Intent" help="Decided by rules, not by the model. No intent means the question is out of scope.">
          {response.intent ?? <span className="text-muted">none detected</span>}</Row>
        <Row label="Session" help={SESSION_HELP[response.filters.session_source]}>
          {response.filters.session ?? "-"} <span className="text-muted">({response.filters.session_source})</span></Row>
        <Row label="State" help="Hard filter applied before ranking: other states' notices are never candidates (Incident 1).">
          {response.filters.states.join(", ") || <span className="text-muted">any</span>}</Row>
        <Row label="College">{response.filters.colleges.join(", ") || <span className="text-muted">any</span>}</Row>
        <Row label="Generator">
          <span className="font-mono text-[12px]">{response.generator}</span>
          {response.auto_cited > 0 && <span className="text-muted"> · {response.auto_cited} citation(s) attached post hoc</span>}
        </Row>
      </dl>

      {g && (
        <div>
          <SectionLabel>Numeric guard</SectionLabel>
          <div className={cn("rounded-[var(--radius-inner)] border px-3 py-3",
            g.violations.length ? "border-danger/40 bg-danger-soft" : "border-border bg-subtle")}>
            <div className="flex items-center gap-2 text-[13px] font-medium">
              {g.violations.length
                ? <ShieldAlert className="size-4 text-danger" aria-hidden />
                : <ShieldCheck className="size-4 text-text" aria-hidden />}
              <span className={g.violations.length ? "text-danger" : "text-text"}>
                {g.numbers_supported} of {g.numbers_checked} figures found in the cited source
              </span>
            </div>
            <div className="mt-2.5 flex h-1.5 gap-0.5 overflow-hidden rounded-full" aria-hidden>
              {Array.from({ length: Math.max(g.numbers_checked, 1) }, (_, i) => (
                <span key={i} className={cn("flex-1 rounded-full", i < g.numbers_supported ? "bg-primary" : "bg-danger")} />
              ))}
            </div>
            {g.violations.map((v, i) => (
              <p key={i} className="mt-2 flex gap-1.5 font-mono text-[12px] text-danger">
                <CornerDownRight className="mt-0.5 size-3.5 shrink-0" aria-hidden />{v.kind}: {v.detail}
              </p>
            ))}
          </div>
        </div>
      )}

      {response.blocked_draft && (
        <div>
          <SectionLabel>Blocked draft · internal, never shown to families</SectionLabel>
          <p className="whitespace-pre-wrap rounded-[var(--radius-inner)] border border-dashed border-danger/50 px-3 py-2.5 text-[13px] text-muted line-through decoration-danger/60">
            {response.blocked_draft}
          </p>
        </div>
      )}

      <div>
        <SectionLabel>Retrieval · top {response.retrieval.length} of {response.n_candidates} after hard filters</SectionLabel>
        {response.retrieval.length === 0 ? (
          <p className="text-[13px] text-muted">No document passed the filters.</p>
        ) : (
          <ol className="space-y-1.5">
            {response.retrieval.map(h => {
              const used = h.cited || h.evidence;
              return (
                <li key={h.doc_id} className={cn("grid grid-cols-[20px_1fr_auto] items-center gap-3 rounded-[var(--radius-inner)] border px-3 py-2 transition-colors duration-150",
                  used ? "border-primary" : "border-border hover:bg-hover")}>
                  <span className={cn("grid size-5 place-items-center rounded-full text-[10px] font-semibold",
                    used ? "bg-primary text-on-primary" : "bg-subtle text-muted")}>{h.rank}</span>
                  <span className="min-w-0">
                    <span className="block font-mono text-[12px] text-text">{h.doc_id}</span>
                    <span className="block truncate text-[12px] text-muted" title={h.title}>{h.title}</span>
                  </span>
                  <Tip content={<>BM25 rank {h.bm25_rank ?? "none"} · dense rank {h.dense_rank}<br />RRF score {h.rrf.toFixed(4)}</>}>
                    <span className="flex items-center gap-2 text-[11px] tabular-nums text-muted">
                      <span className="hidden sm:inline">B{h.bm25_rank ?? "–"} · D{h.dense_rank}</span>
                      <span className="h-1.5 w-12 overflow-hidden rounded-full bg-subtle">
                        <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.min(100, (h.rrf / 0.0328) * 100)}%` }} />
                      </span>
                    </span>
                  </Tip>
                </li>
              );
            })}
          </ol>
        )}
      </div>

      {response.sources.length > 0 && (
        <div>
          <SectionLabel>Sources · figures in the answer are inverted</SectionLabel>
          <div className="space-y-3">
            {response.sources.map(s => (
              <article key={s.doc_id} ref={el => { sourceRefs.current[s.doc_id] = el; }}
                className={cn("rounded-[var(--radius-inner)] border px-4 py-3 transition-[border-color,box-shadow] duration-200",
                  activeSource === s.doc_id ? "border-primary ring-2 ring-primary/15" : "border-border")}>
                <p className="text-[13px] font-semibold text-text">
                  <span className="font-mono text-[12px] font-normal text-muted">{s.doc_id}</span> · {s.title}
                </p>
                <p className="mb-2 mt-0.5 text-[12px] text-faint">
                  {s.issuer} · issued {s.issued_on} · session {s.session ?? "n/a"} · {s.cited ? "cited" : "evidence shown to generator"}
                </p>
                <Highlighted text={s.text} marks={s.highlights} />
              </article>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function AuditPanel({ response, pending, activeSource }: {
  response: AskResponse | null; pending: boolean; activeSource: string | null;
}) {
  return (
    <Card className="lg:sticky lg:top-[124px] lg:max-h-[calc(100dvh-148px)] lg:overflow-y-auto">
      <CardHeader icon={FileSearch} title="Audit trail"
        description="Why this answer, from which documents, and what the guard checked." />
      {pending ? <AuditSkeleton /> : !response ? (
        <EmptyState icon={FileSearch} title="Nothing selected"
          description="Ask a question or click an answer to see its filters, retrieval ranks, guard result and sources." />
      ) : <AuditBody response={response} activeSource={activeSource} />}
    </Card>
  );
}
