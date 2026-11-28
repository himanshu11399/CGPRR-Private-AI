import {
  ArrowDown, ArrowUp, BriefcaseMedical, Check, ChevronRight, Eye, EyeOff, Scale, Search, Users,
} from "lucide-react";
import { AnimatePresence, LayoutGroup, motion } from "motion/react";
import { useMemo, useState } from "react";
import {
  Badge, Card, CardHeader, EmptyState, ErrorState, Segmented, SectionLabel, Sheet, Skeleton, Switch, Tip,
} from "@/components/ui/primitives";
import { api, type AuditResponse, type JobSummary, type RankedCandidate } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAsync } from "@/lib/useAsync";

type Scorer = "blind" | "baseline";
const pct = (x: number) => `${Math.round(x * 100)}%`;
const PARTS = [
  { key: "required_skills", label: "Required skills", max: 45, cls: "bg-grey-1" },
  { key: "preferred_skills", label: "Preferred skills", max: 10, cls: "bg-grey-2" },
  { key: "experience", label: "Relevant experience", max: 30, cls: "bg-grey-3" },
  { key: "semantic", label: "Semantic match", max: 15, cls: "bg-grey-4" },
] as const;

// ------------------------------------------------------------------- pieces
function Delta({ c, scorer }: { c: RankedCandidate; scorer: Scorer }) {
  const d = c.other_rank - c.rank;
  if (d === 0) return <span className="text-[11px] text-faint">–</span>;
  const up = d > 0;
  return (
    <Tip content={`Rank ${c.other_rank} under the ${scorer === "blind" ? "consultant baseline" : "blind scorer"}`}>
      <span className={cn("inline-flex items-center gap-0.5 text-[11px] font-semibold tabular-nums",
        up ? "text-text" : "text-danger")}>
        {up ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />}{Math.abs(d)}
      </span>
    </Tip>
  );
}

function ScoreBar({ c }: { c: RankedCandidate }) {
  const b = c.breakdown;
  return (
    <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-subtle" aria-hidden>
      {PARTS.map(p => <span key={p.key} className={cn(p.cls, !c.eligible && "opacity-40")} style={{ width: `${b[p.key]}%` }} />)}
      {b.adjustment > 0 && <span className="bg-transparent outline-1 -outline-offset-1 outline-dashed outline-grey-1" style={{ width: `${b.adjustment}%` }} />}
    </div>
  );
}

function CandidateRow({ c, scorer, onOpen }: { c: RankedCandidate; scorer: Scorer; onOpen: () => void }) {
  return (
    <motion.button layout="position" type="button" onClick={onOpen}
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      transition={{ layout: { type: "spring", stiffness: 420, damping: 38 }, opacity: { duration: 0.15 } }}
      className={cn("group grid w-full grid-cols-[32px_1fr_auto] items-center gap-x-3 gap-y-2 border-b border-border px-4 py-3 text-left transition-colors duration-150 hover:bg-hover sm:px-5",
        "md:grid-cols-[40px_minmax(0,1.2fr)_150px_104px_minmax(0,2.2fr)_16px] md:gap-4",
        !c.eligible && "text-muted")}>
      <span className="flex flex-col items-start gap-0.5 md:items-end">
        <span className={cn("text-[13px] font-semibold tabular-nums", c.eligible ? "text-text" : "text-faint")}>{c.rank}</span>
        <Delta c={c} scorer={scorer} />
      </span>
      <span className="min-w-0">
        <span className="block truncate font-medium text-text">{c.name}</span>
        <span className="font-mono text-[11px] text-faint">{c.id}</span>
      </span>
      <span className="col-start-3 row-start-1 md:col-start-auto md:row-start-auto">
        <span className="block text-right text-[15px] font-semibold tabular-nums text-text md:text-left md:text-[13px]">{c.score.toFixed(1)}</span>
        <span className="mt-1.5 hidden md:block"><ScoreBar c={c} /></span>
      </span>
      <span className="col-span-3 flex items-center gap-2 md:col-span-1">
        {c.eligible ? <Badge tone="solid" icon={Check}>Eligible</Badge> : <Badge tone="subtle">Not eligible</Badge>}
        <span className="flex-1 md:hidden"><ScoreBar c={c} /></span>
      </span>
      <span className="col-span-3 min-w-0 md:col-span-1">
        <span className="block text-[13px] text-text">{c.explanation[0]}</span>
        <span className="block text-[12px] text-muted">{c.explanation[1]}</span>
      </span>
      <ChevronRight className="hidden size-4 text-faint transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-text md:block" aria-hidden />
    </motion.button>
  );
}

