// Portal público para que los clientes consulten su servicio, pagos, recibos y reportes.
import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../services/api';
import { imprimirHtmlEnIframe } from '../utils/impresion';
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Download,
  CreditCard,
  MessageCircle,
  FileText,
  Send,
  Copy,
  Check,
  RefreshCw,
  LogOut,
  KeyRound,
  Eye,
  EyeOff,
  Wifi,
  Calendar,
  Wrench,
  Home,
} from 'lucide-react';
import {
  AlertBanner,
  ToastNotification,
  Modal,
  SemaforoBadge,
  FilterChips,
  Skeleton,
} from '../components/ui';

const STORAGE_TOKEN_KEY = 'tsee_portal_token';
const STORAGE_CLIENTE_ID_KEY = 'tsee_portal_cliente_id';

const CATEGORIAS_FALLA = [
  { id: 'sin_internet', label: 'Sin internet' },
  { id: 'lentitud', label: 'Lentitud' },
  { id: 'equipo', label: 'Antena / Router' },
  { id: 'administrativo', label: 'Aclaración de pago' },
  { id: 'otro', label: 'Otro' },
];

const ETIQUETAS_ESTADO_TICKET = {
  abierto: 'Abierto',
  en_proceso: 'En proceso',
  esperando_cliente: 'Esperando respuesta',
  resuelto: 'Resuelto',
  cerrado: 'Cerrado',
};

const TABS_MOVIL = [
  { id: 'inicio', label: 'Inicio', icon: Home },
  { id: 'pagos', label: 'Pagos', icon: FileText },
  { id: 'soporte', label: 'Soporte', icon: Wrench },
];

