import React, { createContext, useContext, useState, useEffect } from 'react';
import api, { setSessionToken } from '../services/api';

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    try {
      localStorage.removeItem('tsee_token');
      localStorage.removeItem('tsee_user');
    } catch {
      // ignore
    }

    api.get('/auth/me', { _silentAuthCheck: true })
      .then((res) => setUser(res.data))
      .catch(() => {
        setSessionToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (username, password) => {
    const formData = new URLSearchParams();
    formData.append('username', username);
    formData.append('password', password);

    const res = await api.post('/auth/login', formData, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    setSessionToken(res.data?.access_token || null);

    const userRes = await api.get('/auth/me');
    setUser(userRes.data);
    return userRes.data;
  };

  const logout = async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // ignore
    }
    setSessionToken(null);
    setUser(null);
  };

  const refetchUser = async () => {
    try {
      const res = await api.get('/auth/me');
      setUser(res.data);
      return res.data;
    } catch {
      // ignore
    }
  };

  return (
    <AuthContext.Provider value={{ user, setUser, refetchUser, login, logout, loading, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