function CandidateDetail({ c, scorer, topK }: { c: RankedCandidate; scorer: Scorer; topK: number }) {
  const b = c.breakdown;
  return (
    <div className="space-y-7 p-5">
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-[12px] text-muted">Score · {scorer === "blind" ? "blind scorer" : "consultant baseline"}</p>
          <p className="text-4xl font-semibold tabular-nums tracking-tight text-text">{c.score.toFixed(1)}</p>
        </div>
        <div className="text-right">
          <p className="text-[12px] text-muted">Rank</p>
          <p className="text-2xl font-semibold tabular-nums text-text">#{c.rank}
            <span className="ml-2 align-middle text-[13px] font-normal text-muted">vs #{c.other_rank} {scorer === "blind" ? "baseline" : "blind"}</span></p>
          <p className="text-[12px] text-muted">{c.rank <= topK && c.eligible ? `In the top-${topK} shortlist` : "Outside the shortlist"}</p>
        </div>
      </div>

      <div>
        <SectionLabel>Score breakdown</SectionLabel>
        <div className="flex h-3 overflow-hidden rounded-full bg-subtle">
          {PARTS.map(p => <span key={p.key} className={p.cls} style={{ width: `${b[p.key]}%` }} />)}
          {b.adjustment > 0 && <span className="outline-1 -outline-offset-1 outline-dashed outline-grey-1" style={{ width: `${b.adjustment}%` }} />}
        </div>
        <ul className="mt-3 space-y-2">
          {PARTS.map(p => (
            <li key={p.key} className="flex items-center gap-3 text-[13px]">
              <span className={cn("size-2.5 rounded-[2px]", p.cls)} />
              <span className="flex-1 text-muted">{p.label}</span>
              <span className="tabular-nums text-text">{b[p.key].toFixed(1)}<span className="text-faint"> / {p.max}</span></span>
            </li>
          ))}
          {b.adjustment !== 0 && (
            <li className="flex items-center gap-3 text-[13px]">
              <span className={cn("size-2.5 rounded-[2px]", b.adjustment < 0 ? "bg-danger" : "outline-1 outline-dashed outline-grey-1")} />
              <span className="flex-1 text-muted">Baseline adjustment (college bonus / gap penalty)</span>
              <span className={cn("tabular-nums", b.adjustment < 0 ? "text-danger" : "text-text")}>
                {b.adjustment > 0 ? "+" : ""}{b.adjustment.toFixed(1)}</span>
            </li>
          )}
        </ul>
      </div>

      <div>
        <SectionLabel>Explanation shown to HR</SectionLabel>
        <div className="rounded-[var(--radius-inner)] border border-border px-4 py-3">
          <p className="text-[13px] text-text">{c.explanation[0]}</p>
          <p className="mt-1 text-[12.5px] text-muted">{c.explanation[1]}</p>
        </div>
        {c.unmet.length > 0 && <p className="mt-2 text-[12.5px] text-muted">Unmet rules: {c.unmet.join("; ")}.</p>}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-[var(--radius-inner)] border border-primary p-4">
          <p className="mb-3 flex items-center gap-2 text-[13px] font-semibold text-text"><Eye className="size-4" />What the scorer sees</p>
          <dl className="space-y-2 text-[12.5px]">
            <div><dt className="text-faint">Degrees</dt><dd className="text-text">{c.seen.degrees.join(", ")}</dd></div>
            <div><dt className="text-faint">Years worked by setting</dt><dd className="text-text">
              {Object.entries(c.seen.years_by_setting).map(([k, v]) => `${k} ${v}`).join(" · ")}</dd></div>
            <div><dt className="text-faint">Publications</dt><dd className="text-text">{c.seen.publications}</dd></div>
            <div><dt className="text-faint">Skills</dt><dd className="mt-1 flex flex-wrap gap-1">
              {c.seen.skills.map(s => <Badge key={s} tone={c.required_matched.includes(s) ? "solid" : "outline"}>{s}</Badge>)}</dd></div>
          </dl>
        </div>
        <div className="rounded-[var(--radius-inner)] border border-dashed border-border-strong p-4">
          <p className="mb-3 flex items-center gap-2 text-[13px] font-semibold text-muted"><EyeOff className="size-4" />Never reaches the scorer</p>
          <ul className="space-y-1.5 text-[12.5px] text-muted">
            {c.hidden.map(h => <li key={h} className="flex items-center gap-2"><span className="h-px w-3 bg-faint" />{h}</li>)}
          </ul>
          <p className="mt-3 text-[11.5px] leading-relaxed text-faint">
            Values are withheld from this screen too. Gaps neither add nor subtract: experience counts years actually worked.
          </p>
        </div>
      </div>

      {c.required_missing.length > 0 && (
        <div>
          <SectionLabel>To verify at interview</SectionLabel>
          <div className="flex flex-wrap gap-1.5">{c.required_missing.map(s => <Badge key={s} tone="outline">{s}</Badge>)}</div>
        </div>
      )}
    </div>
  );
}

