import * as Tabs from "@radix-ui/react-tabs";
import {
  BriefcaseMedical, ClipboardCheck, FlaskConical, Lock, MessagesSquare, Monitor, Moon, Search, Sun,
} from "lucide-react";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { CommandPalette, PaletteIcons, type Command } from "@/components/CommandPalette";
import { Card, Kbd, Skeleton, Tip, TooltipProvider } from "@/components/ui/primitives";
import { ASK_EVENT, CounsellorView } from "@/features/counsellor/CounsellorView";
// Code-split: the first screen only downloads the Counsellor view.
const GuardLab = lazy(() => import("@/features/guardlab/GuardLab").then(m => ({ default: m.GuardLab })));
const HirrxView = lazy(() => import("@/features/hirrx/HirrxView").then(m => ({ default: m.HirrxView })));
const EvalView = lazy(() => import("@/features/eval/EvalView").then(m => ({ default: m.EvalView })));

function TabFallback() {
  return (
    <Card><div className="space-y-3 p-5" aria-busy="true"><Skeleton className="h-6 w-48" /><Skeleton className="h-4 w-2/3" />
      {[0, 1, 2, 3, 4, 5].map(i => <Skeleton key={i} className="h-14" />)}</div></Card>
  );
}
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAsync } from "@/lib/useAsync";

type Tab = "counsellor" | "guard" | "hirrx" | "eval";
type Theme = "system" | "light" | "dark";
const TABS: { id: Tab; label: string; short: string; icon: typeof Sun }[] = [
  { id: "counsellor", label: "Counsellor Assist", short: "Counsellor", icon: MessagesSquare },
  { id: "guard", label: "Guard Lab", short: "Guard", icon: FlaskConical },
  { id: "hirrx", label: "Hirrx Match", short: "Hirrx", icon: BriefcaseMedical },
  { id: "eval", label: "Evaluation", short: "Eval", icon: ClipboardCheck },
];
const isTab = (t: string | null): t is Tab => TABS.some(x => x.id === t);

// Theme preference is a per-viewer convenience: storage may be unavailable, so it is optional.
function readTheme(): Theme {
  try { const t = localStorage.getItem("cgprr-theme"); return t === "light" || t === "dark" ? t : "system"; }
  catch { return "system"; }
}

function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => document.documentElement.classList.toggle("dark", theme === "dark" || (theme === "system" && mq.matches));
    apply();
    try { localStorage.setItem("cgprr-theme", theme); } catch { /* storage blocked */ }
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);
  return [theme, setTheme];
}

/** #q=<question> asks on load; #tab=guard|hirrx|eval opens a tab. Handy for interview bookmarks. */
function useDeepLink(): { tab: Tab; question?: string } {
  return useMemo(() => {
    const p = new URLSearchParams(window.location.hash.slice(1));
    const t = p.get("tab");
    return { tab: isTab(t) ? t : "counsellor", question: p.get("q")?.slice(0, 500) || undefined };
  }, []);
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="min-w-0 border-l border-border pl-3 sm:pl-4">
      <p className="text-lg font-semibold tabular-nums tracking-tight text-text sm:text-2xl">{value}</p>
      <p className="truncate text-[11.5px] text-muted sm:text-[12px]">{label}</p>
    </div>
  );
}

