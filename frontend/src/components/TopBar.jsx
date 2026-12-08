// Barra superior con buscador global de clientes, chat IA y acceso al perfil.
import React, { useState, useEffect, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Menu,
  Search,
  CreditCard,
  LogOut,
  X,
  Loader2,
  Phone,
  UserRound,
  MessageSquare,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { SemaforoBadge } from './ui';

// Cabecera fija con búsqueda rápida de clientes (Ctrl+K), estado de MikroTik, asistente y sesión.
export default function TopBar({
  onOpenSidebar,
  sidebarCollapsed = false,
  chatAbierto = false,
  onToggleChat,
}) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  // Estado del Router MikroTik
  const [mkStatus, setMkStatus] = useState('verificando');

  // Buscador global rápido de clientes
  const [busqueda, setBusqueda] = useState('');
  const [clientesEncontrados, setClientesEncontrados] = useState([]);
  const [buscando, setBuscando] = useState(false);
  const [dropdownBusquedaAbierto, setDropdownBusquedaAbierto] = useState(false);
  const [indiceActivo, setIndiceActivo] = useState(-1);
  const refBusqueda = useRef(null);
  const inputBusquedaRef = useRef(null);
  const itemsListaRef = useRef([]);

  // Verificar estado del router cada minuto
  useEffect(() => {
    let activo = true;
    const verificar = async () => {
      try {
        const res = await api.get('/mikrotik/estado');
        if (!activo) return;
        const est = res.data?.estado || res.data?.status;
        if (est === 'sin_routers') setMkStatus('sin_routers');
        else if (est === 'conectado' || est === 'ok') setMkStatus('activo');
        else setMkStatus('sin_conexion');
      } catch {
        if (activo) setMkStatus('sin_conexion');
      }
    };
    verificar();
    const t = setInterval(verificar, 60_000);
    return () => {
      activo = false;
      clearInterval(t);
    };
  }, []);

  // Atajo de teclado global Ctrl+K para buscar
  useEffect(() => {
    const alTecla = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        inputBusquedaRef.current?.focus();
      }
    };
    window.addEventListener('keydown', alTecla);
    return () => window.removeEventListener('keydown', alTecla);
  }, []);

  // Click outside para cerrar menús flotantes
  useEffect(() => {
    const alClicFuera = (e) => {
      if (refBusqueda.current && !refBusqueda.current.contains(e.target)) {
        setDropdownBusquedaAbierto(false);
      }
    };
    document.addEventListener('mousedown', alClicFuera);
    return () => document.removeEventListener('mousedown', alClicFuera);
  }, []);

  // Búsqueda en vivo esperando 220 ms al escribir
  useEffect(() => {
    let activo = true;
    const term = busqueda.trim();
    if (!term) {
      queueMicrotask(() => {
        if (!activo) return;
        setClientesEncontrados([]);
        setBuscando(false);
      });
      return () => {
        activo = false;
      };
    }

    queueMicrotask(() => {
      if (activo) setBuscando(true);
    });
    const timer = setTimeout(async () => {
      try {
        const res = await api.get('/clientes', {
          params: { buscar: term, limite: 6, solo_internet: true },
        });
        if (!activo) return;
        setClientesEncontrados(res.data || []);
        setIndiceActivo((res.data || []).length > 0 ? 0 : -1);
        setDropdownBusquedaAbierto(true);
      } catch (err) {
        console.error('Error al buscar clientes:', err);
      } finally {
        if (activo) setBuscando(false);
      }
    }, 220);

    return () => {
      activo = false;
      clearTimeout(timer);
    };
  }, [busqueda]);

  useEffect(() => {
    if (indiceActivo >= 0 && itemsListaRef.current[indiceActivo]) {
      itemsListaRef.current[indiceActivo].scrollIntoView({ block: 'nearest' });
    }
  }, [indiceActivo]);

  const seleccionarCliente = (c) => {
    setDropdownBusquedaAbierto(false);
    setIndiceActivo(-1);
    setBusqueda('');
    navigate(`/clientes/${c.id}`);
  };

  const irACobrar = (e, c) => {
    e?.stopPropagation?.();
    setDropdownBusquedaAbierto(false);
    setIndiceActivo(-1);
    setBusqueda('');
    navigate('/cobranza', { state: { clienteId: c.id } });
  };

  // Controla la navegación con teclado sobre los resultados de búsqueda (flechas, Enter y Escape).
  const alTeclaBusqueda = (e) => {
    if (e.key === 'Escape') {
      if (dropdownBusquedaAbierto) {
        e.preventDefault();
        setDropdownBusquedaAbierto(false);
        setIndiceActivo(-1);
      } else if (busqueda) {
        setBusqueda('');
        setClientesEncontrados([]);
        inputBusquedaRef.current?.blur();
      }
      return;
    }

    if (clientesEncontrados.length === 0) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!dropdownBusquedaAbierto) setDropdownBusquedaAbierto(true);
      setIndiceActivo((prev) => (prev < clientesEncontrados.length - 1 ? prev + 1 : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (!dropdownBusquedaAbierto) setDropdownBusquedaAbierto(true);
      setIndiceActivo((prev) => (prev > 0 ? prev - 1 : clientesEncontrados.length - 1));
    } else if (e.key === 'Enter' && dropdownBusquedaAbierto) {
      e.preventDefault();
      const idx = indiceActivo >= 0 && indiceActivo < clientesEncontrados.length ? indiceActivo : 0;
      const objetivo = clientesEncontrados[idx];
      if (!objetivo) return;
      if (e.shiftKey) {
        irACobrar(e, objetivo);
      } else {
        seleccionarCliente(objetivo);
      }
    }
  };

  const estados = {
    verificando: { text: 'text-ink-500', dot: 'bg-ink-400', label: 'Verificando router' },
    activo: { text: 'text-emerald-700', dot: 'bg-emerald-600', label: 'MikroTik conectado' },
    sin_conexion: { text: 'text-red-700', dot: 'bg-red-600', label: 'MikroTik sin conexión' },
    sin_routers: { text: 'text-ink-500', dot: 'bg-ink-400', label: 'Sin routers' },
  };
  const est = estados[mkStatus] || estados.sin_routers;

  const nombreCorto = user?.nombre || user?.nombre_usuario || 'Usuario';
  const rolNombre =
    user?.nombre_rol ||
    (user?.rol_id === 1
      ? 'Admin'
      : user?.rol_id === 2
      ? 'Técnico'
      : user?.rol_id === 3
      ? 'Caja'
      : 'Personal');

  return (
    <header
      className={`fixed top-0 right-0 left-0 z-20 h-14 bg-white border-b border-ink-200 px-3 sm:px-6 flex items-center justify-between gap-3 transition-[left] duration-200 ease-out ${
        sidebarCollapsed ? 'lg:left-[88px]' : 'lg:left-60'
      }`}
    >
      {/* Izquierda: Botón Menú Móvil + Buscador Global estilo MikroWISP */}
      <div className="flex items-center gap-3 flex-1 max-w-xl">
        {/* Toggle para móvil */}
        <button
          onClick={onOpenSidebar}
          className="grid h-10 w-10 sm:h-8 sm:w-8 place-items-center rounded-lg text-ink-600 hover:bg-ink-100 hover:text-ink-900 lg:hidden cursor-pointer shrink-0"
          aria-label="Abrir menú"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Buscador global de clientes */}
        <div ref={refBusqueda} className="relative flex-1 max-w-md">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-400" />
            <input
              ref={inputBusquedaRef}
              type="text"
              role="combobox"
              aria-expanded={dropdownBusquedaAbierto}
              aria-controls="topbar-resultados-clientes"
              aria-activedescendant={
                dropdownBusquedaAbierto && indiceActivo >= 0 && clientesEncontrados[indiceActivo]
                  ? `topbar-cliente-opt-${clientesEncontrados[indiceActivo].id}`
                  : undefined
              }
              aria-autocomplete="list"
              aria-label="Buscar cliente por nombre, IP o teléfono"
              placeholder="Buscar cliente por nombre, IP o teléfono... (Ctrl+K)"
              value={busqueda}
              onFocus={() => {
                if (clientesEncontrados.length > 0) setDropdownBusquedaAbierto(true);
              }}
              onChange={(e) => setBusqueda(e.target.value)}
              onKeyDown={alTeclaBusqueda}
              className="input pl-8 pr-8 py-1.5 text-xs w-full h-9 bg-ink-50/70 focus:bg-white transition-colors"
            />
            {busqueda && (
              <button
                type="button"
                onClick={() => {
                  setBusqueda('');
                  setClientesEncontrados([]);
                  setDropdownBusquedaAbierto(false);
                  setIndiceActivo(-1);
                }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 cursor-pointer"
                aria-label="Limpiar búsqueda"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
            {buscando && (
              <div className="absolute right-2.5 top-1/2 -translate-y-1/2">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-ink-400" />
              </div>
            )}
          </div>

          {/* Resultados flotantes de búsqueda */}
          {dropdownBusquedaAbierto && (
            <div className="fixed left-3 right-3 top-14 mt-1 sm:mt-1.5 sm:absolute sm:left-0 sm:right-0 sm:top-full bg-white rounded-xl border border-ink-200 shadow-lg overflow-hidden z-50 animate-scale-in">
              {clientesEncontrados.length > 0 ? (
                <>
                  <div className="px-3 py-1.5 bg-ink-50 border-b border-ink-100 text-[11px] font-medium text-ink-500 flex items-center justify-between gap-2">
                    <span>Clientes encontrados</span>
                    <span className="hidden sm:inline font-mono text-[10px] text-ink-400">
                      ↑↓ navegar · Enter abrir
                    </span>
                  </div>
                  <ul
                    id="topbar-resultados-clientes"
                    role="listbox"
                    className="divide-y divide-ink-100 max-h-72 overflow-y-auto"
                  >
                    {clientesEncontrados.map((c, idx) => {
                      const esActivo = indiceActivo === idx;
                      return (
                        <li
                          key={c.id}
                          id={`topbar-cliente-opt-${c.id}`}
                          ref={(el) => {
                            itemsListaRef.current[idx] = el;
                          }}
                          role="option"
                          aria-selected={esActivo}
                          onMouseEnter={() => setIndiceActivo(idx)}
                          onClick={() => seleccionarCliente(c)}
                          className={`px-3.5 py-2.5 transition-colors cursor-pointer flex flex-col sm:flex-row sm:items-center justify-between gap-2 sm:gap-3 text-xs ${
                            esActivo ? 'bg-brand-50/70' : 'hover:bg-ink-50/80'
                          }`}
                        >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="font-semibold text-ink-900 truncate">
                              {c.nombre_completo}
                            </span>
                            <span className="font-mono text-[11px] text-ink-500">#{c.id}</span>
                          </div>
                          <div className="flex items-center gap-2 text-[11px] text-ink-500 pt-0.5">
                            {c.ip_asignada && (
                              <span className="font-mono text-ink-700 tabular">{c.ip_asignada}</span>
                            )}
                            {c.telefono && (
                              <span className="inline-flex items-center gap-0.5 tabular">
                                <Phone className="w-3 h-3 text-ink-400" />
                                <span>{c.telefono}</span>
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-2.5 shrink-0">
                          <SemaforoBadge semaforo={c.semaforo} />

                          <button
                            type="button"
                            onClick={(e) => irACobrar(e, c)}
                            className="btn btn-secondary py-1 px-2 text-[11px] cursor-pointer"
                            title="Cobrar mensualidad a este cliente"
                          >
                            <CreditCard className="w-3 h-3" />
                            <span>Cobrar</span>
                          </button>
                        </div>
                      </li>
                      );
                    })}
                  </ul>
                </>
              ) : (
                <div className="p-4 text-center text-xs text-ink-500">
                  No se encontraron clientes que coincidan con "{busqueda}".
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Derecha: Estado MikroTik + Asistente + Perfil de Usuario */}
      <div className="flex items-center gap-3 shrink-0">
        {/* Router MikroTik */}
        <span className={`hidden md:inline-flex items-center gap-1.5 text-xs font-medium ${est.text}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${est.dot}`} aria-hidden="true" />
          <span>{est.label}</span>
        </span>

        {/* Botón de Asistente en barra superior (solo administradores) */}
        {user?.rol_id === 1 && (
          <button
            type="button"
            onClick={onToggleChat}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
              chatAbierto
                ? 'border-brand-300 bg-brand-50 text-brand-700'
                : 'border-ink-200 bg-white text-ink-700 hover:bg-ink-50'
            }`}
            title={chatAbierto ? 'Cerrar asistente' : 'Abrir asistente'}
            aria-label={chatAbierto ? 'Cerrar asistente' : 'Abrir asistente'}
          >
            <MessageSquare className="h-3.5 w-3.5 shrink-0" />
            <span className="hidden sm:inline">Asistente</span>
          </button>
        )}

        {/* Perfil de usuario */}
        <div className="flex items-center gap-1.5 pl-2 border-l border-ink-200">
          <Link
            to="/perfil"
            className="flex items-center gap-2 p-1 sm:px-2 sm:py-1 rounded-lg hover:bg-ink-100 transition-colors"
            title="Mi Perfil"
          >
            <UserRound className="h-5 w-5 text-ink-500 shrink-0" strokeWidth={1.75} />
            <div className="hidden sm:block text-left leading-tight">
              <p className="text-xs font-medium text-ink-900 truncate max-w-[110px]">{nombreCorto}</p>
              <p className="text-[10px] text-ink-500 truncate">{rolNombre}</p>
            </div>
          </Link>

          <button
            type="button"
            onClick={logout}
            className="grid h-8 w-8 place-items-center rounded-lg text-ink-400 hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
            title="Cerrar sesión"
            aria-label="Cerrar sesión"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
}
