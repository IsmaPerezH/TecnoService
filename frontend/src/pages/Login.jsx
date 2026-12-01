// Pantalla de acceso al sistema con usuario y contraseña.
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Eye,
  EyeOff,
  RefreshCw,
  AlertCircle,
  AlertTriangle,
} from 'lucide-react';

// Formulario de inicio de sesión con aviso de mayúsculas activas.
export default function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [capsLockActivo, setCapsLockActivo] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();

  const keyUp = (e) => {
    if (e.getModifierState) {
      setCapsLockActivo(e.getModifierState('CapsLock'));
    }
  };

  // Valida credenciales y redirige al inicio si el acceso es correcto.
  const enviarForm = async (e) => {
    e.preventDefault();
    setError('');
    setCargando(true);

    try {
      await login(username, password);
      navigate('/');
    } catch (err) {
      if (!err.response) {
        setError('No se pudo conectar con el servidor (revisa red, firewall o CORS).');
      } else {
        setError(err.response.data?.detail || 'Usuario o contraseña incorrectos.');
      }
    } finally {
      setCargando(false);
    }
  };

  return (
    <div className="relative min-h-screen w-full flex items-center justify-center p-4 pt-16 overflow-hidden bg-side-950 font-sans antialiased">
      <img
        src="/login-bg.jpg"
        alt="Infraestructura de red TSEE"
        className="fixed inset-0 h-full w-full object-cover object-center select-none"
      />

      <div className="fixed inset-0 bg-side-950/60" />

      <div className="animate-scale-in relative z-10 w-full max-w-[360px] bg-side-950/90 backdrop-blur-[6px] border border-white/15 rounded-xl px-8 pt-16 pb-8 text-white shadow-[0_16px_40px_rgba(14,22,48,0.65)]">
        <div className="absolute -top-12 left-1/2 -translate-x-1/2 h-24 w-24 rounded-full bg-white border-4 border-brand-600 shadow-md flex items-center justify-center p-2.5">
          <img
            src="/logo-tsee.png"
            alt="Tecno Service Eben-Ezer"
            className="w-full h-full object-contain"
          />
        </div>

        <div className="text-center mb-6">
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Iniciar Sesión
          </h1>
        </div>

        {error && (
          <div role="alert" className="mb-5 flex items-center gap-2 rounded-lg border border-red-400/40 bg-red-950/80 px-3 py-2 text-xs text-red-200">
            <AlertCircle className="h-4 w-4 shrink-0 text-red-400" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={enviarForm} className="space-y-5">
          <div>
            <label htmlFor="login-username" className="block text-xs font-semibold text-white mb-1">
              Usuario
            </label>
            <input
              id="login-username"
              type="text"
              required
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Ingresa tu usuario"
              autoComplete="username"
              className="login-input w-full bg-transparent border-0 border-b border-white/50 focus:border-signal-400 focus-visible:ring-2 focus-visible:ring-signal-400/30 focus-visible:rounded-sm px-1 -mx-1 py-2 text-sm font-sans text-white placeholder:text-side-300/80 placeholder:font-sans focus:outline-none transition-colors"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-semibold text-white mb-1">
              Contraseña
            </label>
            <div className="relative">
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onKeyUp={keyUp}
                onKeyDown={keyUp}
                placeholder="Ingresa tu contraseña"
                autoComplete="current-password"
                className="login-input w-full bg-transparent border-0 border-b border-white/50 focus:border-signal-400 focus-visible:ring-2 focus-visible:ring-signal-400/30 focus-visible:rounded-sm px-1 -mx-1 py-2 pr-8 text-sm font-sans text-white placeholder:text-side-300/80 placeholder:font-sans focus:outline-none transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-0 top-1/2 -translate-y-1/2 p-1 rounded text-side-300 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-signal-400/50 transition-colors cursor-pointer"
                aria-label={showPassword ? 'Ocultar contraseña' : 'Ver contraseña'}
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" strokeWidth={1.75} />
                ) : (
                  <Eye className="h-4 w-4" strokeWidth={1.75} />
                )}
              </button>
            </div>
            {capsLockActivo && (
              <p className="mt-1.5 text-[11px] text-amber-300 font-medium flex items-center gap-1.5">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <span>Bloq Mayús activado</span>
              </p>
            )}
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={cargando || !username.trim() || !password}
              className="w-full rounded-lg bg-brand-600 hover:bg-brand-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-signal-400 focus-visible:ring-offset-2 focus-visible:ring-offset-side-950 text-white text-sm font-semibold py-2.5 transition-colors flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer shadow-sm"
            >
              {cargando ? (
                <>
                  <RefreshCw className="h-4 w-4 animate-spin" />
                  <span>Ingresando…</span>
                </>
              ) : (
                <span>Ingresar</span>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}