import React, { createContext, useContext, useState, useEffect } from 'react';
import { login as apiLogin, getMe, setToken, clearToken, setOnUnauthorized } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setTokenState] = useState(() => sessionStorage.getItem('access_token'));
  const [user, setUser] = useState(() => {
    try {
      const stored = sessionStorage.getItem('user_info');
      return stored ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(true);

  const logout = () => {
    clearToken();
    setTokenState(null);
    setUser(null);
  };

  useEffect(() => {
    setOnUnauthorized(() => {
      logout();
    });
  }, []);

  useEffect(() => {
    async function initAuth() {
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const me = await getMe();
        setUser(me);
        sessionStorage.setItem('user_info', JSON.stringify(me));
      } catch {
        // If token invalid or expired, clear
        logout();
      } finally {
        setLoading(false);
      }
    }
    initAuth();
  }, [token]);

  const login = async (username, password) => {
    const res = await apiLogin(username, password);
    setToken(res.access_token);
    setTokenState(res.access_token);
    const userInfo = {
      user_id: res.user_id,
      username,
      role: res.role,
      hospital_id: res.hospital_id ?? null,
      hospital_name: res.hospital_name ?? null,
      patient_id: res.patient_id ?? null,
    };
    setUser(userInfo);
    sessionStorage.setItem('user_info', JSON.stringify(userInfo));
    return userInfo;
  };

  const value = {
    token,
    user,
    loading,
    login,
    logout,
    isAdmin: user?.role === 'admin',
    isHospitalAdmin: user?.role === 'hospital_admin',
    isDoctor: user?.role === 'doctor',
    isPatient: user?.role === 'patient',
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
