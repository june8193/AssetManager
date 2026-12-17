import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient, subscribeUnauthorized } from '../services/apiClient';

const DEFAULT_AUTH_CONTEXT = {
  status: 'authenticated',
  user: null,
  authError: null,
  isViewer: false,
  isAdmin: true,
  devRoleSwitcherEnabled: false,
  logout: async () => {},
  refreshAuth: async () => {},
  switchDevRole: async () => {},
};

const AuthContext = createContext(DEFAULT_AUTH_CONTEXT);

/**
 * 전역 인증 상태 및 401 세션 만료 복구를 관리하는 AuthProvider
 */
export function AuthProvider({ children }) {
  const [status, setStatus] = useState('loading'); // 'loading' | 'authenticated' | 'unauthenticated'
  const [user, setUser] = useState(null);
  const [authError, setAuthError] = useState(null);
  const [devRoleSwitcherEnabled, setDevRoleSwitcherEnabled] = useState(false);

  const refreshAuth = useCallback(async () => {
    try {
      const data = await apiClient.get('/api/auth/me');
      setDevRoleSwitcherEnabled(Boolean(data?.dev_role_switcher_enabled));
      if (data && data.authenticated) {
        setUser({
          email: data.email || null,
          name: data.name || null,
          picture: data.picture || null,
          role: data.role || null,
          auth_method: data.auth_method || null,
        });
        setAuthError(null);
        setStatus('authenticated');
      } else {
        setUser(null);
        setStatus('unauthenticated');
      }
    } catch {
      setUser(null);
      setDevRoleSwitcherEnabled(false);
      setStatus('unauthenticated');
    }
  }, []);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  useEffect(() => {
    const unsubscribe = subscribeUnauthorized(() => {
      setUser(null);
      setAuthError('세션이 만료되었거나 인증이 필요합니다. 다시 로그인해 주세요.');
      setStatus('unauthenticated');
    });
    return unsubscribe;
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiClient.post('/api/auth/logout');
    } catch {
      // 서버 로그아웃 실패 시에도 클라이언트 인증 상태는 즉시 초기화
    } finally {
      setUser(null);
      setAuthError(null);
      setStatus('unauthenticated');
    }
  }, []);

  const switchDevRole = useCallback(async (nextRole) => {
    await apiClient.post('/api/auth/dev/role', { role: nextRole });
    await refreshAuth();
  }, [refreshAuth]);

  const isViewer = user?.role === 'viewer';
  const isAdmin = user?.role === 'admin';

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        authError,
        isViewer,
        isAdmin,
        devRoleSwitcherEnabled,
        logout,
        refreshAuth,
        switchDevRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

/**
 * 현재 인증 컨텍스트를 반환하는 훅
 */
export function useAuth() {
  return useContext(AuthContext);
}
