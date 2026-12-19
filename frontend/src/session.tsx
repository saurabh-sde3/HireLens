import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, auth, type Me } from "./api";

type Session = {
  me: Me | null;
  loading: boolean;
  signIn: (token: string) => Promise<void>;
  signOut: () => void;
  refresh: () => Promise<void>;
};

const Ctx = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(!!auth.token);

  const refresh = useCallback(async () => {
    if (!auth.token) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      setMe(await api.me());
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const onOut = () => setMe(null);
    window.addEventListener("hirelens:signed-out", onOut);
    return () => window.removeEventListener("hirelens:signed-out", onOut);
  }, [refresh]);

  const signIn = useCallback(async (token: string) => {
    auth.set(token);
    setLoading(true);
    await refresh();
  }, [refresh]);

  const signOut = useCallback(() => {
    auth.clear();
    setMe(null);
  }, []);

  return <Ctx.Provider value={{ me, loading, signIn, signOut, refresh }}>{children}</Ctx.Provider>;
}

export function useSession() {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession outside provider");
  return s;
}
