// Ficha completa del cliente: datos, diagnóstico MikroTik, pagos, equipos y tickets.
import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  ArrowLeft,
  Activity,
  Wifi,
  ShieldCheck,
  CreditCard,
  MapPin,
  RefreshCw,
  Copy,
  Check,
  Eye,
  EyeOff,
  ExternalLink,
  DollarSign,
  Radio,
  Edit,
  AlertCircle,
  Lock,
  MessageCircle,
  Power,
  User,
  Printer,
  FileText,
  Calendar,
  MessageSquare,
  Wrench,
  Clock,
  Plus,
  Building2,
} from 'lucide-react';
import {
  PageTabs,
  Modal,
  ToastNotification,
  ConfirmModal,
  SemaforoBadge,
  ClasificacionBadge,
  Skeleton,
  SkeletonTableRows,
} from '../components/ui';
import ModalClienteForm from '../components/clientes/ModalClienteForm';
import TabTicketsCliente from '../components/clientes/TabTicketsCliente';
import GraficaConsumoCliente from '../components/clientes/GraficaConsumoCliente';
import { imprimirReciboPago } from '../utils/impresion';
import { etiquetaModoControl, etiquetaTipoConexion } from '../utils/modosRouter';

// Convierte la respuesta de error del servidor en un texto legible.
const extraerMensajeError = (err, fallback = 'No se pudo completar la operación.') => {
  if (!err) return fallback;
  const detail = err.response?.data?.detail ?? err.message;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => (typeof d === 'string' ? d : d.msg || `${d.loc?.slice(-1)[0] || 'campo'}: error`))
      .join(' · ');
  }
  if (typeof detail === 'object' && detail !== null) {
    return detail.msg || JSON.stringify(detail);
  }
  return fallback;
};