export function App() {
  const link = useDeepLink();
  const [tab, setTab] = useState<Tab>(link.tab);
  const [theme, setTheme] = useTheme();
  const [palette, setPalette] = useState(false);
  const health = useAsync(api.health, []);
  const examples = useAsync(api.examples, []);
  const evaluation = useAsync(api.evaluation, []);
  const nextTheme: Record<Theme, Theme> = { system: "light", light: "dark", dark: "system" };
  const ThemeIcon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(p => !p); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const commands = useMemo<Command[]>(() => [
    ...TABS.map(t => ({ id: `tab-${t.id}`, group: "Go to", label: t.label, icon: PaletteIcons.PanelsTopLeft, run: () => setTab(t.id) })),
    ...(examples.data ?? []).map(ex => ({
      id: `ask-${ex.label}`, group: "Ask a sample question", label: ex.question, hint: ex.lang, icon: PaletteIcons.MessageSquareText,
      run: () => { setTab("counsellor"); window.setTimeout(() => window.dispatchEvent(new CustomEvent(ASK_EVENT, { detail: ex.question })), 0); },
    })),
    ...(["light", "dark", "system"] as Theme[]).map(t => ({
      id: `theme-${t}`, group: "Theme", label: `Use ${t} theme`, icon: PaletteIcons.Monitor, run: () => setTheme(t),
    })),
  ], [examples.data, setTheme]);

  const template = evaluation.data?.runs.find(r => r.tag === "template");
  const shown = template?.metrics.numeric_faithfulness_shown;

  return (
    <TooltipProvider>
      <Tabs.Root value={tab} onValueChange={v => setTab(v as Tab)} className="min-h-dvh">
        <header className="sticky top-0 z-30 border-b border-border bg-bg/85 backdrop-blur-md">
          <div className="mx-auto flex h-14 max-w-[1400px] items-center gap-3 px-4 sm:px-6">
            <span className="grid size-8 shrink-0 place-items-center rounded-[var(--radius-inner)] bg-primary text-[15px] font-bold text-on-primary">C</span>
            <p className="truncate text-[14px] font-semibold tracking-tight text-text">CGPRR <span className="font-normal text-muted">Private AI</span></p>
            <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
              <button type="button" onClick={() => setPalette(true)}
                className="flex h-9 items-center gap-2 rounded-[var(--radius-inner)] border border-border px-2.5 text-[13px] text-muted transition-colors duration-150 hover:border-border-strong hover:text-text sm:w-56 sm:px-3">
                <Search className="size-4" /><span className="hidden flex-1 text-left sm:inline">Search or ask…</span>
                <span className="hidden gap-0.5 sm:flex"><Kbd>Ctrl</Kbd><Kbd>K</Kbd></span>
              </button>
              <Tip content={health.status === "success"
                ? <>Embedder: {health.data.embedder}<br />Generator: {health.data.generator}<br />No network calls leave this machine.</>
                : "Models run in this process; nothing is sent outside the machine."}>
                <span className="hidden h-9 items-center gap-1.5 rounded-[var(--radius-inner)] border border-border px-3 text-[12px] font-medium text-text md:inline-flex">
                  <Lock className="size-3.5" aria-hidden />Local only
                </span>
              </Tip>
              <Tip content={`Theme: ${theme}`}>
                <button type="button" onClick={() => setTheme(nextTheme[theme])} aria-label={`Theme: ${theme}. Switch to ${nextTheme[theme]}`}
                  className="grid size-9 place-items-center rounded-[var(--radius-inner)] text-muted transition-colors duration-150 hover:bg-subtle hover:text-text">
                  <ThemeIcon className="size-4" />
                </button>
              </Tip>
            </div>
          </div>
          <Tabs.List aria-label="Sections" className="mx-auto flex max-w-[1400px] gap-1 overflow-x-auto px-2 scrollbar-none sm:px-4">
            {TABS.map(t => (
              <Tabs.Trigger key={t.id} value={t.id}
                className={cn("relative flex h-11 shrink-0 items-center gap-2 px-3 text-[13px] font-medium text-muted transition-colors duration-150",
                  "hover:text-text data-[state=active]:text-text",
                  "after:absolute after:inset-x-2 after:bottom-0 after:h-0.5 after:rounded-full after:bg-transparent after:transition-colors data-[state=active]:after:bg-primary")}>
                <t.icon className="size-4" aria-hidden /><span className="sm:hidden">{t.short}</span><span className="hidden sm:inline">{t.label}</span>
              </Tabs.Trigger>
            ))}
          </Tabs.List>
        </header>

        <section className="border-b border-border bg-dots">
          <div className="mx-auto grid max-w-[1400px] grid-cols-1 gap-5 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.2fr_1fr] lg:items-end">
            <div>
              <p className="mb-2 inline-flex items-center gap-2 rounded-full border border-border bg-surface px-2.5 py-1 text-[11.5px] font-medium text-muted">
                <span className="size-1.5 animate-pulse-dot rounded-full bg-primary" />Prototype on synthetic case data · runs on this machine
              </p>
              <h1 className="text-2xl font-semibold tracking-tight text-text sm:text-[34px] sm:leading-[1.15]">
                Grounded answers for families.<br className="hidden sm:block" /> Blind ranking for doctors.
              </h1>
              <p className="mt-2 max-w-xl text-[14px] text-muted">
                Every figure is checked against the official notice it cites, and resumes are ranked without name, gender, college or career gaps.
              </p>
            </div>
            <div className="grid grid-cols-3 gap-2 sm:gap-4">
              <Stat value={health.data ? `${health.data.citable}/${health.data.documents}` : "–"} label="documents citable" />
              <Stat value={shown === undefined ? "–" : `${Math.round(shown * 100)}%`} label="shown figures verified" />
              <Stat value="0" label="external calls" />
            </div>
          </div>
        </section>

        <main className="mx-auto max-w-[1400px] px-3 py-5 sm:px-6 sm:py-8">
          <Tabs.Content value="counsellor" forceMount hidden={tab !== "counsellor"} className="focus:outline-none">
            <CounsellorView initialQuestion={link.question} />
          </Tabs.Content>
          <Suspense fallback={<TabFallback />}>
            <Tabs.Content value="guard" className="focus:outline-none">{tab === "guard" && <GuardLab />}</Tabs.Content>
            <Tabs.Content value="hirrx" className="focus:outline-none">{tab === "hirrx" && <HirrxView />}</Tabs.Content>
            <Tabs.Content value="eval" className="focus:outline-none">{tab === "eval" && <EvalView />}</Tabs.Content>
          </Suspense>
        </main>
        <footer className="border-t border-border">
          <p className="mx-auto max-w-[1400px] px-4 py-5 text-[12px] text-faint sm:px-6">
            CGPRR group case prototype · all colleges, figures and candidates are synthetic · nothing leaves this machine
          </p>
        </footer>
      </Tabs.Root>
      <CommandPalette open={palette} onOpenChange={setPalette} commands={commands} />
    </TooltipProvider>
  );
}
