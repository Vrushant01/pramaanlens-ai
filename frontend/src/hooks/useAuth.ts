import { useCallback, useEffect, useState } from 'react';
import {
  bootstrapFirstAdmin,
  changeOwnPassword,
  fetchBootstrapStatus,
  fetchCurrentUser,
  loginAccount,
  logoutAccount,
} from '../api';
import type { BootstrapStatus, UserPublicItem } from '../types';

export function useAuth() {
  const [user, setUser] = useState<UserPublicItem | null>(null);
  const [bootstrapStatus, setBootstrapStatus] = useState<BootstrapStatus | null>(null);
  const [authLoading, setAuthLoading] = useState(true);

  const checkSession = useCallback(async () => {
    setAuthLoading(true);
    try {
      const bStatus = await fetchBootstrapStatus();
      setBootstrapStatus(bStatus);
      if (bStatus.authenticated === false) {
        setUser(null);
      } else {
        try {
          const current = await fetchCurrentUser();
          setUser(current);
        } catch {
          setUser(null);
        }
      }
    } catch {
      setUser(null);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    void checkSession();
  }, [checkSession]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await loginAccount(username, password);
    setUser(res.user);
    const bStatus = await fetchBootstrapStatus().catch(() => null);
    if (bStatus) setBootstrapStatus(bStatus);
    return res.user;
  }, []);

  const bootstrapAdmin = useCallback(
    async (username: string, fullName: string, password: string) => {
      await bootstrapFirstAdmin({ username, full_name: fullName, password });
      return login(username, password);
    },
    [login],
  );

  const logout = useCallback(async () => {
    await logoutAccount();
    setUser(null);
  }, []);

  const updatePassword = useCallback(async (currentPassword: string, newPassword: string) => {
    await changeOwnPassword(currentPassword, newPassword);
    const current = await fetchCurrentUser().catch(() => null);
    if (current) setUser(current);
  }, []);

  return {
    user,
    bootstrapStatus,
    authLoading,
    login,
    bootstrapAdmin,
    logout,
    updatePassword,
    checkSession,
  };
}
