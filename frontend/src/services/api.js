import axios from 'axios';

const hostname = typeof window !== 'undefined' ? window.location.hostname : '127.0.0.1';
const protocol = typeof window !== 'undefined' && window.location.protocol === 'https:' ? 'https:' : 'http:';
const apiHost = hostname || '127.0.0.1';
const defaultBaseUrl =
  protocol === 'https:' ? '/api/v1' : `${protocol}//${apiHost}:8000/api/v1`;

let inMemoryToken = null;

export const setSessionToken = (token) => {
  inMemoryToken = token || null;
  try {
    localStorage.removeItem('tsee_token');
    localStorage.removeItem('tsee_user');
  } catch {
    // ignore
  }
};

const api = axios.create({
  baseURL: import.meta.env?.VITE_API_URL || defaultBaseUrl,
  timeout: 20000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
    'X-Requested-With': 'TSEE',
  },
});

api.interceptors.request.use((config) => {
  if (inMemoryToken) {
    config.headers.Authorization = `Bearer ${inMemoryToken}`;
  }
  return config;
});

const RUTAS_PUBLICAS = ['/login', '/portal', '/aviso-corte'];

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const enRutaPublica = RUTAS_PUBLICAS.some((r) => window.location.pathname.startsWith(r));
    const esCheckInicial = error.config?.url?.endsWith('/auth/me') && error.config?._silentAuthCheck;
    if (error.response && error.response.status === 401 && !enRutaPublica && !esCheckInicial) {
      inMemoryToken = null;
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export const getBackendOrigin = () => {
  try {
    return new URL(api.defaults.baseURL, window.location.origin).origin;
  } catch {
    return `${protocol}//${apiHost}:8000`;
  }
};

export default api;
