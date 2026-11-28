import { useCallback, useEffect, useRef, useState } from "react";

export type AsyncState<T> =
  | { status: "loading"; data?: T }
  | { status: "error"; error: string; data?: T }
  | { status: "success"; data: T };

/** Runs `fn` whenever `deps` change; stale responses are ignored. Keeps the last data while reloading. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]): AsyncState<T> & { reload: () => void } {
  const [state, setState] = useState<AsyncState<T>>({ status: "loading" });
  const [tick, setTick] = useState(0);
  const call = useRef(0);

  useEffect(() => {
    const id = ++call.current;
    setState(s => ({ status: "loading", data: s.data }));
    fn().then(
      data => { if (id === call.current) setState({ status: "success", data }); },
      (err: unknown) => {
        if (id === call.current) {
          setState(s => ({ status: "error", error: err instanceof Error ? err.message : String(err), data: s.data }));
        }
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick(t => t + 1), []);
  return { ...state, reload };
}