// Muestra toda la información de un cliente, acciones en MikroTik, pagos y tickets.
export default function ClienteDetalle() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const puedeCrearServicio = user?.rol_id !== 2;

  const [cliente, setCliente] = useState(null);
  const [catalogos, setCatalogos] = useState({ planes: [], sectores: [], tipos_cliente: [] });
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [tabActiva, setTabActiva] = useState('perfil');

  const [ejecutandoAccionMk, setEjecutandoAccionMk] = useState(false);
  const [mensajeAccionMk, setMensajeAccionMk] = useState({ tipo: '', texto: '' });

  const [traficoEnVivo, setTraficoEnVivo] = useState(null);
  const [diagnostico, setDiagnostico] = useState({ cargando: false, data: null, error: '' });

  const [pagos, setPagos] = useState([]);
  const [cargandoPagos, setCargandoPagos] = useState(false);
  const [imprimiendoRecibo, setImprimiendoRecibo] = useState(false);

  const [modalAmarre, setModalAmarre] = useState(null);

  const [modalEditar, setModalEditar] = useState(false);
  const [tabModalEditar, setTabModalEditar] = useState('titular');
  const [confirmarCorteModal, setConfirmarCorteModal] = useState(null);
  const [equiposInstalados, setEquiposInstalados] = useState([]);
  const [serviciosTitular, setServiciosTitular] = useState(null);
  const [historialEstados, setHistorialEstados] = useState([]);
  const [modalNuevoServicio, setModalNuevoServicio] = useState(null);

  // Visibilidad de contraseñas
  const [mostrarPass, setMostrarPass] = useState({
    passDefault: false,
    passCustom: false,
    passWifi: false,
    passPortal: false,
    passAntena: false,
  });

  // Estado copiado portapapeles
  const [copiadoCampo, setCopiadoCampo] = useState('');

  const copiarTexto = (campo, texto) => {
    if (!texto) return;
    navigator.clipboard.writeText(texto);
    setCopiadoCampo(campo);
    setTimeout(() => setCopiadoCampo(''), 2000);
  };

  const toggleMostrar = (campo) => {
    setMostrarPass((prev) => ({ ...prev, [campo]: !prev[campo] }));
  };

  // Carga la ficha del cliente junto con catálogos, equipos, servicios e historial.
  const cargarCliente = async () => {
    try {
      setCargando(true);
      setError('');
      const [resCliente, resCat, resEquipos, resServicios, resHistorial] = await Promise.all([
        api.get(`/clientes/${id}`),
        api.get('/clientes/aux/catalogos'),
        api.get(`/ordenes/equipos-cliente/${id}`).catch(() => ({ data: [] })),
        api.get(`/clientes/${id}/servicios-vinculados`).catch(() => ({ data: null })),
        api.get(`/clientes/${id}/historial`).catch(() => ({ data: [] })),
      ]);

      setCliente(resCliente.data);
      setCatalogos(resCat.data);
      setEquiposInstalados(resEquipos.data || []);
      setServiciosTitular(resServicios.data);
      setHistorialEstados(Array.isArray(resHistorial.data) ? resHistorial.data : []);
    } catch (err) {
      setError(extraerMensajeError(err, 'No se pudo cargar la información del cliente.'));
    } finally {
      setCargando(false);
    }
  };

  const cargarClienteRef = useRef(cargarCliente);
  useEffect(() => {
    cargarClienteRef.current = cargarCliente;
  });

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarClienteRef.current();
    });
    return () => {
      activo = false;
    };
  }, [id]);

  // Consulta estado de conexión y ping del cliente en su router MikroTik.
  const ejecutarDiagnostico = async () => {
    if (!id) return;
    setDiagnostico((prev) => ({ ...prev, cargando: true, error: '' }));
    try {
      const res = await api.get(`/mikrotik/clientes/${id}/diagnostico`);
      setDiagnostico({ cargando: false, data: res.data, error: '' });
    } catch (err) {
      setDiagnostico({
        cargando: false,
        data: null,
        error: extraerMensajeError(err, 'Sin respuesta del router.'),
      });
    }
  };

  const ejecutarDiagnosticoRef = useRef(ejecutarDiagnostico);
  useEffect(() => {
    ejecutarDiagnosticoRef.current = ejecutarDiagnostico;
  });

  const clienteIdActual = cliente?.id;
  const clienteIpActual = cliente?.ip_asignada;
  const clientePppoeActual = cliente?.pppoe_usuario;

  useEffect(() => {
    if (!clienteIdActual || (!clienteIpActual && !clientePppoeActual)) return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) ejecutarDiagnosticoRef.current();
    });
    return () => {
      activo = false;
    };
  }, [clienteIdActual, clienteIpActual, clientePppoeActual]);

  // Sondeo en tiempo real de consumo con backoff exponencial si el router no responde
  useEffect(() => {
    if (!clienteIdActual || !clienteIpActual) return;

    let cancelado = false;
    let timerId = null;
    const INTERVALOS_MS = [2000, 5000, 15000, 30000];
    let fallosConsecutivos = 0;

    const sondearTrafico = async () => {
      if (document.hidden) {
        if (!cancelado) {
          timerId = setTimeout(sondearTrafico, INTERVALOS_MS[0]);
        }
        return;
      }
      try {
        const res = await api.get(`/mikrotik/clientes/${clienteIdActual}/trafico`);
        if (!cancelado) {
          setTraficoEnVivo(res.data);
          fallosConsecutivos = 0;
        }
      } catch {
        fallosConsecutivos = Math.min(fallosConsecutivos + 1, INTERVALOS_MS.length - 1);
      } finally {
        if (!cancelado) {
          timerId = setTimeout(sondearTrafico, INTERVALOS_MS[fallosConsecutivos]);
        }
      }
    };

    const alCambiarVisibilidad = () => {
      if (!document.hidden && !cancelado) {
        if (timerId) clearTimeout(timerId);
        sondearTrafico();
      }
    };
    document.addEventListener('visibilitychange', alCambiarVisibilidad);

    sondearTrafico();

    return () => {
      cancelado = true;
      if (timerId) clearTimeout(timerId);
      document.removeEventListener('visibilitychange', alCambiarVisibilidad);
    };
  }, [clienteIdActual, clienteIpActual]);

  // Cargar historial de pagos al cargar el cliente
  const cargarPagos = () => {
    if (!cliente?.id) return;
    setCargandoPagos(true);
    api
      .get(`/pagos?cliente_id=${cliente.id}`)
      .then((res) => {
        setPagos(Array.isArray(res.data) ? res.data : res.data?.items || []);
      })
      .catch((err) => {
        console.error('Error al cargar pagos del cliente:', err);
      })
      .finally(() => setCargandoPagos(false));
  };

  const cargarPagosRef = useRef(cargarPagos);
  useEffect(() => {
    cargarPagosRef.current = cargarPagos;
  });

  useEffect(() => {
    if (!clienteIdActual) return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarPagosRef.current();
    });
    return () => {
      activo = false;
    };
  }, [clienteIdActual]);

  const imprimirReciboDirecto = async (pagoId, copias = 1) => {
    setImprimiendoRecibo(true);
    await imprimirReciboPago(pagoId, copias);
    setImprimiendoRecibo(false);
  };

  // Ejecuta corte, reactivación, reinicio de sesión o sincronización de cola.
  const ejecutarAccionMikrotik = async (accion) => {
    if (ejecutandoAccionMk) return;
    setEjecutandoAccionMk(true);
    setMensajeAccionMk({ tipo: '', texto: '' });
    try {
      let res;
      if (accion === 'suspender') {
        res = await api.post(`/mikrotik/clientes/${cliente.id}/suspender`);
      } else if (accion === 'reactivar') {
        res = await api.post(`/mikrotik/clientes/${cliente.id}/reactivar`);
      } else if (accion === 'reiniciar') {
        res = await api.post(`/mikrotik/clientes/${cliente.id}/reiniciar-sesion`);
      } else if (accion === 'sincronizar_cola') {
        res = await api.post(`/mikrotik/clientes/${cliente.id}/sincronizar-cola`);
      }

      setMensajeAccionMk({
        tipo: 'exito',
        texto: res?.data?.mensaje || 'Acción ejecutada correctamente en MikroTik.',
      });

      const resC = await api.get(`/clientes/${cliente.id}`);
      setCliente(resC.data);
      ejecutarDiagnostico();
    } catch (err) {
      setMensajeAccionMk({
        tipo: 'error',
        texto: extraerMensajeError(err, 'Fallo al comunicar con RouterOS.'),
      });
    } finally {
      setEjecutandoAccionMk(false);
      setTimeout(() => setMensajeAccionMk({ tipo: '', texto: '' }), 5000);
    }
  };

  // Fija la dirección MAC e IP del cliente en el router.
  const guardarAmarre = async (e) => {
    e.preventDefault();
    if (!modalAmarre || modalAmarre.cargando) return;
    setModalAmarre((prev) => ({ ...prev, cargando: true, error: '', exito: '' }));
    try {
      const res = await api.post(`/mikrotik/clientes/${cliente.id}/amarre-mac`, {
        mac: modalAmarre.mac.trim(),
        interfaz: modalAmarre.interfaz || 'all',
      });
      setModalAmarre((prev) => ({
        ...prev,
        cargando: false,
        exito: res.data?.mensaje || 'Vinculación IP / MAC guardada en MikroTik.',
      }));
      ejecutarDiagnostico();
    } catch (err) {
      setModalAmarre((prev) => ({
        ...prev,
        cargando: false,
        error: extraerMensajeError(err, 'Error al fijar el amarre ARP.'),
      }));
    }
  };

  const abrirModalNuevoServicio = () => {
    const primerPlan = (catalogos.planes || [])[0];
    setModalNuevoServicio({
      etiqueta_servicio: 'Local comercial',
      direccion: '',
      sector_id: cliente?.sector_id || '',
      plan_id: cliente?.plan_id || primerPlan?.id || '',
      ip_asignada: catalogos.siguiente_ip || '',
      mes_gratis: true,
      cargando: false,
      error: '',
    });
  };

  // Crea un servicio adicional vinculado al mismo titular.
  const crearServicioAdicional = async (e) => {
    e.preventDefault();
    if (!modalNuevoServicio || modalNuevoServicio.cargando) return;
    setModalNuevoServicio((prev) => ({ ...prev, cargando: true, error: '' }));
    try {
      const payload = {
        etiqueta_servicio: modalNuevoServicio.etiqueta_servicio.trim(),
        direccion: modalNuevoServicio.direccion.trim(),
        plan_id: Number(modalNuevoServicio.plan_id),
        sector_id: modalNuevoServicio.sector_id ? Number(modalNuevoServicio.sector_id) : null,
        ip_asignada: modalNuevoServicio.ip_asignada?.trim() || null,
        mes_gratis: Boolean(modalNuevoServicio.mes_gratis),
      };
      const res = await api.post(`/clientes/${cliente.id}/servicios`, payload);
      setModalNuevoServicio(null);
      navigate(`/clientes/${res.data.id}`);
    } catch (err) {
      setModalNuevoServicio((prev) => ({
        ...prev,
        cargando: false,
        error: extraerMensajeError(err, 'No se pudo registrar el nuevo servicio.'),
      }));
    }
  };

  // Abrir Modal de Edición Compartido
  const abrirModalEditar = (tabInicial) => {
    const tabDestino =
      typeof tabInicial === 'string'
        ? tabInicial
        : tabActiva === 'equipos'
          ? 'equipos'
          : tabActiva === 'facturacion'
            ? 'cobranza'
            : 'titular';
    setTabModalEditar(tabDestino);
    setModalEditar(true);
  };

  if (cargando) {
    return (
      <div role="status" aria-label="Cargando cliente" className="space-y-5">
        <div className="card px-4 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Skeleton className="h-8 w-8 rounded-lg" />
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <Skeleton className="h-5 w-48" />
                <Skeleton className="h-5 w-20 rounded-md" />
              </div>
              <Skeleton className="h-3 w-56" />
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <Skeleton className="h-8 w-24 rounded-lg" />
            <Skeleton className="h-8 w-24 rounded-lg" />
            <Skeleton className="h-8 w-28 rounded-lg" />
          </div>
        </div>
        <div className="flex gap-2 border-b border-ink-200 pb-2.5">
          <Skeleton className="h-7 w-28 rounded-lg" />
          <Skeleton className="h-7 w-28 rounded-lg" />
          <Skeleton className="h-7 w-28 rounded-lg" />
          <Skeleton className="h-7 w-28 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7 card p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-ink-100 pb-3">
              <Skeleton className="h-4 w-44" />
              <Skeleton className="h-7 w-24 rounded-lg" />
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              <Skeleton className="h-16 rounded-lg" />
              <Skeleton className="h-16 rounded-lg" />
              <Skeleton className="h-16 rounded-lg" />
            </div>
            <Skeleton className="h-40 w-full rounded-lg" />
          </div>
          <div className="lg:col-span-5 card p-5 space-y-4">
            <Skeleton className="h-4 w-36" />
            <div className="space-y-3 pt-1">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div key={idx} className="flex items-center justify-between border-b border-ink-100 pb-2.5">
                  <Skeleton className="h-3 w-24" />
                  <Skeleton className="h-3.5 w-32" />
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (error || !cliente) {
    return (
      <div className="space-y-4">
        <button
          onClick={() => navigate('/clientes')}
          className="btn btn-secondary text-xs flex items-center gap-1.5"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Volver a Clientes</span>
        </button>
        <div className="p-6 bg-white rounded-xl border border-red-200 text-center space-y-3">
          <AlertCircle className="w-8 h-8 text-red-500 mx-auto" />
          <h3 className="text-sm font-bold text-ink-900">Cliente no encontrado</h3>
          <p className="text-xs text-ink-600 max-w-md mx-auto">{error}</p>
        </div>
      </div>
    );
  }

  const sectorAsignado = (catalogos.sectores || []).find((s) => s.id === cliente.sector_id);
  const portalUrl = `${window.location.origin}/portal`;
  const textoClavePortal = cliente.portal_password
    ? cliente.portal_password
    : cliente.tiene_portal_password
      ? '(Configurada — usa tu contraseña asignada)'
      : '(Sin contraseña asignada)';
  const urlWhatsApp = `https://wa.me/52${cliente.telefono}?text=${encodeURIComponent(
    `Hola ${cliente.nombre_completo}, le compartimos sus datos de acceso al Portal de Clientes TecnoService:\n\nEnlace: ${portalUrl}\nUsuario (Teléfono): ${cliente.telefono}\nContraseña: ${textoClavePortal}\n\nDesde aquí puede consultar su fecha de corte y comprobantes de pago.`
  )}`;

  return (
    <div className="space-y-6">
      {/* Notificación flotante de acción MikroTik */}
      {mensajeAccionMk.texto && (
        <ToastNotification
          type={mensajeAccionMk.tipo === 'exito' ? 'success' : 'error'}
          message={mensajeAccionMk.texto}
          onClose={() => setMensajeAccionMk({ tipo: '', texto: '' })}
        />
      )}

      {/* Cabecera Principal del Cliente */}
      <div className="card px-4 py-3 bg-white border border-ink-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => navigate('/clientes')}
            className="grid h-9 w-9 sm:h-8 sm:w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:bg-ink-50 hover:text-ink-900 transition-colors shrink-0 cursor-pointer"
            title="Volver a Clientes"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div className="min-w-0 flex items-center gap-2">
            <h1 className="text-base font-bold text-ink-900 tracking-tight truncate">
              {cliente.nombre_completo}
            </h1>
            {cliente.etiqueta_servicio && (
              <span className="hidden sm:inline-flex items-center px-2 py-0.5 rounded border border-ink-200 bg-ink-50 text-[11px] font-medium text-ink-600 shrink-0">
                {cliente.etiqueta_servicio}
              </span>
            )}
            <ClasificacionBadge clasificacion={cliente.clasificacion_cliente} />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between sm:justify-end gap-3 shrink-0 border-t sm:border-t-0 border-ink-100 pt-2.5 sm:pt-0">
          <SemaforoBadge
            semaforo={
              cliente.estado === 'suspendido' || cliente.semaforo === 'rojo'
                ? 'rojo'
                : cliente.semaforo
            }
          />

          {puedeCrearServicio && (
            <button
              type="button"
              onClick={abrirModalNuevoServicio}
              className="btn btn-secondary py-1.5 px-3 text-xs flex items-center gap-1.5 cursor-pointer"
              title="Agregar otro domicilio o servicio a este titular"
            >
              <Plus className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Nuevo servicio</span>
            </button>
          )}

          <Link
            to="/cobranza"
            state={{ clienteId: cliente.id }}
            className="btn btn-primary py-1.5 px-3 text-xs flex items-center gap-1.5 cursor-pointer"
            title="Cobrar mensualidad"
          >
            <CreditCard className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Cobrar</span>
          </Link>

          <button
            type="button"
            disabled={ejecutandoAccionMk}
            onClick={() => {
              const suspendido =
                cliente.estado_servicio === 'suspendido' || cliente.semaforo === 'rojo';
              const accion = suspendido ? 'reactivar' : 'suspender';
              const pregunta = suspendido
                ? `¿Reactivar el servicio de internet de ${cliente.nombre_completo}?`
                : `¿Cortar manualmente el servicio de internet de ${cliente.nombre_completo}?`;
              setConfirmarCorteModal({ accion, pregunta, suspendido });
            }}
            className={`grid h-8 w-8 place-items-center rounded-lg border transition-colors cursor-pointer ${
              cliente.estado_servicio === 'suspendido' || cliente.semaforo === 'rojo'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                : 'border-ink-200 bg-white text-ink-600 hover:bg-amber-50 hover:text-amber-700 hover:border-amber-200'
            }`}
            title={
              cliente.estado_servicio === 'suspendido' || cliente.semaforo === 'rojo'
                ? 'Reactivar servicio'
                : 'Cortar servicio manualmente'
            }
          >
            <Power className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={abrirModalEditar}
            className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:bg-ink-50 hover:text-ink-900 transition-colors cursor-pointer"
            title="Editar datos del cliente"
          >
            <Edit className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Navegación por pestañas: General, Facturación, Equipos y Tickets */}
      <PageTabs
        activeTab={tabActiva}
        onTabChange={setTabActiva}
        tabs={[
          { id: 'perfil', label: 'General', icon: User },
          { id: 'facturacion', label: 'Facturación', icon: DollarSign },
          { id: 'equipos', label: 'Equipos', icon: Wifi },
          { id: 'tickets', label: 'Tickets', icon: MessageSquare },
          { id: 'historial', label: 'Historial', icon: Clock },
        ]}
      />

      {serviciosTitular?.servicios?.length > 1 && (
        <div className="card p-4 bg-white border border-ink-200 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ink-100 pb-2.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-ink-900">
              <Building2 className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
              <span>Servicios del titular ({serviciosTitular.total_servicios})</span>
            </div>
            <span className="text-xs text-ink-500 tabular">
              Mensualidad acumulada:{' '}
              <strong className="font-mono text-ink-900">
                ${Number(serviciosTitular.mensualidad_acumulada || 0).toFixed(2)} MXN
              </strong>
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 text-xs">
            {serviciosTitular.servicios.map((srv) => (
              <Link
                key={srv.id}
                to={`/clientes/${srv.id}`}
                className={`rounded-lg border p-3 transition-colors block ${
                  srv.es_actual
                    ? 'border-brand-500 bg-brand-50/40'
                    : 'border-ink-200 bg-white hover:bg-ink-50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink-900 truncate">
                    {srv.etiqueta_servicio}
                  </span>
                  <SemaforoBadge semaforo={srv.estado === 'suspendido' ? 'rojo' : srv.semaforo} />
                </div>
                <p className="mt-1 text-[11px] text-ink-500 truncate">{srv.direccion}</p>
                <div className="mt-2 flex items-center justify-between text-[11px] text-ink-600 tabular">
                  <span className="font-mono">{srv.ip_asignada || srv.pppoe_usuario || `#${srv.id}`}</span>
                  <span className="font-mono font-semibold text-ink-900">
                    ${Number(srv.precio_efectivo || 0).toFixed(2)}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </div>
      )}

      {tabActiva === 'perfil' && (
        <div className="space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="card p-5 bg-white border border-ink-200 space-y-3.5 flex flex-col justify-between">
            <div className="space-y-3.5">
              <div className="flex items-center justify-between pb-2 border-b border-ink-100">
                <h3 className="text-xs font-bold text-ink-900 uppercase tracking-wider flex items-center gap-1.5">
                  <Activity className="h-4 w-4 text-ink-400" />
                  Consumo de Red
                </h3>
                <button
                  type="button"
                  onClick={ejecutarDiagnostico}
                  disabled={diagnostico.cargando}
                  className="text-xs font-semibold text-brand-600 hover:text-brand-700 flex items-center gap-1 cursor-pointer"
                >
                  <RefreshCw className={`w-3 h-3 ${diagnostico.cargando ? 'animate-spin' : ''}`} />
                  <span>Probar Ping</span>
                </button>
              </div>

              <div className="space-y-2.5 text-xs">
                {/* Indicador directo de Descarga y Subida en vivo */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 flex items-center justify-between">
                    <span className="text-ink-500 font-medium">Descarga</span>
                    <span className="font-mono text-sm font-bold text-ink-900 tabular-nums">
                      ↓ {traficoEnVivo?.bajada_mbps ?? 0} Mbps
                    </span>
                  </div>
                  <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 flex items-center justify-between">
                    <span className="text-ink-500 font-medium">Subida</span>
                    <span className="font-mono text-sm font-bold text-ink-700 tabular-nums">
                      ↑ {traficoEnVivo?.subida_mbps ?? 0} Mbps
                    </span>
                  </div>
                </div>

                {/* Estado de red */}
                <div className="py-1.5 border-b border-ink-100 space-y-1">
                  <div className="flex justify-between items-center">
                    <span className="text-ink-500">Estado de Conexión:</span>
                    <span
                      className={`font-semibold ${
                        diagnostico.data?.en_linea ? 'text-emerald-700' : 'text-red-600'
                      }`}
                    >
                      {diagnostico.data?.en_linea
                        ? diagnostico.data.latencia_ms !== null
                          ? `En línea (${diagnostico.data.latencia_ms} ms)`
                          : 'En línea'
                        : 'Sin respuesta'}
                    </span>
                  </div>
                  {(diagnostico.data?.detalle || diagnostico.error) && (
                    <p className="text-[11px] text-ink-500 text-right leading-snug break-words">
                      {diagnostico.data?.detalle || diagnostico.error}
                    </p>
                  )}
                </div>

                <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                  <span className="text-ink-500">
                    {cliente.tipo_conexion === 'pppoe' || diagnostico.data?.modo_control_efectivo === 'pppoe'
                      ? 'Usuario PPPoE:'
                      : 'IP Asignada:'}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono font-bold text-ink-900">
                      {cliente.tipo_conexion === 'pppoe' || diagnostico.data?.modo_control_efectivo === 'pppoe'
                        ? cliente.pppoe_usuario || 'Sin configurar'
                        : cliente.ip_asignada || 'Sin IP'}
                    </span>
                    {(cliente.ip_asignada || cliente.pppoe_usuario) && (
                      <button
                        type="button"
                        onClick={() =>
                          copiarTexto(
                            'ip',
                            cliente.tipo_conexion === 'pppoe' || diagnostico.data?.modo_control_efectivo === 'pppoe'
                              ? cliente.pppoe_usuario
                              : cliente.ip_asignada
                          )
                        }
                        className="text-ink-400 hover:text-brand-600 cursor-pointer"
                        title="Copiar"
                      >
                        {copiadoCampo === 'ip' ? (
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                </div>

                {(cliente.tipo_conexion === 'pppoe' || diagnostico.data?.modo_control_efectivo === 'pppoe') &&
                  cliente.ip_asignada && (
                    <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                      <span className="text-ink-500">IP Remota:</span>
                      <span className="font-mono font-semibold text-ink-800">{cliente.ip_asignada}</span>
                    </div>
                  )}

                <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                  <span className="text-ink-500">Control en Router:</span>
                  <span className="font-medium text-ink-800">
                    {diagnostico.data?.modo_control_efectivo
                      ? etiquetaModoControl(diagnostico.data.modo_control_efectivo, true)
                      : etiquetaTipoConexion(cliente.tipo_conexion, true)}
                  </span>
                </div>

                <div className="flex justify-between items-center py-1">
                  <span className="text-ink-500">Sector / Nodo:</span>
                  <span className="font-semibold text-ink-800">
                    {sectorAsignado ? sectorAsignado.nombre : 'Sin sector'}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="card p-5 bg-white border border-ink-200 space-y-3.5 flex flex-col justify-between">
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-ink-100">
                <h3 className="text-xs font-bold text-ink-900 uppercase tracking-wider flex items-center gap-1.5">
                  <MapPin className="h-4 w-4 text-ink-400" />
                  Ubicación y Contacto
                </h3>
              </div>

              <div>
                <span className="text-[11px] text-ink-500 font-medium block">Domicilio</span>
                <p className="text-ink-900 font-semibold mt-0.5 leading-relaxed">
                  {cliente.direccion || 'Domicilio conocido'}
                </p>
              </div>

              <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                <span className="text-ink-500">Teléfono Principal:</span>
                <span className="font-mono font-bold text-ink-900">{cliente.telefono}</span>
              </div>

              <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                <span className="text-ink-500">Coordenadas GPS:</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-ink-800">
                    {cliente.latitud && cliente.longitud
                      ? `${cliente.latitud}, ${cliente.longitud}`
                      : 'No registradas'}
                  </span>
                  {cliente.latitud && cliente.longitud && (
                    <a
                      href={`https://www.google.com/maps?q=${cliente.latitud},${cliente.longitud}`}
                      target="_blank"
                      rel="noreferrer"
                      className="text-brand-600 hover:text-brand-700"
                      title="Abrir en Google Maps"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                </div>
              </div>

              <div className="flex justify-between items-center py-1">
                <span className="text-ink-500">Fecha de Instalación:</span>
                <span className="font-mono text-ink-700">
                  {cliente.fecha_instalacion || cliente.fecha_registro || '—'}
                </span>
              </div>
            </div>
          </div>

          <div className="card p-5 bg-white border border-ink-200 space-y-3.5 flex flex-col justify-between">
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-ink-100">
                <h3 className="text-xs font-bold text-ink-900 uppercase tracking-wider flex items-center gap-1.5">
                  <Lock className="h-4 w-4 text-ink-400" />
                  Acceso al Panel del Cliente
                </h3>
                <a
                  href={portalUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[11px] font-semibold text-brand-600 hover:underline flex items-center gap-1"
                >
                  <span>Ir al Panel</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              </div>

              <div>
                <span className="text-[11px] text-ink-500 font-medium block mb-1">
                  Usuario (Teléfono del cliente)
                </span>
                <div className="flex items-center justify-between p-2.5 bg-ink-50 rounded-lg border border-ink-200">
                  <span className="font-mono text-xs font-bold text-ink-900">{cliente.telefono}</span>
                  <button
                    type="button"
                    onClick={() => copiarTexto('tel_user', cliente.telefono)}
                    className="text-ink-400 hover:text-ink-700 cursor-pointer"
                    title="Copiar usuario"
                  >
                    {copiadoCampo === 'tel_user' ? (
                      <Check className="w-3.5 h-3.5 text-emerald-600" />
                    ) : (
                      <Copy className="w-3.5 h-3.5" />
                    )}
                  </button>
                </div>
              </div>

              <div>
                <span className="text-[11px] text-ink-500 font-medium block mb-1">
                  Contraseña del Panel
                </span>
                <div className="flex items-center justify-between p-2.5 bg-ink-50 rounded-lg border border-ink-200">
                  <span className="font-mono text-xs font-semibold text-ink-900">
                    {cliente.portal_password
                      ? mostrarPass.passPortal
                        ? cliente.portal_password
                        : '••••••••'
                      : cliente.tiene_portal_password
                        ? '••••••••'
                        : 'Sin contraseña asignada'}
                  </span>
                  {cliente.portal_password ? (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => toggleMostrar('passPortal')}
                        className="text-ink-400 hover:text-ink-700 cursor-pointer"
                        title="Mostrar / ocultar contraseña"
                      >
                        {mostrarPass.passPortal ? (
                          <EyeOff className="w-3.5 h-3.5" />
                        ) : (
                          <Eye className="w-3.5 h-3.5" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => copiarTexto('portal_pass', cliente.portal_password)}
                        className="text-ink-400 hover:text-ink-700 cursor-pointer"
                        title="Copiar contraseña"
                      >
                        {copiadoCampo === 'portal_pass' ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </div>
                  ) : cliente.tiene_portal_password ? (
                    <span className="text-[11px] font-medium text-emerald-700">Configurada</span>
                  ) : null}
                </div>
              </div>
            </div>

            <div className="pt-2 flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  copiarTexto(
                    'msg_wa',
                    `Hola ${cliente.nombre_completo}, tus datos para entrar al Panel TecnoService:\nEnlace: ${portalUrl}\nUsuario: ${cliente.telefono}\nContraseña: ${textoClavePortal}`
                  )
                }
                className="flex-1 btn btn-secondary py-2 text-xs flex items-center justify-center gap-1.5 cursor-pointer"
              >
                {copiadoCampo === 'msg_wa' ? (
                  <Check className="w-3.5 h-3.5 text-emerald-600" />
                ) : (
                  <Copy className="w-3.5 h-3.5" />
                )}
                <span>Copiar Acceso</span>
              </button>
              <a
                href={urlWhatsApp}
                target="_blank"
                rel="noreferrer"
                className="flex-1 btn btn-secondary py-2 text-xs flex items-center justify-center gap-1.5"
              >
                <MessageCircle className="w-3.5 h-3.5 text-emerald-600" />
                <span>WhatsApp</span>
              </a>
            </div>
          </div>
        </div>

        {(cliente.ip_asignada || cliente.pppoe_usuario) && (
          <GraficaConsumoCliente
            clienteId={cliente.id}
            traficoEnVivo={traficoEnVivo}
          />
        )}
        </div>
      )}

      {/* PESTAÑA: FACTURACIÓN */}
      {tabActiva === 'facturacion' && (
        <div className="space-y-4">
          {/* Resumen de Facturación */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            {/* Tarjeta 1: Vencimiento y Estado */}
            <div className="card p-4 bg-white border border-ink-200 rounded-lg space-y-1">
              <div className="flex items-center justify-between text-ink-500 mb-1">
                <span className="text-[11px] font-medium uppercase tracking-wider text-ink-500">
                  Próximo Vencimiento
                </span>
                <Calendar className="w-4 h-4 text-ink-400" />
              </div>
              <div className="text-base font-bold font-mono text-ink-900 tabular-nums">
                {cliente.fecha_vencimiento || `Día ${cliente.dia_pago || 15}`}
              </div>
              <div className="text-xs text-ink-500 pt-0.5">
                Corte los días <strong className="font-mono text-ink-800">{cliente.dia_pago || 15}</strong>
              </div>
            </div>

            {/* Tarjeta 2: Recaudación Histórica */}
            <div className="card p-4 bg-white border border-ink-200 rounded-lg space-y-1">
              <div className="flex items-center justify-between text-ink-500 mb-1">
                <span className="text-[11px] font-medium uppercase tracking-wider text-ink-500">
                  Total Recaudado
                </span>
                <CreditCard className="w-4 h-4 text-ink-400" />
              </div>
              <div className="text-base font-bold font-mono text-ink-900 tabular-nums">
                ${pagos.reduce((acc, p) => acc + (parseFloat(p.monto || p.monto_pagado || 0) || 0), 0).toFixed(2)}{' '}
                <span className="text-[11px] font-normal text-ink-500">MXN</span>
              </div>
            </div>
          </div>

          {/* Tabla de Historial de Pagos */}
          <div className="card bg-white border border-ink-200 rounded-lg overflow-hidden">
            <div className="p-4 border-b border-ink-200 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-bold text-ink-900">Historial de Cobranza</h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={cargarPagos}
                  disabled={cargandoPagos}
                  className="btn btn-secondary py-1.5 px-3 text-xs flex items-center gap-1.5 cursor-pointer"
                  title="Recargar pagos"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${cargandoPagos ? 'animate-spin' : ''}`} />
                  <span>Actualizar</span>
                </button>
                <Link
                  to="/cobranza"
                  state={{ clienteId: cliente.id }}
                  className="btn btn-primary py-1.5 px-3 text-xs flex items-center gap-1.5"
                >
                  <CreditCard className="w-3.5 h-3.5" />
                  <span>Cobrar Mensualidad</span>
                </Link>
              </div>
            </div>

            {cargandoPagos ? (
              <div role="status" aria-label="Cargando historial de pagos" className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50/70 text-[12px] font-medium text-ink-500">
                      <th className="py-2.5 px-4 font-medium">Folio</th>
                      <th className="py-2.5 px-4 font-medium">Fecha</th>
                      <th className="py-2.5 px-4 font-medium">Periodo Cubierto</th>
                      <th className="py-2.5 px-4 font-medium">Método</th>
                      <th className="py-2.5 px-4 font-medium text-right">Monto</th>
                      <th className="py-2.5 px-4 font-medium text-center">Estado</th>
                      <th className="py-2.5 px-4 font-medium text-right">Comprobante</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    <SkeletonTableRows
                      rows={4}
                      columns={[
                        { type: 'mono-sm', tdClass: 'py-3 px-4' },
                        { type: 'mono', tdClass: 'py-3 px-4' },
                        { type: 'text', width: 'w-40', tdClass: 'py-3 px-4' },
                        { type: 'text', width: 'w-20', tdClass: 'py-3 px-4' },
                        { type: 'price-right', align: 'right', tdClass: 'py-3 px-4' },
                        { type: 'badge-center', align: 'center', tdClass: 'py-3 px-4' },
                        { type: 'price-right', align: 'right', tdClass: 'py-3 px-4' },
                      ]}
                    />
                  </tbody>
                </table>
              </div>
            ) : pagos.length === 0 ? (
              <div className="p-10 text-center">
                <FileText className="w-8 h-8 text-ink-300 mx-auto mb-2" />
                <h4 className="text-xs font-semibold text-ink-700">Sin pagos registrados</h4>
                <p className="text-[11px] text-ink-500 mt-1 max-w-sm mx-auto">
                  Este cliente aún no tiene cobros registrados.
                </p>
                <div className="mt-3">
                  <Link
                    to="/cobranza"
                    state={{ clienteId: cliente.id }}
                    className="btn btn-secondary text-xs inline-flex items-center gap-1.5"
                  >
                    <CreditCard className="w-3.5 h-3.5" />
                    <span>Registrar Primer Cobro</span>
                  </Link>
                </div>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50/70 text-[12px] font-medium text-ink-500">
                      <th className="py-2.5 px-4 font-medium">Folio</th>
                      <th className="py-2.5 px-4 font-medium">Fecha</th>
                      <th className="py-2.5 px-4 font-medium">Periodo Cubierto</th>
                      <th className="py-2.5 px-4 font-medium">Método</th>
                      <th className="py-2.5 px-4 font-medium text-right">Monto</th>
                      <th className="py-2.5 px-4 font-medium text-center">Estado</th>
                      <th className="py-2.5 px-4 font-medium text-right">Comprobante</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    {pagos.map((p) => {
                      const fechaStr = p.fecha_pago ? String(p.fecha_pago).slice(0, 10) : '—';
                      const montoNum = parseFloat(p.monto || p.monto_pagado || 0);
                      const periodoStr =
                        p.periodo_inicio && p.periodo_fin
                          ? `${String(p.periodo_inicio).slice(0, 10)} al ${String(p.periodo_fin).slice(0, 10)}`
                          : p.periodo_facturado || p.concepto || 'Mensualidad';

                      return (
                        <tr key={p.id} className="hover:bg-ink-50/50 transition-colors">
                          <td className="py-3 px-4 font-mono font-medium text-ink-900 tabular-nums">
                            {p.folio || `#${p.id}`}
                          </td>
                          <td className="py-3 px-4 text-ink-700 font-mono tabular-nums">
                            {fechaStr}
                          </td>
                          <td className="py-3 px-4 text-ink-800">
                            <span className="font-medium">{periodoStr}</span>
                            {p.dias_cubiertos && (
                              <span className="text-[11px] text-ink-400 block">
                                ({p.dias_cubiertos} días cubiertos)
                              </span>
                            )}
                          </td>
                          <td className="py-3 px-4 capitalize text-ink-700 text-xs">
                            {p.metodo_pago || 'efectivo'}
                          </td>
                          <td className="py-3 px-4 text-right font-mono font-bold text-emerald-700 tabular-nums">
                            ${montoNum.toFixed(2)}
                          </td>
                          <td className="py-3 px-4 text-center">
                            <span className="text-xs font-medium text-emerald-700">
                              {p.estado === 'activo' ? 'Pagado' : p.estado || 'Registrado'}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-right">
                            <button
                              type="button"
                              onClick={() => imprimirReciboDirecto(p.id, 1)}
                              disabled={imprimiendoRecibo}
                              className="btn btn-secondary py-1 px-2.5 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                              title="Reimprimir recibo / comprobante"
                            >
                              <Printer className="w-3 h-3 text-ink-500" />
                              <span>Recibo</span>
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* PESTAÑA: EQUIPOS */}
      {tabActiva === 'equipos' && (
        <div className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
          {/* Tarjeta 1: Antena CPE */}
          <div className="card p-5 bg-white border border-ink-200 space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-ink-100">
              <h3 className="text-xs font-bold text-ink-900 uppercase tracking-wider flex items-center gap-1.5">
                <Radio className="h-4 w-4 text-ink-400" />
                Antena CPE
              </h3>
            </div>

            <div className="space-y-3 text-xs">
              <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                <span className="text-ink-500">Modelo de Antena:</span>
                <span className="font-semibold text-ink-900">
                  {cliente.antena_modelo || 'No registrado'}
                </span>
              </div>

              <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                <span className="text-ink-500">IP de Gestión Antena:</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono font-semibold text-ink-900">
                    {cliente.antena_ip || 'No registrada'}
                  </span>
                  {cliente.antena_ip && (
                    <>
                      <button
                        type="button"
                        onClick={() => copiarTexto('ant_ip', cliente.antena_ip)}
                        className="text-ink-400 hover:text-ink-700 cursor-pointer"
                        title="Copiar IP"
                      >
                        {copiadoCampo === 'ant_ip' ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                      <a
                        href={`http://${cliente.antena_ip}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-ink-400 hover:text-brand-600"
                        title="Abrir interfaz web de la antena"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    </>
                  )}
                </div>
              </div>

              <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                <span className="text-ink-500">MAC de la Antena:</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono font-semibold text-ink-900 uppercase">
                    {cliente.antena_mac || 'No registrada'}
                  </span>
                  {cliente.antena_mac && (
                    <button
                      type="button"
                      onClick={() => copiarTexto('ant_mac', cliente.antena_mac)}
                      className="text-ink-400 hover:text-ink-700 cursor-pointer"
                      title="Copiar MAC"
                    >
                      {copiadoCampo === 'ant_mac' ? (
                        <Check className="w-3.5 h-3.5 text-emerald-600" />
                      ) : (
                        <Copy className="w-3.5 h-3.5" />
                      )}
                    </button>
                  )}
                </div>
              </div>

              <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 space-y-2">
                <span className="text-[11px] font-bold text-ink-800 block">
                  Credenciales de Acceso a la Antena
                </span>

                <div className="flex justify-between items-center py-1 border-b border-ink-200/70">
                  <span className="text-ink-500">Usuario Antena:</span>
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono font-semibold text-ink-900">
                      {cliente.antena_user || '—'}
                    </span>
                    {cliente.antena_user && (
                      <button
                        type="button"
                        onClick={() => copiarTexto('ant_user', cliente.antena_user)}
                        className="text-ink-400 hover:text-ink-700 cursor-pointer"
                        title="Copiar usuario"
                      >
                        {copiadoCampo === 'ant_user' ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                </div>

                <div className="flex justify-between items-center py-1">
                  <span className="text-ink-500">Contraseña Antena:</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-ink-900">
                      {cliente.antena_pass
                        ? mostrarPass.passAntena
                          ? cliente.antena_pass
                          : '••••••••'
                        : '—'}
                    </span>
                    {cliente.antena_pass && (
                      <>
                        <button
                          type="button"
                          onClick={() => toggleMostrar('passAntena')}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Mostrar / ocultar contraseña"
                        >
                          {mostrarPass.passAntena ? (
                            <EyeOff className="w-3.5 h-3.5" />
                          ) : (
                            <Eye className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => copiarTexto('ant_pass', cliente.antena_pass)}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Copiar contraseña"
                        >
                          {copiadoCampo === 'ant_pass' ? (
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Tarjeta 2: Router Wi-Fi */}
          <div className="card p-5 bg-white border border-ink-200 space-y-4">
            <div className="flex items-center justify-between pb-2 border-b border-ink-100">
              <h3 className="text-xs font-bold text-ink-900 uppercase tracking-wider flex items-center gap-1.5">
                <Wifi className="h-4 w-4 text-ink-400" />
                Router Wi-Fi
              </h3>
            </div>

            <div className="space-y-3 text-xs">
              <div className="flex justify-between items-center py-1.5 border-b border-ink-100">
                <span className="text-ink-500">Modelo / Marca del Router:</span>
                <span className="font-semibold text-ink-900">
                  {cliente.router_modelo || 'No registrado'}
                </span>
              </div>

              <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 space-y-2">
                <span className="text-[11px] font-bold text-ink-800 block">
                  Red Wi-Fi Actual
                </span>

                <div className="flex justify-between items-center py-1 border-b border-ink-200/70">
                  <span className="text-ink-500">Nombre (SSID):</span>
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono font-semibold text-ink-900">
                      {cliente.wifi_ssid || '—'}
                    </span>
                    {cliente.wifi_ssid && (
                      <button
                        type="button"
                        onClick={() => copiarTexto('ssid', cliente.wifi_ssid)}
                        className="text-ink-400 hover:text-ink-700 cursor-pointer"
                        title="Copiar SSID actual"
                      >
                        {copiadoCampo === 'ssid' ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                </div>

                <div className="flex justify-between items-center py-1">
                  <span className="text-ink-500">Contraseña Wi-Fi:</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-ink-900">
                      {cliente.wifi_password
                        ? mostrarPass.passWifi
                          ? cliente.wifi_password
                          : '••••••••'
                        : '—'}
                    </span>
                    {cliente.wifi_password && (
                      <>
                        <button
                          type="button"
                          onClick={() => toggleMostrar('passWifi')}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Mostrar / ocultar contraseña"
                        >
                          {mostrarPass.passWifi ? (
                            <EyeOff className="w-3.5 h-3.5" />
                          ) : (
                            <Eye className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => copiarTexto('wifi_pass', cliente.wifi_password)}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Copiar contraseña Wi-Fi"
                        >
                          {copiadoCampo === 'wifi_pass' ? (
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>

              <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 space-y-2">
                <span className="text-[11px] font-bold text-ink-800 block">
                  Credenciales del Router (Admin y Fábrica)
                </span>

                <div className="flex justify-between items-center py-1 border-b border-ink-200/70">
                  <span className="text-ink-500">Admin (ISP):</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-ink-900">
                      {cliente.router_user_custom || '—'} /{' '}
                      {cliente.router_pass_custom
                        ? mostrarPass.passCustom
                          ? cliente.router_pass_custom
                          : '••••••••'
                        : '—'}
                    </span>
                    {cliente.router_pass_custom && (
                      <>
                        <button
                          type="button"
                          onClick={() => toggleMostrar('passCustom')}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Mostrar / ocultar contraseña"
                        >
                          {mostrarPass.passCustom ? (
                            <EyeOff className="w-3.5 h-3.5" />
                          ) : (
                            <Eye className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => copiarTexto('router_admin_pass', cliente.router_pass_custom)}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Copiar contraseña del router"
                        >
                          {copiadoCampo === 'router_admin_pass' ? (
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </>
                    )}
                  </div>
                </div>

                <div className="flex justify-between items-center py-1">
                  <span className="text-ink-500">Fábrica (Etiqueta):</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-ink-900">
                      {cliente.router_user_default || '—'} /{' '}
                      {cliente.router_pass_default
                        ? mostrarPass.passDefault
                          ? cliente.router_pass_default
                          : '••••••••'
                        : '—'}
                    </span>
                    {cliente.router_pass_default && (
                      <>
                        <button
                          type="button"
                          onClick={() => toggleMostrar('passDefault')}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Mostrar / ocultar contraseña"
                        >
                          {mostrarPass.passDefault ? (
                            <EyeOff className="w-3.5 h-3.5" />
                          ) : (
                            <Eye className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => copiarTexto('wifi_def_pass', cliente.router_pass_default)}
                          className="text-ink-400 hover:text-ink-700 cursor-pointer"
                          title="Copiar contraseña"
                        >
                          {copiadoCampo === 'wifi_def_pass' ? (
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="card p-5 bg-white border border-ink-200 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-ink-100">
            <h3 className="text-xs font-bold text-ink-900 uppercase tracking-wider flex items-center gap-1.5">
              <Wrench className="h-4 w-4 text-ink-400" />
              Equipos vinculados por instalación
            </h3>
            <button
              type="button"
              onClick={() =>
                navigate('/instalaciones', {
                  state: {
                    clienteId: cliente.id,
                    origenMaterial: cliente.estado === 'activo' ? 'sin_stock' : 'auto',
                  },
                })
              }
              className="btn btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Wrench className="w-3.5 h-3.5" />
              <span>Registrar instalación / equipos</span>
            </button>
          </div>

          {equiposInstalados.length > 0 ? (
            <div className="overflow-x-auto rounded-lg border border-ink-200">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <tr>
                    <th className="px-3 py-2">Equipo</th>
                    <th className="px-3 py-2">Número de Serie</th>
                    <th className="px-3 py-2">MAC</th>
                    <th className="px-3 py-2">Fecha</th>
                    <th className="px-3 py-2">Estado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 bg-white">
                  {equiposInstalados.map((eq) => (
                    <tr key={eq.id}>
                      <td className="px-3 py-2 font-medium text-ink-900">
                        {eq.nombre_producto || `Producto #${eq.producto_id}`}
                      </td>
                      <td className="px-3 py-2 font-mono text-ink-700">
                        {eq.numero_serie || '—'}
                      </td>
                      <td className="px-3 py-2 font-mono uppercase text-ink-700">
                        {eq.mac_address || '—'}
                      </td>
                      <td className="px-3 py-2 text-ink-600 tabular-nums">
                        {eq.fecha_instalacion || '—'}
                      </td>
                      <td className="px-3 py-2 capitalize text-ink-800">{eq.estado}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-ink-500">
              Sin equipos vinculados por orden de instalación. Si el cliente ya cuenta con servicio
              instalado, puedes vincular sus equipos desde Instalaciones en modo{' '}
              <strong className="text-ink-700">Ya instalado (sin stock)</strong> sin afectar el
              inventario.
            </p>
          )}
        </div>
        </div>
      )}

      {/* VISTA: TICKETS */}
      {tabActiva === 'tickets' && <TabTicketsCliente clienteId={id} />}

      {/* PESTAÑA: HISTORIAL DE ESTADOS */}
      {tabActiva === 'historial' && (
        <div className="card bg-white border border-ink-200 rounded-lg overflow-hidden">
          <div className="p-4 border-b border-ink-200 flex items-center justify-between gap-3">
            <h3 className="text-sm font-semibold text-ink-900">Historial de Estado y Plan</h3>
            <span className="text-xs text-ink-500 tabular">
              {historialEstados.length} {historialEstados.length === 1 ? 'evento' : 'eventos'}
            </span>
          </div>
          {historialEstados.length === 0 ? (
            <div className="p-10 text-center text-xs text-ink-500">
              Sin movimientos de estado registrados.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs tabular">
                <thead>
                  <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <th className="py-2.5 px-4">Fecha</th>
                    <th className="py-2.5 px-4">Evento</th>
                    <th className="py-2.5 px-4">Transición</th>
                    <th className="py-2.5 px-4">Origen</th>
                    <th className="py-2.5 px-4">Motivo</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {historialEstados.map((h) => {
                    const esPositivo = ['alta', 'activacion', 'reactivacion'].includes(h.tipo_evento);
                    const esCorte = ['suspension', 'cancelacion'].includes(h.tipo_evento);
                    const fechaFmt = h.fecha
                      ? new Date(h.fecha).toLocaleString('es-MX', {
                          year: 'numeric',
                          month: '2-digit',
                          day: '2-digit',
                          hour: '2-digit',
                          minute: '2-digit',
                        })
                      : '—';
                    return (
                      <tr key={h.id} className="hover:bg-ink-50/60 transition-colors">
                        <td className="py-3 px-4 font-mono text-ink-700 whitespace-nowrap">
                          {fechaFmt}
                        </td>
                        <td className="py-3 px-4">
                          <span
                            className={`font-semibold capitalize ${
                              esPositivo
                                ? 'text-emerald-700'
                                : esCorte
                                  ? 'text-red-700'
                                  : 'text-ink-800'
                            }`}
                          >
                            {String(h.tipo_evento || '').replace('_', ' ')}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-ink-800">
                          {h.estado_anterior ? (
                            <span className="capitalize">
                              {h.estado_anterior} → <strong>{h.estado_nuevo}</strong>
                            </span>
                          ) : (
                            <strong className="capitalize">{h.estado_nuevo}</strong>
                          )}
                          {h.nombre_plan_nuevo && (
                            <span className="block text-[11px] text-ink-500">
                              {h.nombre_plan_anterior && h.nombre_plan_anterior !== h.nombre_plan_nuevo
                                ? `${h.nombre_plan_anterior} → ${h.nombre_plan_nuevo}`
                                : h.nombre_plan_nuevo}
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 font-mono text-[11px] text-ink-600">
                          {h.origen}
                        </td>
                        <td className="py-3 px-4 text-ink-600 max-w-md">
                          {h.motivo || '—'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {modalNuevoServicio && (
        <Modal
          open={true}
          onClose={() => setModalNuevoServicio(null)}
          title="Nuevo servicio del mismo titular"
          size="md"
          icon={Building2}
        >
          <form onSubmit={crearServicioAdicional} className="space-y-3.5 text-xs">
            {modalNuevoServicio.error && (
              <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg">
                {modalNuevoServicio.error}
              </div>
            )}

            <p className="text-ink-600">
              Se vinculará un nuevo contrato bajo el titular{' '}
              <strong className="text-ink-900">{cliente.nombre_completo}</strong> ({cliente.telefono}).
            </p>

            <div>
              <label className="label">Nombre de ubicación *</label>
              <input
                type="text"
                required
                value={modalNuevoServicio.etiqueta_servicio}
                onChange={(e) =>
                  setModalNuevoServicio({ ...modalNuevoServicio, etiqueta_servicio: e.target.value })
                }
                placeholder="Ej. Local comercial, Casa 2, Bodega"
                className="input text-xs"
              />
            </div>

            <div>
              <label className="label">Dirección de instalación *</label>
              <input
                type="text"
                required
                value={modalNuevoServicio.direccion}
                onChange={(e) =>
                  setModalNuevoServicio({ ...modalNuevoServicio, direccion: e.target.value })
                }
                placeholder="Calle, número y referencia"
                className="input text-xs"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">Plan *</label>
                <select
                  required
                  value={modalNuevoServicio.plan_id}
                  onChange={(e) =>
                    setModalNuevoServicio({ ...modalNuevoServicio, plan_id: e.target.value })
                  }
                  className="select w-full text-xs"
                >
                  {(catalogos.planes || []).map((pl) => (
                    <option key={pl.id} value={pl.id}>
                      {pl.nombre} (${Number(pl.precio).toFixed(0)})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">Sector</label>
                <select
                  value={modalNuevoServicio.sector_id}
                  onChange={(e) =>
                    setModalNuevoServicio({ ...modalNuevoServicio, sector_id: e.target.value })
                  }
                  className="select w-full text-xs"
                >
                  <option value="">Sin sector</option>
                  {(catalogos.sectores || []).map((sc) => (
                    <option key={sc.id} value={sc.id}>
                      {sc.nombre}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="label">IP asignada (opcional)</label>
              <input
                type="text"
                value={modalNuevoServicio.ip_asignada}
                onChange={(e) =>
                  setModalNuevoServicio({ ...modalNuevoServicio, ip_asignada: e.target.value })
                }
                placeholder="Ej. 192.168.30.25"
                className="input font-mono text-xs"
              />
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t border-ink-100">
              <button
                type="button"
                onClick={() => setModalNuevoServicio(null)}
                className="btn btn-secondary text-xs"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={modalNuevoServicio.cargando}
                className="btn btn-primary text-xs"
              >
                {modalNuevoServicio.cargando ? 'Guardando…' : 'Crear servicio'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      <ModalClienteForm
        open={modalEditar}
        onClose={() => setModalEditar(false)}
        cliente={cliente}
        catalogos={catalogos}
        tabInicial={tabModalEditar}
        onGuardado={(actualizado) => {
          setCliente(actualizado);
          setModalEditar(false);
          cargarCliente();
        }}
        onAbrirPlanes={() => {
          setModalEditar(false);
          navigate('/planes');
        }}
      />

      {/* MODAL DE AMARRE IP / MAC */}
      {modalAmarre && (
        <Modal
          open={true}
          onClose={() => setModalAmarre(null)}
          title="Amarre IP / MAC en RouterOS (Anti-Clonación)"
          size="md"
          icon={ShieldCheck}
        >
          <form onSubmit={guardarAmarre} className="space-y-4 text-xs">
            {modalAmarre.error && (
              <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg">
                {modalAmarre.error}
              </div>
            )}
            {modalAmarre.exito && (
              <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-lg">
                {modalAmarre.exito}
              </div>
            )}

            <div>
              <label className="text-ink-600 font-semibold block mb-1">Dirección IP del Cliente</label>
              <input
                type="text"
                disabled
                value={cliente.ip_asignada || ''}
                className="input w-full bg-ink-100 font-mono text-xs"
              />
            </div>

            <div>
              <label className="text-ink-600 font-semibold block mb-1">
                Dirección MAC Física a Vincular
              </label>
              <input
                type="text"
                required
                value={modalAmarre.mac}
                onChange={(e) => setModalAmarre({ ...modalAmarre, mac: e.target.value })}
                placeholder="Ej. 32:64:9D:A7:13:24"
                className="input w-full font-mono text-xs uppercase"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-ink-100">
              <button
                type="button"
                onClick={() => setModalAmarre(null)}
                className="btn btn-secondary text-xs"
              >
                Cerrar
              </button>
              <button
                type="submit"
                disabled={modalAmarre.cargando}
                className="btn btn-primary text-xs"
              >
                {modalAmarre.cargando ? 'Guardando en Router…' : 'Fijar Amarre ARP'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      <ConfirmModal
        open={Boolean(confirmarCorteModal)}
        title={confirmarCorteModal?.suspendido ? 'Reactivar servicio' : 'Cortar servicio'}
        message={confirmarCorteModal?.pregunta || ''}
        confirmLabel={confirmarCorteModal?.suspendido ? 'Reactivar' : 'Cortar servicio'}
        cancelLabel="Cancelar"
        tone={confirmarCorteModal?.suspendido ? 'primary' : 'danger'}
        loading={ejecutandoAccionMk}
        onConfirm={() => {
          const accion = confirmarCorteModal?.accion;
          setConfirmarCorteModal(null);
          if (accion) ejecutarAccionMikrotik(accion);
        }}
        onCancel={() => setConfirmarCorteModal(null)}
      />
    </div>
  );
}
