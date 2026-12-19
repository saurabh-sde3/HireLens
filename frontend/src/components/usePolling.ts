import { useEffect, useRef } from "react";

/** Call `fn` every `ms` while `active` is true. */
export function usePolling(fn: () => unknown, active: boolean, ms = 2000) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => ref.current(), ms);
    return () => clearInterval(id);
  }, [active, ms]);
}
