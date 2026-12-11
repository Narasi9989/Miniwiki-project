import { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import { tokenStorage, UNAUTHORIZED_EVENT } from '../api/axiosClient';
import { authService } from '../services/authService';

export const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [initializing, setInitializing] = useState(true);

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      if (!tokenStorage.get()) {
        setInitializing(false);
        return;
      }
      try {
        const me = await authService.me();
        if (active) setUser(me);
      } catch {
        tokenStorage.clear();
      } finally {
        if (active) setInitializing(false);
      }
    }
    bootstrap();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, []);

  const applySession = useCallback((session) => {
    tokenStorage.set(session.access_token);
    tokenStorage.setRefresh(session.refresh_token);
    setUser(session.user);
    return session.user;
  }, []);

  const login = useCallback(
    async (email, password) => applySession(await authService.login(email, password)),
    [applySession],
  );

  const register = useCallback(
    async (payload) => applySession(await authService.register(payload)),
    [applySession],
  );

  const logout = useCallback(() => {
    const refreshToken = tokenStorage.getRefresh();
    tokenStorage.clear();
    setUser(null);
    authService.logout(refreshToken);
  }, []);

  const updateProfile = useCallback(async (payload) => {
    const updated = await authService.updateProfile(payload);
    setUser(updated);
    return updated;
  }, []);

  const hasRole = useCallback((...roles) => Boolean(user && roles.includes(user.role)), [user]);

  const value = useMemo(
    () => ({ user, initializing, isAuthenticated: Boolean(user), login, register, logout, updateProfile, hasRole }),
    [user, initializing, login, register, logout, updateProfile, hasRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