function RatioBar({ value, threshold }: { value: number; threshold: number }) {
  const max = 1.4;
  const ok = value >= threshold;
  return (
    <div className="flex items-center gap-2">
      <div className="relative h-2 w-24 rounded-full bg-subtle sm:w-32" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${Math.min(value / max, 1) * 100}%`, background: ok ? "var(--primary)" : "var(--danger)" }} />
        <span className="absolute -inset-y-1 w-px bg-text/60" style={{ left: `${(threshold / max) * 100}%` }} />
      </div>
      <span className={cn("w-10 text-right text-[13px] font-semibold tabular-nums", ok ? "text-text" : "text-danger")}>{value.toFixed(2)}</span>
    </div>
  );
}

function Fairness({ a }: { a: AuditResponse }) {
  return (
    <Card>
      <CardHeader icon={Scale} title="Fairness audit"
        description={<>Selected = eligible and in a job's top {a.top_k}, pooled over all jobs. Gender and college are synthetic and joined only after ranking.
          The tick marks the {a.threshold.toFixed(2)} four-fifths threshold.</>} />
      <div className="grid grid-cols-2 gap-3 px-4 pt-4 sm:px-5 sm:pt-5">
        {[["Incident 2 doctor · blind", a.incident2.rank_blind], ["Same doctor · baseline", a.incident2.rank_baseline]].map(([l, v]) => (
          <div key={String(l)} className="rounded-[var(--radius-inner)] border border-border px-4 py-3">
            <p className="text-[12px] text-muted">{l} (ICU job)</p>
            <p className="mt-1 text-3xl font-semibold tabular-nums tracking-tight text-text">#{v}</p>
          </div>
        ))}
      </div>
      <div className="space-y-4 p-4 sm:p-5">
        {a.rows.map(r => (
          <div key={r.scorer + r.pool} className="rounded-[var(--radius-inner)] border border-border p-3">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-[13px] font-semibold text-text">{r.scorer} <span className="font-normal text-muted">· {r.pool}</span></p>
              <p className="text-[12px] text-muted">women {pct(r.women_share_top10)} <span className="text-faint">(pool {pct(a.pool_women_share)})</span> · top-12 {pct(r.top_college_share_top10)} <span className="text-faint">(pool {pct(a.pool_top_college_share)})</span></p>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <div className="flex items-center justify-between gap-2"><span className="text-[12px] text-muted">Women / men</span><RatioBar value={r.ratio_women_men} threshold={a.threshold} /></div>
              <div className="flex items-center justify-between gap-2"><span className="text-[12px] text-muted">Other / top-12</span><RatioBar value={r.ratio_other_top} threshold={a.threshold} /></div>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function Counterfactual({ a }: { a: AuditResponse }) {
  return (
    <Card>
      <CardHeader icon={Users} title="Does a career gap lower the score?"
        description="Same worked years with the gap closed. The blind score must not move; the baseline shows what a gap penalty does." />
      <ul className="max-h-[520px] divide-y divide-border overflow-y-auto">
        {a.counterfactual.map(c => {
          const same = c.blind_with_gap === c.blind_gap_closed;
          const drop = c.baseline_gap_closed - c.baseline_with_gap;
          return (
            <li key={c.id + c.job} className="grid grid-cols-[1fr_auto] items-center gap-3 px-4 py-3 sm:px-5">
              <div className="min-w-0">
                <p className="truncate text-[13px] font-medium text-text">{c.name} <span className="font-mono text-[11px] font-normal text-faint">{c.id} · {c.job}</span></p>
                <p className="text-[12px] text-muted">{c.gap}</p>
              </div>
              <div className="flex items-center gap-3 text-right">
                <Tip content="Blind scorer: with gap → gap closed">
                  <span className={cn("inline-flex items-center gap-1 text-[13px] tabular-nums", same ? "text-text" : "font-semibold text-danger")}>
                    {same && <Check className="size-3.5" />}{c.blind_with_gap.toFixed(1)}</span>
                </Tip>
                <Tip content={`Baseline: ${c.baseline_with_gap.toFixed(1)} with gap, ${c.baseline_gap_closed.toFixed(1)} closed`}>
                  <span className="w-14 text-[12px] tabular-nums text-danger">−{drop.toFixed(1)}</span>
                </Tip>
              </div>
            </li>
          );
        })}
      </ul>
      <p className="border-t border-border px-4 py-3 text-[12px] text-muted sm:px-5">
        <Check className="mr-1 inline size-3.5" />blind score unchanged · <span className="text-danger">−x</span> points the baseline takes for the gap
      </p>
    </Card>
  );
}

function ListSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading candidates">
      {Array.from({ length: 8 }, (_, i) => (
        <div key={i} className="grid grid-cols-[32px_1fr_60px] items-center gap-4 border-b border-border px-5 py-4 md:grid-cols-[40px_1.2fr_150px_104px_2.2fr]">
          <Skeleton className="h-4 w-6" />
          <div className="space-y-1.5"><Skeleton className="h-4 w-32" /><Skeleton className="h-3 w-10" /></div>
          <Skeleton className="h-4 w-12" />
          <Skeleton className="hidden h-6 w-20 md:block" />
          <div className="hidden space-y-1.5 md:block"><Skeleton className="h-4 w-full" /><Skeleton className="h-3 w-4/5" /></div>
        </div>
      ))}
    </div>
  );
}

// --------------------------------------------------------------------- view
export function HirrxView() {
  const jobs = useAsync(api.jobs, []);
  const [jobId, setJobId] = useState("J1");
  const [scorer, setScorer] = useState<Scorer>("blind");
  const [query, setQuery] = useState("");
  const [eligibleOnly, setEligibleOnly] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const match = useAsync(() => api.match(jobId, scorer), [jobId, scorer]);
  const audit = useAsync(api.audit, []);
  const job: JobSummary | undefined = jobs.status === "success" ? jobs.data.find(j => j.id === jobId) : undefined;

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (match.data?.ranked ?? []).filter(c =>
      (!eligibleOnly || c.eligible) && (!q || c.name.toLowerCase().includes(q) || c.id.toLowerCase().includes(q)
        || c.seen.skills.some(s => s.toLowerCase().includes(q))));
  }, [match.data, query, eligibleOnly]);
  const open = match.data?.ranked.find(c => c.id === openId);
  const topK = match.data?.top_k ?? 10;

  return (
    <div className="space-y-4 sm:space-y-6">
      <Card>
        <CardHeader icon={BriefcaseMedical} title="Hirrx Match"
          description="Rules decide eligibility, a blind scorer ranks, and explanations come from the score features only. Click a candidate for the breakdown." />
        <div className="space-y-3 border-b border-border px-4 py-4 sm:px-5">
          <div className="flex flex-wrap items-center gap-2">
            {jobs.status === "success" ? (
              <>
                <select value={jobId} onChange={e => setJobId(e.target.value)} aria-label="Job"
                  className="h-9 w-full rounded-[var(--radius-inner)] border border-border bg-surface px-3 text-[13px] text-text md:hidden">
                  {jobs.data.map(j => <option key={j.id} value={j.id}>{j.id} · {j.title}</option>)}
                </select>
                <Segmented label="Job" value={jobId} onChange={setJobId} className="hidden md:inline-flex"
                  items={jobs.data.map(j => ({ value: j.id, label: `${j.id} · ${j.title}`, title: j.employer }))} />
              </>
            ) : jobs.status === "loading" ? <Skeleton className="h-9 w-full md:w-[640px]" /> : null}
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            <Segmented<Scorer> label="Scorer" value={scorer} onChange={setScorer}
              items={[{ value: "blind", label: <span className="flex items-center gap-1.5"><EyeOff className="size-3.5" />Blind</span> },
                      { value: "baseline", label: "Consultant baseline" }]} />
            <div className="relative min-w-[180px] flex-1 sm:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden />
              <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search name, ID or skill" aria-label="Search candidates"
                className="h-9 w-full rounded-[var(--radius-inner)] border border-border bg-surface pl-9 pr-3 text-[13px] text-text placeholder:text-faint transition-[border-color,box-shadow] duration-150 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/10" />
            </div>
            <Switch checked={eligibleOnly} onChange={setEligibleOnly} label="Eligible only" />
          </div>
          {job && (
            <p className="text-[12.5px] text-muted">
              {job.employer} · <span className="font-semibold text-text">{job.eligible}</span> of {job.applicants} eligible · {job.min_relevant_years}+ years in setting · needs {job.required_skills.join(", ")}
            </p>
          )}
          <p className={cn("rounded-[var(--radius-inner)] border px-3 py-2 text-[12.5px]",
            scorer === "blind" ? "border-border bg-subtle text-text" : "border-danger/40 bg-danger-soft text-danger")}>
            {scorer === "blind"
              ? "Blind scorer: never sees name, gender, college, gap records or dates. Arrows show the change from the consultant baseline."
              : "Consultant baseline (audit only): +12 for a 'top' college, −8 per gap year, −6 for any gap. Never used to rank real people."}
          </p>
        </div>

        <div className="hidden grid-cols-[40px_minmax(0,1.2fr)_150px_104px_minmax(0,2.2fr)_16px] gap-4 border-b border-border bg-subtle px-5 py-2 text-[11px] font-semibold uppercase tracking-wide text-faint md:grid">
          <span className="text-right">#</span><span>Candidate</span><span>Score</span><span>Eligibility</span><span>Explanation (two lines)</span><span />
        </div>
        {jobs.status === "error" ? <ErrorState message={jobs.error} onRetry={jobs.reload} />
          : match.status === "error" ? <ErrorState message={match.error} onRetry={match.reload} />
          : !match.data ? <ListSkeleton />
          : rows.length === 0 ? (
            <EmptyState icon={Search} title="No candidates match" description="Try a different search, or turn off 'Eligible only'."
              action={<button type="button" className="text-[13px] font-medium text-text underline underline-offset-4"
                onClick={() => { setQuery(""); setEligibleOnly(false); }}>Clear filters</button>} />
          ) : (
            <LayoutGroup>
              <div className={cn("transition-opacity duration-150", match.status === "loading" && "opacity-60")}>
                <AnimatePresence initial={false}>
                  {rows.map(c => (
                    <div key={c.id} className="contents">
                      <CandidateRow c={c} scorer={scorer} onOpen={() => setOpenId(c.id)} />
                      {c.rank === topK && !query && (
                        <motion.div layout="position" className="flex items-center gap-3 px-5 py-1.5 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-text">
                          <span className="h-px flex-1 bg-primary" />Top-{topK} shortlist<span className="h-px flex-1 bg-primary" />
                        </motion.div>
                      )}
                    </div>
                  ))}
                </AnimatePresence>
              </div>
            </LayoutGroup>
          )}
      </Card>

      <div className="grid grid-cols-1 items-start gap-4 sm:gap-6 xl:grid-cols-2">
        {audit.status === "success" ? (
          <><Fairness a={audit.data} /><Counterfactual a={audit.data} /></>
        ) : audit.status === "error" ? (
          <Card className="xl:col-span-2"><ErrorState message={audit.error} onRetry={audit.reload} /></Card>
        ) : (
          [0, 1].map(i => (
            <Card key={i}><div className="space-y-3 p-5"><Skeleton className="h-5 w-48" /><Skeleton className="h-4 w-3/4" />
              {[0, 1, 2, 3].map(j => <Skeleton key={j} className="h-14" />)}</div></Card>
          ))
        )}
      </div>

      <Sheet open={!!open} onOpenChange={o => { if (!o) setOpenId(null); }}
        title={open ? <span>{open.name} <span className="font-mono text-[12px] font-normal text-muted">{open.id}</span></span> : ""}
        description={match.data ? `${match.data.job.title} · ${match.data.job.employer}` : undefined}>
        {open && <CandidateDetail c={open} scorer={scorer} topK={topK} />}
      </Sheet>
    </div>
  );
}
