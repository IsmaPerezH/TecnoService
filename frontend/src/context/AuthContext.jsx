// Contexto global de sesión: guarda el usuario actual, inicio y cierre de sesión.
import React, { createContext, useContext, useState, useEffect } from 'react';
import api, { setSessionToken } from '../services/api';

const AuthContext = createContext();

// Provee el estado de sesión y las acciones de acceso a toda la aplicación.
export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [cargando, setCargando] = useState(true);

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
      .finally(() => setCargando(false));
  }, []);

  // Inicia sesión con usuario y contraseña y carga los datos del perfil.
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

  // Cierra la sesión en el servidor y limpia el usuario local.
  const logout = async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      // ignore
    }
    setSessionToken(null);
    setUser(null);
  };

  // Vuelve a consultar los datos actuales del usuario.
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
    <AuthContext.Provider value={{ user, setUser, refetchUser, login, logout, cargando, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  );
};

// Hook para leer la sesión actual desde cualquier componente.
// oxlint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);