// Permite al cliente iniciar sesión, revisar su servicio, pagar por SPEI, bajar recibos y reportar fallas.
export default function PortalCliente() {
  const navigate = useNavigate();

  // Sesión y acceso
  const [identificador, setIdentificador] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [recordarSesion, setRecordarSesion] = useState(true);
  const [portalToken, setPortalToken] = useState(null);
  const [cliente, setCliente] = useState(null);

  // Interfaz y navegación móvil
  const [tabMovil, setTabMovil] = useState('inicio');
  const [cargando, setCargando] = useState(false);
  const [verificandoSesion, setVerificandoSesion] = useState(true);
  const [error, setError] = useState('');
  const [alertaMsg, setAlertaMsg] = useState(null);
  const [copiado, setCopiado] = useState(false);
  const [copiadoConcepto, setCopiadoConcepto] = useState(false);
  const [imprimiendoPagoId, setImprimiendoPagoId] = useState(null);

  // Reporte de fallas
  const [tipoFalla, setTipoFalla] = useState('sin_internet');
  const [asuntoFalla, setAsuntoFalla] = useState('');
  const [descFalla, setDescFalla] = useState('');
  const [enviandoTicket, setEnviandoTicket] = useState(false);
  const [ticketEnviado, setTicketEnviado] = useState(null);

  // Modal de contraseña
  const [modalPasswordOpen, setModalPasswordOpen] = useState(false);
  const [pwdActual, setPwdActual] = useState('');
  const [pwdNueva, setPwdNueva] = useState('');
  const [guardandoPwd, setGuardandoPwd] = useState(false);
  const [errorPwd, setErrorPwd] = useState('');

  // Restaura la sesión guardada y refresca el estado al volver a la pestaña.
  useEffect(() => {
    const restaurarSesion = async () => {
      const savedToken = localStorage.getItem(STORAGE_TOKEN_KEY);
      const savedId = localStorage.getItem(STORAGE_CLIENTE_ID_KEY);

      if (!savedToken || !savedId) {
        setVerificandoSesion(false);
        return;
      }

      try {
        const res = await api.get(`/portal/cliente/${savedId}/resumen`, {
          headers: { 'X-Portal-Token': savedToken },
        });
        setPortalToken(savedToken);
        setCliente(res.data);
      } catch {
        localStorage.removeItem(STORAGE_TOKEN_KEY);
        localStorage.removeItem(STORAGE_CLIENTE_ID_KEY);
        setPortalToken(null);
        setCliente(null);
      } finally {
        setVerificandoSesion(false);
      }
    };

    restaurarSesion();

    const alEnfocarVentana = () => {
      const t = localStorage.getItem(STORAGE_TOKEN_KEY);
      const id = localStorage.getItem(STORAGE_CLIENTE_ID_KEY);
      if (t && id) {
        api
          .get(`/portal/cliente/${id}/resumen`, { headers: { 'X-Portal-Token': t } })
          .then((res) => setCliente(res.data))
          .catch(() => {});
      }
    };

    window.addEventListener('focus', alEnfocarVentana);
    return () => window.removeEventListener('focus', alEnfocarVentana);
  }, []);

  // Inicia sesión en el portal con teléfono o ID y contraseña opcional.
  const iniciarSesion = async (e) => {
    if (e) e.preventDefault();
    const query = identificador.trim();
    if (!query) {
      setError('Ingresa tu número de teléfono o ID de cliente.');
      return;
    }

    setCargando(true);
    setError('');
    setTicketEnviado(null);

    try {
      const res = await api.post('/portal/consultar', {
        identificador: query,
        password: password.trim() || null,
      });

      const { portal_token, ...datos } = res.data;
      setPortalToken(portal_token || null);
      setCliente(datos);
      setPassword('');
      setTabMovil('inicio');

      if (recordarSesion && portal_token) {
        localStorage.setItem(STORAGE_TOKEN_KEY, portal_token);
        localStorage.setItem(STORAGE_CLIENTE_ID_KEY, String(datos.id));
      } else {
        localStorage.removeItem(STORAGE_TOKEN_KEY);
        localStorage.removeItem(STORAGE_CLIENTE_ID_KEY);
      }
    } catch (err) {
      const status = err.response?.status;
      if (status === 401) {
        setError(password ? 'Contraseña incorrecta.' : 'Esta cuenta requiere contraseña.');
      } else {
        setError(err.response?.data?.detail || 'Cliente no encontrado.');
      }
      setCliente(null);
      setPortalToken(null);
    } finally {
      setCargando(false);
    }
  };

  // Cierra la sesión del portal y limpia el almacenamiento local.
  const cerrarSesion = () => {
    localStorage.removeItem(STORAGE_TOKEN_KEY);
    localStorage.removeItem(STORAGE_CLIENTE_ID_KEY);
    setPortalToken(null);
    setCliente(null);
    setPassword('');
    setError('');
    setAlertaMsg(null);
  };

  // Copia la CLABE sin espacios al portapapeles.
  const copiarClabe = (clabe) => {
    if (!clabe) return;
    navigator.clipboard.writeText(clabe.replace(/\s+/g, ''));
    setCopiado(true);
    setTimeout(() => setCopiado(false), 2000);
  };

  // Copia el concepto sugerido para la transferencia.
  const copiarConcepto = (texto) => {
    if (!texto) return;
    navigator.clipboard.writeText(texto);
    setCopiadoConcepto(true);
    setTimeout(() => setCopiadoConcepto(false), 2000);
  };

  // Descarga el HTML del recibo firmado y abre la impresión directa sin salir del portal.
  const imprimirReciboPortal = async (pago) => {
    if (!pago?.recibo_url || imprimiendoPagoId === pago.id) return;
    setImprimiendoPagoId(pago.id);
    try {
      const ruta = pago.recibo_url.replace(/^\/api\/v1/, '');
      const sep = ruta.includes('?') ? '&' : '?';
      const res = await api.get(`${ruta}${sep}copias=1&barra=false&autoprint=false`, {
        responseType: 'text',
      });
      imprimirHtmlEnIframe(res.data, 'iframe-recibo-portal', 200);
    } catch {
      setAlertaMsg({ tipo: 'error', texto: 'No se pudo cargar el recibo para imprimir.' });
    } finally {
      setImprimiendoPagoId(null);
    }
  };

  // Envía un reporte de falla desde el portal y actualiza el resumen del cliente.
  const enviarTicket = async (e) => {
    e.preventDefault();
    if (!cliente || !asuntoFalla.trim() || !descFalla.trim()) return;

    setEnviandoTicket(true);
    const cabeceras = { headers: { 'X-Portal-Token': portalToken || '' } };
    try {
      const res = await api.post(
        '/portal/tickets',
        {
          cliente_id: cliente.id,
          tipo: tipoFalla,
          asunto: asuntoFalla.trim(),
          descripcion: descFalla.trim(),
        },
        cabeceras
      );
      setTicketEnviado(res.data);
      setAsuntoFalla('');
      setDescFalla('');
      const resC = await api.get(`/portal/cliente/${cliente.id}/resumen`, cabeceras);
      setCliente(resC.data);
    } catch (err) {
      const expirada = err.response?.status === 403;
      setAlertaMsg({
        tipo: 'error',
        texto: expirada ? 'Tu sesión expiró. Vuelve a ingresar.' : 'No se pudo enviar el reporte.',
      });
      if (expirada) cerrarSesion();
    } finally {
      setEnviandoTicket(false);
    }
  };

  // Actualiza o crea la contraseña personal del cliente en el portal.
  const guardarNuevoPassword = async (e) => {
    e.preventDefault();
    if (!cliente || !pwdNueva.trim()) return;
    if (pwdNueva.trim().length < 3) {
      setErrorPwd('Mínimo 3 caracteres.');
      return;
    }

    setGuardandoPwd(true);
    setErrorPwd('');
    try {
      const resPwd = await api.post(
        '/portal/cambiar-password',
        {
          cliente_id: cliente.id,
          password_actual: pwdActual.trim() || null,
          nueva_password: pwdNueva.trim(),
        },
        { headers: { 'X-Portal-Token': portalToken || '' } }
      );
      if (resPwd.data?.portal_token) {
        setPortalToken(resPwd.data.portal_token);
        if (localStorage.getItem(STORAGE_TOKEN_KEY)) {
          localStorage.setItem(STORAGE_TOKEN_KEY, resPwd.data.portal_token);
        }
      }

      setAlertaMsg({ tipo: 'success', texto: 'Contraseña actualizada.' });
      setModalPasswordOpen(false);
      setPwdActual('');
      setPwdNueva('');
      setCliente({ ...cliente, tiene_password: true });
    } catch (err) {
      setErrorPwd(err.response?.data?.detail || 'No se pudo actualizar la contraseña.');
    } finally {
      setGuardandoPwd(false);
    }
  };

  // Skeleton inicial mientras valida sesión guardada.
  if (verificandoSesion) {
    return (
      <div
        role="status"
        aria-label="Cargando portal de cliente"
        className="min-h-dvh bg-[#f6f6f7] text-ink-900 flex flex-col font-sans antialiased"
      >
        <div className="bg-white border-b border-ink-200 h-14 px-3.5 sm:px-6 flex items-center">
          <div className="max-w-5xl w-full mx-auto flex items-center justify-between">
            <Skeleton className="h-6 w-40" />
            <Skeleton className="h-7 w-20 rounded-lg" />
          </div>
        </div>
        <div className="max-w-5xl w-full mx-auto px-3.5 sm:px-6 py-4 sm:py-6 space-y-4">
          <div className="card p-4 sm:p-5 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <Skeleton className="h-5 w-44" />
              <Skeleton className="h-6 w-24 rounded-md" />
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2 border-t border-ink-100">
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg col-span-2 sm:col-span-1" />
            </div>
          </div>
          <div className="card p-4 sm:p-5 space-y-3">
            <Skeleton className="h-4 w-36" />
            <Skeleton className="h-16 w-full rounded-lg" />
            <Skeleton className="h-10 w-full rounded-lg" />
          </div>
        </div>
      </div>
    );
  }

  // 1. Vista de inicio de sesión del cliente
  if (!cliente) {
    return (
      <div className="relative min-h-dvh w-full flex items-center justify-center p-4 pt-16 overflow-hidden bg-side-950 font-sans antialiased">
        <img
          src="/login-bg.jpg"
          alt="Infraestructura de red TSEE"
          className="fixed inset-0 h-full w-full object-cover object-center select-none"
        />
        <div className="fixed inset-0 bg-side-950/60" />

        <div className="relative z-10 w-full max-w-[360px] bg-side-950/90 backdrop-blur-[6px] border border-white/15 rounded-xl px-6 sm:px-8 pt-14 sm:pt-16 pb-7 sm:pb-8 text-white shadow-[0_16px_40px_rgba(14,22,48,0.65)]">
          <div className="absolute -top-11 left-1/2 -translate-x-1/2 h-22 w-22 rounded-full bg-white border-4 border-brand-600 shadow-md flex items-center justify-center p-2.5">
            <img
              src="/logo-tsee.png"
              alt="Tecno Service Eben-Ezer"
              className="w-full h-full object-contain"
            />
          </div>

          <div className="text-center mb-5">
            <h1 className="text-lg sm:text-xl font-semibold tracking-tight text-white">
              Portal de Clientes
            </h1>
            <p className="text-xs text-side-300 mt-1">Tecno Service Eben-Ezer</p>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 flex items-center gap-2 rounded-lg border border-red-400/40 bg-red-950/80 px-3 py-2 text-xs text-red-200"
            >
              <XCircle className="h-4 w-4 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={iniciarSesion} className="space-y-4">
            <div>
              <label
                htmlFor="portal-identificador"
                className="block text-xs font-semibold text-white mb-1"
              >
                Teléfono o No. de Cliente
              </label>
              <input
                id="portal-identificador"
                type="text"
                required
                autoFocus
                autoComplete="username"
                placeholder="Ej. 9531001005 o #10"
                value={identificador}
                onChange={(e) => setIdentificador(e.target.value)}
                className="login-input w-full bg-transparent border-0 border-b border-white/50 focus:border-signal-400 px-1 -mx-1 py-2 text-sm tabular text-white placeholder:text-side-300/80 focus:outline-none transition-colors"
              />
            </div>

            <div>
              <label
                htmlFor="portal-password"
                className="block text-xs font-semibold text-white mb-1"
              >
                Contraseña
              </label>
              <div className="relative">
                <input
                  id="portal-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Ingresa tu contraseña"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="login-input w-full bg-transparent border-0 border-b border-white/50 focus:border-signal-400 px-1 -mx-1 py-2 pr-8 text-sm text-white placeholder:text-side-300/80 focus:outline-none transition-colors"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? 'Ocultar contraseña' : 'Ver contraseña'}
                  className="absolute right-0 top-1/2 -translate-y-1/2 p-1 rounded text-side-300 hover:text-white cursor-pointer"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" strokeWidth={1.75} />
                  ) : (
                    <Eye className="h-4 w-4" strokeWidth={1.75} />
                  )}
                </button>
              </div>
            </div>

            <label className="flex items-center gap-2 cursor-pointer text-xs text-side-300 select-none pt-0.5">
              <input
                type="checkbox"
                checked={recordarSesion}
                onChange={(e) => setRecordarSesion(e.target.checked)}
                className="rounded border-white/30 bg-transparent text-brand-600 focus:ring-brand-500"
              />
              <span>Mantener sesión iniciada</span>
            </label>

            <div className="pt-1">
              <button
                type="submit"
                disabled={cargando || !identificador.trim()}
                className="w-full rounded-lg bg-brand-600 hover:bg-brand-500 text-white text-sm font-semibold py-2.5 transition-colors flex items-center justify-center gap-2 disabled:opacity-50 cursor-pointer shadow-sm"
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

            <div className="pt-3 border-t border-white/10 flex items-center justify-between text-xs text-side-300">
              <a
                href="https://wa.me/529531281949"
                target="_blank"
                rel="noopener noreferrer"
                className="hover:text-white font-medium inline-flex items-center gap-1.5 transition-colors"
              >
                <MessageCircle className="w-3.5 h-3.5 text-side-300" strokeWidth={1.75} />
                <span>Soporte WhatsApp</span>
              </a>
              <button
                type="button"
                onClick={() => navigate('/login')}
                className="hover:text-white transition-colors cursor-pointer"
              >
                Acceso personal &rarr;
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  // 2. Vista autenticada del cliente
  const semaforoActual =
    cliente.estado === 'suspendido' || cliente.semaforo === 'rojo' ? 'rojo' : cliente.semaforo;

  const estadoTexto =
    semaforoActual === 'rojo'
      ? 'Suspendido'
      : semaforoActual === 'ambar'
      ? `Gracia (${cliente.dias_restantes_gracia}d)`
      : 'Al corriente';

  const clabeFormateada = (cliente.datos_bancarios?.clabe || '')
    .replace(/\s+/g, '')
    .replace(/(.{4})(?=.)/g, '$1 ');

  const enlaceWhatsappPago = `https://wa.me/52${
    cliente?.whatsapp_soporte || '9531281949'
  }?text=${encodeURIComponent(
    `Hola Tecno Service Eben-Ezer, adjunto comprobante de pago del Cliente #${cliente.id} (${
      cliente.nombre_completo
    }) por $${parseFloat(cliente.precio_mensual || 0).toFixed(2)} MXN.`
  )}`;

  const totalPagos = cliente.ultimos_pagos?.length || 0;
  const totalTickets = cliente.tickets_recientes?.length || 0;

  return (
    <div className="min-h-dvh bg-[#f6f6f7] text-ink-900 flex flex-col font-sans antialiased">
      {/* Encabezado claro fijo */}
      <header className="sticky top-0 z-30 bg-white border-b border-ink-200">
        <div className="max-w-5xl mx-auto px-3.5 sm:px-6 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-8 w-8 rounded-lg border border-ink-200 bg-white p-1 flex items-center justify-center shrink-0">
              <img
                src="/logo-tsee.png"
                alt="TSEE"
                className="h-full w-full object-contain"
              />
            </div>
            <div className="min-w-0 leading-tight">
              <p className="text-xs sm:text-sm font-semibold text-ink-900 truncate">
                Tecno Service Eben-Ezer
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => {
                setErrorPwd('');
                setModalPasswordOpen(true);
              }}
              className="btn btn-ghost py-1.5 px-2.5 text-xs text-ink-600 cursor-pointer"
              title="Cambiar contraseña"
              aria-label="Cambiar contraseña"
            >
              <KeyRound className="w-3.5 h-3.5 text-ink-500" strokeWidth={1.75} />
              <span className="hidden sm:inline">Contraseña</span>
            </button>
            <button
              type="button"
              onClick={cerrarSesion}
              className="btn btn-secondary py-1.5 px-2.5 text-xs cursor-pointer"
              title="Cerrar sesión"
            >
              <LogOut className="w-3.5 h-3.5 text-ink-500" strokeWidth={1.75} />
              <span>Salir</span>
            </button>
          </div>
        </div>
      </header>

      {/* Contenido principal (con espacio inferior en celular para la barra de navegación) */}
      <main className="flex-1 max-w-5xl w-full mx-auto px-3.5 sm:px-6 py-4 sm:py-6 pb-24 md:pb-8 space-y-4 sm:space-y-5">
        {alertaMsg && (
          <ToastNotification
            type={alertaMsg.tipo}
            message={alertaMsg.texto}
            onClose={() => setAlertaMsg(null)}
          />
        )}

        {/* Resumen del servicio: siempre visible en escritorio, y en la pestaña Inicio en móvil */}
        <section className={tabMovil === 'inicio' ? 'block space-y-4' : 'hidden md:block space-y-4'}>
          <div className="card overflow-hidden">
            <div className="p-4 sm:p-5 flex items-start justify-between gap-3">
              <div className="min-w-0">
                <span className="text-[11px] font-medium text-ink-500 block">Titular del servicio</span>
                <h1 className="text-base sm:text-lg font-semibold text-ink-900 tracking-tight truncate mt-0.5">
                  {cliente.nombre_completo}
                </h1>
              </div>
              <div className="shrink-0 pt-0.5">
                <SemaforoBadge semaforo={semaforoActual} label={estadoTexto} />
              </div>
            </div>

            {semaforoActual !== 'verde' && (
              <div
                className={`border-t px-4 sm:px-5 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs ${
                  semaforoActual === 'rojo'
                    ? 'bg-red-50/80 border-red-200 text-red-900'
                    : 'bg-amber-50/80 border-amber-200 text-amber-900'
                }`}
              >
                <div className="flex items-start sm:items-center gap-2 font-medium">
                  {semaforoActual === 'rojo' ? (
                    <XCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5 sm:mt-0" strokeWidth={1.75} />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5 sm:mt-0" strokeWidth={1.75} />
                  )}
                  <span>
                    {semaforoActual === 'rojo'
                      ? 'Servicio suspendido por saldo vencido. Realiza tu pago y envía el comprobante para reactivarlo.'
                      : `Fecha de corte vencida (${cliente.fecha_vencimiento}). Tienes ${cliente.dias_restantes_gracia} día(s) de tolerancia.`}
                  </span>
                </div>
                <span className="tabular font-semibold shrink-0">
                  Pendiente: ${parseFloat(cliente.precio_mensual || 0).toFixed(2)} MXN
                </span>
              </div>
            )}

            {/* 3 métricas compactas integradas en una sola ficha limpia */}
            <div className="grid grid-cols-2 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-ink-100 border-t border-ink-100 bg-ink-50/40">
              <div className="p-3.5 sm:p-4 col-span-2 sm:col-span-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-ink-500">Plan contratado</span>
                  <Wifi className="w-3.5 h-3.5 text-ink-400 shrink-0" strokeWidth={1.75} />
                </div>
                <p className="mt-1 text-sm sm:text-base font-semibold text-ink-900 truncate">
                  {cliente.plan_nombre}
                </p>
                <p className="mt-0.5 text-[11px] text-ink-500 tabular">
                  ↓ {cliente.velocidad_bajada_mbps} Mbps · ↑ {cliente.velocidad_subida_mbps} Mbps
                </p>
              </div>

              <div className="p-3.5 sm:p-4 border-r sm:border-r-0 border-ink-100">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-[11px] font-medium text-ink-500">Mensualidad</span>
                  <CreditCard className="w-3.5 h-3.5 text-ink-400 shrink-0" strokeWidth={1.75} />
                </div>
                <p className="mt-1 text-sm sm:text-base font-semibold text-ink-900 tabular">
                  ${parseFloat(cliente.precio_mensual || 0).toFixed(2)}{' '}
                  <span className="text-[11px] font-normal text-ink-500">MXN</span>
                </p>
                <p className="mt-0.5 text-[11px] text-ink-500 tabular truncate">
                  {cliente.modalidad_cobro === 'diario'
                    ? 'Cobro diario'
                    : `Día de pago: ${cliente.dia_ancla || cliente.dia_pago || 15}`}
                </p>
              </div>

              <div className="p-3.5 sm:p-4">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-[11px] font-medium text-ink-500">Vencimiento</span>
                  <Calendar className="w-3.5 h-3.5 text-ink-400 shrink-0" strokeWidth={1.75} />
                </div>
                <p className="mt-1 text-sm sm:text-base font-semibold text-ink-900 tabular">
                  {cliente.fecha_vencimiento || '—'}
                </p>
                {cliente.dias_vencido > 0 && (
                  <p className="mt-0.5 text-[11px] truncate text-red-600 font-semibold tabular">
                    {cliente.dias_vencido} día(s) de atraso
                  </p>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* Fila central: Transferencia SPEI (Inicio en móvil) + Historial de Pagos (Pagos en móvil) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
          {/* Transferencia SPEI */}
          <section
            className={`lg:col-span-5 ${tabMovil === 'inicio' ? 'block' : 'hidden md:block'}`}
          >
            <div className="card p-4 sm:p-5 h-full flex flex-col justify-between space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between border-b border-ink-100 pb-2.5">
                  <h2 className="text-[13px] font-semibold text-ink-900 flex items-center gap-2">
                    <CreditCard className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
                    <span>Transferencia SPEI</span>
                  </h2>
                  <span className="text-xs font-medium text-ink-600">
                    {cliente.datos_bancarios?.banco}
                  </span>
                </div>

                {/* Bloque CLABE optimizado para pantallas angostas */}
                <div className="p-3 rounded-lg bg-ink-50 border border-ink-200 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-medium text-ink-500">
                      CLABE interbancaria
                    </span>
                    <button
                      type="button"
                      onClick={() => copiarClabe(cliente.datos_bancarios?.clabe)}
                      className="inline-flex items-center gap-1 rounded-md border border-ink-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-ink-700 hover:bg-ink-50 cursor-pointer"
                    >
                      {copiado ? (
                        <>
                          <Check className="w-3 h-3 text-emerald-600" />
                          <span className="text-emerald-700">Copiada</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3 text-ink-500" />
                          <span>Copiar</span>
                        </>
                      )}
                    </button>
                  </div>
                  <p className="font-mono tabular text-[13px] sm:text-sm font-semibold text-ink-900 tracking-wide break-all">
                    {clabeFormateada || '—'}
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                  <div className="p-3 rounded-lg border border-ink-200 bg-white">
                    <span className="text-[11px] text-ink-500 block">Beneficiario</span>
                    <span className="font-semibold text-ink-900 truncate block mt-0.5">
                      {cliente.datos_bancarios?.titular}
                    </span>
                  </div>

                  <div className="p-3 rounded-lg border border-ink-200 bg-white flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="text-[11px] text-ink-500 block">Concepto</span>
                      <span className="font-semibold text-ink-900 block mt-0.5 truncate">
                        {cliente.nombre_completo}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => copiarConcepto(cliente.nombre_completo)}
                      className="p-1.5 rounded-md border border-ink-200 text-ink-500 hover:text-ink-900 hover:bg-ink-50 cursor-pointer shrink-0"
                      title="Copiar concepto"
                      aria-label="Copiar concepto"
                    >
                      {copiadoConcepto ? (
                        <Check className="w-3.5 h-3.5 text-emerald-600" />
                      ) : (
                        <Copy className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                </div>
              </div>

              <a
                href={enlaceWhatsappPago}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-primary w-full py-2.5 text-xs font-semibold cursor-pointer"
              >
                <MessageCircle className="w-4 h-4" strokeWidth={1.75} />
                <span>Enviar comprobante por WhatsApp</span>
              </a>
            </div>
          </section>

          {/* Historial de Pagos */}
          <section
            className={`lg:col-span-7 ${tabMovil === 'pagos' ? 'block' : 'hidden md:block'}`}
          >
            <div className="card overflow-hidden h-full flex flex-col">
              <div className="px-4 sm:px-5 py-3.5 border-b border-ink-100 flex items-center justify-between">
                <h2 className="text-[13px] font-semibold text-ink-900 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
                  <span>Historial de pagos</span>
                </h2>
                {totalPagos > 0 && (
                  <span className="text-[11px] text-ink-500 tabular">
                    {totalPagos} {totalPagos === 1 ? 'recibo' : 'recibos'}
                  </span>
                )}
              </div>

              {totalPagos > 0 ? (
                <>
                  {/* Móvil: lista cómoda con tarjetas limpias */}
                  <ul className="sm:hidden divide-y divide-ink-100">
                    {cliente.ultimos_pagos.map((pago) => (
                      <li
                        key={pago.id}
                        className="px-4 py-3.5 flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex items-center gap-2">
                            <span className="tabular text-sm font-semibold text-ink-900">
                              ${parseFloat(pago.monto).toFixed(2)} MXN
                            </span>
                            <span className="text-[11px] capitalize text-ink-500">
                              · {pago.metodo_pago}
                            </span>
                          </div>
                          <p className="text-[11px] text-ink-500 tabular truncate">
                            {pago.fecha_pago} · <span className="font-mono">{pago.folio}</span>
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => imprimirReciboPortal(pago)}
                          disabled={imprimiendoPagoId === pago.id}
                          className="btn btn-secondary py-1.5 px-3 text-xs shrink-0 cursor-pointer"
                        >
                          {imprimiendoPagoId === pago.id ? (
                            <RefreshCw className="w-3.5 h-3.5 text-ink-500 animate-spin" />
                          ) : (
                            <Download className="w-3.5 h-3.5 text-ink-500" />
                          )}
                          <span>{imprimiendoPagoId === pago.id ? 'Cargando…' : 'PDF'}</span>
                        </button>
                      </li>
                    ))}
                  </ul>

                  {/* Escritorio: tabla */}
                  <div className="hidden sm:block overflow-x-auto max-h-72 overflow-y-auto">
                    <table className="w-full text-left text-xs tabular">
                      <thead className="sticky top-0 z-10">
                        <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                          <th className="px-4 py-2.5 font-medium">Folio</th>
                          <th className="px-4 py-2.5 font-medium">Fecha</th>
                          <th className="px-4 py-2.5 font-medium">Método</th>
                          <th className="px-4 py-2.5 font-medium text-right">Monto</th>
                          <th className="px-4 py-2.5 font-medium text-right">Recibo</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-ink-100">
                        {cliente.ultimos_pagos.map((pago) => (
                          <tr key={pago.id} className="hover:bg-ink-50/70 transition-colors">
                            <td className="px-4 py-2.5 font-mono font-semibold text-ink-900">
                              {pago.folio}
                            </td>
                            <td className="px-4 py-2.5 text-ink-600 tabular">{pago.fecha_pago}</td>
                            <td className="px-4 py-2.5 capitalize text-ink-600">
                              {pago.metodo_pago}
                            </td>
                            <td className="px-4 py-2.5 text-right font-semibold text-ink-900 tabular">
                              ${parseFloat(pago.monto).toFixed(2)}
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              <button
                                type="button"
                                onClick={() => imprimirReciboPortal(pago)}
                                disabled={imprimiendoPagoId === pago.id}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 font-medium text-[11px] transition-colors cursor-pointer disabled:opacity-50"
                              >
                                {imprimiendoPagoId === pago.id ? (
                                  <RefreshCw className="w-3 h-3 text-ink-500 animate-spin" />
                                ) : (
                                  <Download className="w-3 h-3 text-ink-500" />
                                )}
                                <span>{imprimiendoPagoId === pago.id ? 'Cargando…' : 'PDF'}</span>
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <div className="flex-1 py-10 px-4 text-center flex flex-col items-center justify-center">
                  <div className="h-10 w-10 rounded-lg bg-ink-100 flex items-center justify-center text-ink-400 mb-2.5">
                    <FileText className="w-5 h-5" strokeWidth={1.75} />
                  </div>
                  <h4 className="text-xs font-semibold text-ink-800">Sin recibos registrados</h4>
                  <p className="text-[11px] text-ink-500 max-w-[240px] mt-0.5">
                    Tus comprobantes de pago en PDF aparecerán aquí cuando se registren.
                  </p>
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Tickets y Soporte Técnico */}
        <section className={tabMovil === 'soporte' ? 'block' : 'hidden md:block'}>
          <div className="card p-4 sm:p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-ink-100 pb-2.5">
              <h2 className="text-[13px] font-semibold text-ink-900 flex items-center gap-2">
                <Wrench className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
                <span>Reportar una falla</span>
              </h2>
              <a
                href={`https://wa.me/52${cliente?.whatsapp_soporte || '9531281949'}`}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs font-medium text-brand-700 hover:underline inline-flex items-center gap-1"
              >
                <MessageCircle className="w-3.5 h-3.5" />
                <span>WhatsApp</span>
              </a>
            </div>

            {ticketEnviado ? (
              <div className="p-3.5 rounded-lg bg-emerald-50 border border-emerald-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <div className="flex items-start sm:items-center gap-2.5">
                  <CheckCircle2
                    className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5 sm:mt-0"
                    strokeWidth={1.75}
                  />
                  <span className="font-semibold text-emerald-900">
                    Ticket #{ticketEnviado.id} registrado. Nuestro equipo revisará tu servicio.
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setTicketEnviado(null)}
                  className="btn btn-secondary text-xs py-1.5 px-3 shrink-0 cursor-pointer"
                >
                  Nuevo reporte
                </button>
              </div>
            ) : (
              <form onSubmit={enviarTicket} className="space-y-3.5">
                <div>
                  <label className="block text-xs font-medium text-ink-600 mb-1.5">
                    Tipo de reporte
                  </label>
                  <FilterChips
                    value={tipoFalla}
                    onChange={setTipoFalla}
                    options={CATEGORIAS_FALLA}
                  />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-1">
                  <div className="md:col-span-4">
                    <label
                      htmlFor="portal-asunto-falla"
                      className="block text-xs font-medium text-ink-600 mb-1"
                    >
                      Asunto
                    </label>
                    <input
                      id="portal-asunto-falla"
                      type="text"
                      required
                      placeholder="Ej. Foco rojo en el módem"
                      value={asuntoFalla}
                      onChange={(e) => setAsuntoFalla(e.target.value)}
                      className="input text-xs py-2 w-full"
                    />
                  </div>

                  <div className="md:col-span-6">
                    <label
                      htmlFor="portal-desc-falla"
                      className="block text-xs font-medium text-ink-600 mb-1"
                    >
                      Descripción
                    </label>
                    <textarea
                      id="portal-desc-falla"
                      rows={2}
                      required
                      placeholder="Explica brevemente qué ocurre y desde qué hora"
                      value={descFalla}
                      onChange={(e) => setDescFalla(e.target.value)}
                      className="input text-xs py-2 w-full resize-none"
                    />
                  </div>

                  <div className="md:col-span-2 flex items-end">
                    <button
                      type="submit"
                      disabled={enviandoTicket}
                      className="btn btn-primary w-full py-2.5 md:h-[38px] text-xs cursor-pointer"
                    >
                      <Send className="w-3.5 h-3.5" strokeWidth={1.75} />
                      <span>{enviandoTicket ? 'Enviando…' : 'Enviar'}</span>
                    </button>
                  </div>
                </div>
              </form>
            )}

            {totalTickets > 0 && (
              <div className="pt-3 border-t border-ink-100 space-y-2">
                <span className="block text-xs font-medium text-ink-500">Reportes recientes</span>
                <ul className="divide-y divide-ink-100 rounded-lg border border-ink-200 bg-white">
                  {cliente.tickets_recientes.slice(0, 5).map((t) => (
                    <li
                      key={t.id}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono tabular font-semibold text-ink-600 shrink-0">
                          #{t.id}
                        </span>
                        <span className="text-ink-800 truncate">{t.asunto}</span>
                      </div>
                      <span
                        className={`text-[11px] font-semibold shrink-0 ${
                          t.estado === 'resuelto' || t.estado === 'cerrado'
                            ? 'text-emerald-700'
                            : t.estado === 'en_proceso'
                            ? 'text-ink-700'
                            : 'text-amber-700'
                        }`}
                      >
                        {ETIQUETAS_ESTADO_TICKET[t.estado] || t.estado}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>
      </main>

      {/* Pie visible solo en escritorio para no chocar con la barra inferior móvil */}
      <footer className="hidden md:block border-t border-ink-200 bg-white py-4 text-center text-xs text-ink-500 mt-auto">
        <p className="tabular">
          Tecno Service Eben-Ezer · Atención y soporte: 953 128 1949 · Villa Tejúpam de la Unión, Oaxaca
        </p>
      </footer>

      {/* Navegación inferior fija exclusiva para celular */}
      <nav
        aria-label="Secciones del portal"
        className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-ink-200"
      >
        <div className="grid grid-cols-3 h-15">
          {TABS_MOVIL.map((tab) => {
            const Icon = tab.icon;
            const activo = tabMovil === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setTabMovil(tab.id)}
                className={`relative flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium transition-colors cursor-pointer ${
                  activo ? 'text-brand-700' : 'text-ink-500'
                }`}
              >
                {activo && (
                  <span className="absolute top-0 inset-x-6 h-0.5 bg-brand-600 rounded-b-full" />
                )}
                <Icon className="w-4 h-4" strokeWidth={activo ? 2.1 : 1.75} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </nav>

      {/* Modal: Cambiar contraseña */}
      <Modal
        open={modalPasswordOpen}
        onClose={() => setModalPasswordOpen(false)}
        title="Cambiar contraseña"
        size="sm"
        icon={KeyRound}
        footer={
          <div className="flex items-center justify-end gap-2.5 w-full">
            <button
              type="button"
              onClick={() => setModalPasswordOpen(false)}
              className="btn btn-secondary text-xs cursor-pointer"
            >
              Cancelar
            </button>
            <button
              type="submit"
              form="form-portal-pwd"
              disabled={guardandoPwd || !pwdNueva.trim()}
              className="btn btn-primary text-xs cursor-pointer"
            >
              {guardandoPwd ? 'Guardando…' : 'Guardar'}
            </button>
          </div>
        }
      >
        {errorPwd && <AlertBanner type="error" message={errorPwd} className="mb-3" />}

        <form id="form-portal-pwd" onSubmit={guardarNuevoPassword} className="space-y-3 text-xs">
          {cliente?.tiene_password && (
            <div>
              <label htmlFor="portal-pwd-actual" className="label text-xs">
                Contraseña actual
              </label>
              <input
                id="portal-pwd-actual"
                type="password"
                required
                autoFocus
                autoComplete="current-password"
                value={pwdActual}
                onChange={(e) => setPwdActual(e.target.value)}
                className="input text-xs py-2"
              />
            </div>
          )}

          <div>
            <label htmlFor="portal-pwd-nueva" className="label text-xs">
              Nueva contraseña
            </label>
            <input
              id="portal-pwd-nueva"
              type="password"
              required
              autoFocus={!cliente?.tiene_password}
              autoComplete="new-password"
              minLength={3}
              value={pwdNueva}
              onChange={(e) => setPwdNueva(e.target.value)}
              className="input text-xs py-2"
            />
            <p className="mt-1 text-[11px] text-ink-400">Mínimo 3 caracteres.</p>
          </div>
        </form>
      </Modal>
    </div>
  );
}
