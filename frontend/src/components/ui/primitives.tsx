// shadcn-style primitives on Radix, styled only through the monochrome tokens in index.css.
import * as DialogPrimitive from "@radix-ui/react-dialog";
import * as ToggleGroupPrimitive from "@radix-ui/react-toggle-group";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { X, type LucideIcon } from "lucide-react";
import { forwardRef, type ComponentPropsWithoutRef, type ReactNode } from "react";
import { cn } from "@/lib/cn";

// ------------------------------------------------------------------- Button
type ButtonVariant = "primary" | "outline" | "ghost";
type ButtonSize = "sm" | "md" | "icon";

const BUTTON_BASE =
  "inline-flex items-center justify-center gap-2 font-medium whitespace-nowrap select-none " +
  "transition-[background-color,border-color,color,transform] duration-150 active:scale-[0.98] " +
  "disabled:pointer-events-none disabled:opacity-40";
const BUTTON_VARIANT: Record<ButtonVariant, string> = {
  primary: "bg-primary text-on-primary hover:bg-primary-hover",
  outline: "border border-border bg-surface text-text hover:border-border-strong hover:bg-hover",
  ghost: "text-muted hover:bg-subtle hover:text-text",
};
const BUTTON_SIZE: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-[13px] rounded-[var(--radius-chip)]",
  md: "h-10 px-4 text-sm rounded-[var(--radius-inner)]",
  icon: "size-9 rounded-[var(--radius-inner)]",
};

export const Button = forwardRef<HTMLButtonElement,
  ComponentPropsWithoutRef<"button"> & { variant?: ButtonVariant; size?: ButtonSize }>(
  ({ className, variant = "primary", size = "md", type = "button", ...props }, ref) => (
    <button ref={ref} type={type}
      className={cn(BUTTON_BASE, BUTTON_VARIANT[variant], BUTTON_SIZE[size], className)} {...props} />
  ),
);
Button.displayName = "Button";

// --------------------------------------------------------------------- Card
export function Card({ className, ...props }: ComponentPropsWithoutRef<"section">) {
  return <section className={cn("rounded-[var(--radius-card)] border border-border bg-surface", className)} {...props} />;
}

export function CardHeader({ title, description, actions, icon: Icon, className }: {
  title: ReactNode; description?: ReactNode; actions?: ReactNode; icon?: LucideIcon; className?: string;
}) {
  return (
    <header className={cn("flex items-start gap-3 border-b border-border px-4 py-4 sm:px-5", className)}>
      {Icon && (
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-[var(--radius-inner)] border border-border bg-subtle text-text">
          <Icon className="size-4" aria-hidden />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <h2 className="text-[15px] font-semibold text-text">{title}</h2>
        {description && <p className="mt-0.5 text-[13px] text-muted">{description}</p>}
      </div>
      {actions}
    </header>
  );
}

export function SectionLabel({ children, className }: { children: ReactNode; className?: string }) {
  return <h3 className={cn("mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-faint", className)}>{children}</h3>;
}

// -------------------------------------------------------------------- Badge
export type Tone = "solid" | "outline" | "subtle" | "danger";
const TONE: Record<Tone, string> = {
  solid: "bg-primary text-on-primary border border-primary",
  outline: "border border-border-strong text-text",
  subtle: "bg-subtle text-muted border border-transparent",
  danger: "border border-danger/40 bg-danger-soft text-danger",
};

export function Badge({ tone = "subtle", className, children, icon: Icon }: {
  tone?: Tone; className?: string; children: ReactNode; icon?: LucideIcon;
}) {
  return (
    <span className={cn("inline-flex h-6 items-center gap-1 whitespace-nowrap rounded-[var(--radius-chip)] px-2 text-xs font-medium",
      TONE[tone], className)}>
      {Icon && <Icon className="size-3.5" aria-hidden />}
      {children}
    </span>
  );
}

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd className={cn("inline-flex h-5 min-w-5 items-center justify-center rounded-[4px] border border-border bg-subtle px-1 font-mono text-[11px] text-muted", className)}>
      {children}
    </kbd>
  );
}

// ----------------------------------------------------------------- Skeleton
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-shimmer rounded-[var(--radius-chip)] bg-subtle", className)} />;
}

