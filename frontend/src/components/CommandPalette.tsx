import { CornerDownLeft, MessageSquareText, Monitor, PanelsTopLeft, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Dialog, Kbd } from "@/components/ui/primitives";
import { cn } from "@/lib/cn";

export interface Command { id: string; group: string; label: string; hint?: string; icon: typeof Search; run: () => void }

/** Ctrl/⌘+K palette: jump to a tab, ask a sample question, or change theme. */
export function CommandPalette({ open, onOpenChange, commands }: {
  open: boolean; onOpenChange: (o: boolean) => void; commands: Command[];
}) {
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);
  const items = useMemo(() => {
    const s = q.trim().toLowerCase();
    return s ? commands.filter(c => `${c.group} ${c.label} ${c.hint ?? ""}`.toLowerCase().includes(s)) : commands;
  }, [q, commands]);

  useEffect(() => { if (open) { setQ(""); setActive(0); } }, [open]);
  useEffect(() => { setActive(0); }, [q]);
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const choose = (c: Command | undefined) => { if (!c) return; onOpenChange(false); window.setTimeout(c.run, 0); };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(a => Math.min(a + 1, items.length - 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive(a => Math.max(a - 1, 0)); }
    if (e.key === "Enter") { e.preventDefault(); choose(items[active]); }
  };

  let lastGroup = "";
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 animate-overlay bg-black/40 backdrop-blur-[2px]" />
        <Dialog.Content onKeyDown={onKey}
          className="fixed left-1/2 top-[12vh] z-50 w-[min(560px,calc(100vw-24px))] -translate-x-1/2 animate-fade-up overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface focus:outline-none">
          <Dialog.Title className="sr-only">Command palette</Dialog.Title>
          <Dialog.Description className="sr-only">Search commands and sample questions</Dialog.Description>
          <div className="flex items-center gap-3 border-b border-border px-4">
            <Search className="size-4 text-faint" aria-hidden />
            <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Type a command or search sample questions…"
              aria-label="Search commands" className="h-12 flex-1 bg-transparent text-[14px] text-text placeholder:text-faint focus:outline-none" />
            <Kbd>Esc</Kbd>
          </div>
          <ul ref={listRef} role="listbox" className="max-h-[50vh] overflow-y-auto p-2">
            {items.length === 0 && <li className="px-3 py-8 text-center text-[13px] text-muted">No matches.</li>}
            {items.map((c, i) => {
              const header = c.group !== lastGroup ? c.group : null;
              lastGroup = c.group;
              return (
                <li key={c.id}>
                  {header && <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-[0.08em] text-faint">{header}</p>}
                  <button type="button" role="option" aria-selected={i === active} data-index={i}
                    onMouseMove={() => setActive(i)} onClick={() => choose(c)}
                    className={cn("flex w-full items-center gap-3 rounded-[var(--radius-inner)] px-3 py-2 text-left text-[13px] transition-colors duration-100",
                      i === active ? "bg-primary text-on-primary" : "text-text")}>
                    <c.icon className="size-4 shrink-0 opacity-70" aria-hidden />
                    <span className="min-w-0 flex-1 truncate">{c.label}</span>
                    {c.hint && <span className="shrink-0 text-[11px] uppercase opacity-60">{c.hint}</span>}
                    {i === active && <CornerDownLeft className="size-3.5 shrink-0 opacity-70" aria-hidden />}
                  </button>
                </li>
              );
            })}
          </ul>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export const PaletteIcons = { MessageSquareText, Monitor, PanelsTopLeft };
