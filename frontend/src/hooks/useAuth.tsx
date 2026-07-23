// Anmeldezustand als eine Quelle fuer die ganze App.
//
// Die Session steckt in einem httponly-Cookie (api.ts) — es gibt also kein Token
// zu verwalten. Was dieser Hook haelt, ist nur die Antwort auf „wer ist das?":
// `undefined` solange /auth/me laeuft, `null` fuer „nicht angemeldet", sonst der
// Nutzer. Die Guards in App.tsx unterscheiden genau diese drei Faelle — ohne
// `undefined` wuerde beim ersten Rendern jeder eingeloggte Nutzer kurz auf die
// Landingpage geworfen.

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import * as api from "../api";
import type { LoginPayload, RegisterPayload, User } from "../types";

interface AuthApi {
  user: User | null | undefined;
  login: (payload: LoginPayload) => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  logout: () => Promise<void>;
  deleteAccount: () => Promise<void>;
  // Nach Aenderungen am Profil (z. B. Fokus) den Nutzer neu ziehen.
  reload: () => Promise<void>;
}

const AuthContext = createContext<AuthApi | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  const login = useCallback(async (payload: LoginPayload) => {
    const next = await api.login(payload);
    setUser(next);
    return next;
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    const next = await api.register(payload);
    setUser(next);
    return next;
  }, []);

  const logout = useCallback(async () => {
    // Auch wenn der Server zickt: lokal abmelden, sonst haengt der Nutzer fest.
    try {
      await api.logout();
    } finally {
      setUser(null);
    }
  }, []);

  const deleteAccount = useCallback(async () => {
    try {
      await api.deleteAccount();
    } finally {
      setUser(null);
    }
  }, []);

  const reload = useCallback(async () => {
    try {
      setUser(await api.me());
    } catch {
      setUser(null);
    }
  }, []);

  const value = useMemo<AuthApi>(
    () => ({ user, login, register, logout, deleteAccount, reload }),
    [user, login, register, logout, deleteAccount, reload],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthApi {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth() braucht einen AuthProvider darueber.");
  return context;
}

// Der angemeldete Nutzer fuer alles hinter dem Auth-Guard: dort ist er
// garantiert da, und die Seiten sollen nicht jedes Mal auf null pruefen muessen.
export function useCurrentUser(): User {
  const { user } = useAuth();
  if (!user) throw new Error("useCurrentUser() nur hinter dem Auth-Guard benutzen.");
  return user;
}