// ----------------------------------------------------------- Empty / Error
export function EmptyState({ icon: Icon, title, description, action }: {
  icon: LucideIcon; title: string; description: string; action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <span className="mb-4 grid size-12 place-items-center rounded-full border border-dashed border-border-strong text-muted">
        <Icon className="size-5" aria-hidden />
      </span>
      <p className="text-sm font-semibold text-text">{title}</p>
      <p className="mt-1 max-w-sm text-[13px] text-muted">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="m-4 flex items-start gap-3 rounded-[var(--radius-inner)] border border-danger/30 bg-danger-soft px-4 py-3 sm:m-5">
      <p className="flex-1 text-[13px] text-danger">{message}</p>
      {onRetry && <Button size="sm" variant="outline" onClick={onRetry}>Retry</Button>}
    </div>
  );
}

// ------------------------------------------------------------------ Tooltip
export function Tip({ content, children, side }: { content: ReactNode; children: ReactNode; side?: "top" | "bottom" }) {
  return (
    <TooltipPrimitive.Root delayDuration={200}>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content sideOffset={6} side={side}
          className="z-50 max-w-xs animate-fade-up rounded-[var(--radius-chip)] bg-primary px-3 py-2 text-xs text-on-primary">
          {content}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
export const TooltipProvider = TooltipPrimitive.Provider;

// -------------------------------------------------------------- Segmented
export function Segmented<T extends string>({ value, onChange, items, label, className, size = "md" }: {
  value: T; onChange: (v: T) => void; items: { value: T; label: ReactNode; title?: string }[];
  label: string; className?: string; size?: "sm" | "md";
}) {
  return (
    <ToggleGroupPrimitive.Root type="single" value={value} aria-label={label}
      onValueChange={v => { if (v) onChange(v as T); }}
      className={cn("inline-flex max-w-full gap-0.5 overflow-x-auto rounded-[var(--radius-inner)] border border-border bg-subtle p-0.5 scrollbar-none", className)}>
      {items.map(it => (
        <ToggleGroupPrimitive.Item key={it.value} value={it.value} title={it.title}
          className={cn("shrink-0 whitespace-nowrap rounded-[var(--radius-chip)] font-medium text-muted transition-colors duration-150 hover:text-text",
            size === "sm" ? "h-7 px-2.5 text-[12px]" : "h-8 px-3 text-[13px]",
            "data-[state=on]:bg-primary data-[state=on]:text-on-primary")}>
          {it.label}
        </ToggleGroupPrimitive.Item>
      ))}
    </ToggleGroupPrimitive.Root>
  );
}

// ------------------------------------------------------------------- Switch
export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
      className="inline-flex h-8 items-center gap-2 rounded-[var(--radius-inner)] px-1 text-[13px] text-muted transition-colors duration-150 hover:text-text">
      <span className={cn("relative h-5 w-9 rounded-full border transition-colors duration-150",
        checked ? "border-primary bg-primary" : "border-border-strong bg-subtle")}>
        <span className={cn("absolute top-0.5 size-3.5 rounded-full transition-[left,background-color] duration-150",
          checked ? "left-[18px] bg-on-primary" : "left-0.5 bg-grey-3")} />
      </span>
      {label}
    </button>
  );
}

// -------------------------------------------------------------------- Sheet
/** Side panel on desktop, bottom sheet on phones. */
export function Sheet({ open, onOpenChange, title, description, children, side = "right" }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; description?: ReactNode;
  children: ReactNode; side?: "right" | "bottom";
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 animate-overlay bg-black/40 backdrop-blur-[2px]" />
        <DialogPrimitive.Content
          className={cn("fixed z-50 flex flex-col border-border bg-surface focus:outline-none",
            side === "right"
              ? "inset-x-0 bottom-0 max-h-[88dvh] animate-sheet-up rounded-t-[var(--radius-card)] border-t sm:inset-y-0 sm:left-auto sm:right-0 sm:max-h-none sm:w-[min(560px,100vw)] sm:animate-sheet-left sm:rounded-none sm:border-l sm:border-t-0"
              : "inset-x-0 bottom-0 max-h-[88dvh] animate-sheet-up rounded-t-[var(--radius-card)] border-t")}>
          <div className="mx-auto mt-2 h-1 w-10 rounded-full bg-border-strong sm:hidden" aria-hidden />
          <div className="flex items-start gap-3 border-b border-border px-5 py-4">
            <div className="min-w-0 flex-1">
              <DialogPrimitive.Title className="text-[15px] font-semibold text-text">{title}</DialogPrimitive.Title>
              {description
                ? <DialogPrimitive.Description className="mt-0.5 text-[13px] text-muted">{description}</DialogPrimitive.Description>
                : <DialogPrimitive.Description className="sr-only">Details</DialogPrimitive.Description>}
            </div>
            <DialogPrimitive.Close asChild>
              <Button variant="ghost" size="icon" aria-label="Close"><X className="size-4" /></Button>
            </DialogPrimitive.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

export const Dialog = DialogPrimitive;
