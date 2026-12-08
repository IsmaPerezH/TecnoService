// Administración de routers MikroTik y antenas principales.
import React, { useState, useEffect } from 'react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  Router,
  Plus,
  RefreshCw,
  Edit,
  PowerOff,
  Eye,
  EyeOff,
  Server,
  Loader2,
  Radio,
  HardDrive,
  Activity,
} from 'lucide-react';
import { PageHeader, PageTabs, ActionButton, Modal, EmptyState, AlertBanner, ToastNotification, ConfirmModal, SkeletonTableRows } from '../components/ui';
import TablaAntenas from '../components/antenas/TablaAntenas';
import TabDiagnosticoIps from '../components/red/TabDiagnosticoIps';
import {
  MODOS_CONTROL_ROUTER,
  MODOS_CORTE_ROUTER,
  etiquetaModoControl,
} from '../utils/modosRouter';

const ETIQUETAS_CAMPO_ROUTER = {
  nombre: 'Nombre del router',
  host: 'Host / IP',
  puerto: 'Puerto API',
  puerto_ssh: 'Puerto SSH',
  usuario: 'Usuario API',
  password: 'Contraseña API',
  lista_morosos: 'Address list morosos',
  queue_parent_down: 'Cola padre descarga',
  queue_parent_up: 'Cola padre subida',
};

// Convierte los errores de validación del servidor en un mensaje legible.
function formatearErrorValidacionRouter(detail) {
  if (!Array.isArray(detail)) return detail || 'Error al guardar la configuración del router.';
  return detail
    .map((d) => {
      const campoKey = d.loc?.slice(-1)[0] || '';
      const etiqueta = ETIQUETAS_CAMPO_ROUTER[campoKey] || campoKey || 'Campo';
      const msg = String(d.msg || '');
      if (msg.includes('at least')) {
        const min = d.ctx?.min_length;
        return `${etiqueta}: debe tener al menos ${min || 2} caracteres`;
      }
      if (msg.includes('at most')) {
        const max = d.ctx?.max_length;
        return `${etiqueta}: excede el máximo de ${max || ''} caracteres`;
      }
      if (msg.includes('Field required')) return `${etiqueta}: es obligatorio`;
      return `${etiqueta}: ${msg.replace(/^Value error,\s*/i, '')}`;
    })
    .join(' · ');
}
// Modal para registrar o editar un router MikroTik y detectar su configuración.
function ModalRouter({ router, onClose, onGuardado }) {
  const [form, setForm] = useState({
    nombre: router?.nombre || '',
    host: router?.host || '192.168.88.1',
    puerto: router?.puerto || 8728,
    puerto_ssh: router?.puerto_ssh || 22,
    usuario: router?.usuario || 'admin',
    password: '',
    ubicacion: router?.ubicacion || '',
    modelo_hardware: router?.modelo_hardware || '',
    descripcion: router?.descripcion || '',
    modo_control: router?.modo_control || 'simple_queue',
    modo_corte: router?.modo_corte || 'address_list',
    lista_morosos: router?.lista_morosos || 'morosos',
    queue_parent_down: router?.queue_parent_down || 'Download',
    queue_parent_up: router?.queue_parent_up || 'Upload',
    queue_type_down: router?.queue_type_down || 'default-small',
    queue_type_up: router?.queue_type_up || 'default-small',
    interfaz_lan: router?.interfaz_lan || '',
    interfaz_wan: router?.interfaz_wan || '',
    prefijo_address_list: router?.prefijo_address_list || 'TSEE_PLAN_',
    amarre_arp: Boolean(router?.amarre_arp),
    notas: router?.notas || '',
  });
  const [guardando, setGuardando] = useState(false);
  const [detectando, setDetectando] = useState(false);
  const [avisoDeteccion, setAvisoDeteccion] = useState('');
  const [opcionesDetectadas, setOpcionesDetectadas] = useState({
    queue_parents: [],
    queue_types: [],
    interfaces: [],
    address_lists: [],
  });
  const [error, setError] = useState('');
  const [verPassword, setVerPassword] = useState(false);

  const cambiarModoControl = (nuevoModo) => {
    setForm((prev) => {
      let nuevoCorte = prev.modo_corte;
      if (nuevoModo === 'pppoe' && prev.modo_corte === 'address_list') {
        nuevoCorte = 'pppoe_disable';
      } else if (nuevoModo !== 'pppoe' && prev.modo_corte !== 'address_list') {
        nuevoCorte = 'address_list';
      }
      return { ...prev, modo_control: nuevoModo, modo_corte: nuevoCorte };
    });
  };

  // Inspecciona el router en línea para sugerir modo de control e interfaces.
  const detectarConfiguracion = async () => {
    if (!router?.id) return;
    setDetectando(true);
    setError('');
    setAvisoDeteccion('');
    try {
      const res = await api.get(`/routers/${router.id}/detectar-configuracion`);
      const sug = res.data?.sugerencia || {};
      setOpcionesDetectadas(res.data?.opciones_router || {
        queue_parents: [],
        queue_types: [],
        interfaces: [],
        address_lists: [],
      });
      setForm((prev) => ({
        ...prev,
        modo_control: sug.modo_control || prev.modo_control,
        modo_corte: sug.modo_corte || prev.modo_corte,
        lista_morosos: sug.lista_morosos || prev.lista_morosos,
        queue_parent_down: sug.queue_parent_down || prev.queue_parent_down,
        queue_parent_up: sug.queue_parent_up || prev.queue_parent_up,
        queue_type_down: sug.queue_type_down || prev.queue_type_down,
        queue_type_up: sug.queue_type_up || prev.queue_type_up,
        interfaz_lan: sug.interfaz_lan ?? prev.interfaz_lan,
        interfaz_wan: sug.interfaz_wan ?? prev.interfaz_wan,
        amarre_arp: typeof sug.amarre_arp === 'boolean' ? sug.amarre_arp : prev.amarre_arp,
      }));
      setAvisoDeteccion(res.data?.resumen || 'Configuración detectada desde RouterOS.');
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo inspeccionar la configuración actual del MikroTik.');
    } finally {
      setDetectando(false);
    }
  };

  const enviarForm = async (e) => {
    e.preventDefault();
    if (guardando) return;
    setGuardando(true);
    setError('');
    try {
      const payload = {
        ...form,
        puerto: parseInt(form.puerto, 10) || 8728,
        puerto_ssh: parseInt(form.puerto_ssh, 10) || 22,
        interfaz_lan: form.interfaz_lan?.trim() || null,
        interfaz_wan: form.interfaz_wan?.trim() || null,
      };
      if (router) {
        if (!payload.password) delete payload.password;
        await api.patch(`/routers/${router.id}`, payload);
      } else {
        await api.post('/routers', payload);
      }
      onGuardado();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(formatearErrorValidacionRouter(detail));
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={router ? `Editar Router: ${router.nombre}` : 'Registrar Nuevo Router MikroTik'}
      size="lg"
      icon={Server}
      footer={
        <div className="flex items-center justify-end gap-2.5 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={guardando}
            className="btn btn-ghost text-xs"
          >
            Cancelar
          </button>
          <button
            type="submit"
            form="form-router-mikrotik"
            disabled={guardando}
            className="btn btn-primary text-xs min-w-[140px]"
          >
            {guardando ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Guardando...</span>
              </>
            ) : (
              <span>{router ? 'Guardar Cambios' : 'Registrar Router'}</span>
            )}
          </button>
        </div>
      }
    >
      {error && <div className="mb-4"><AlertBanner type="error" message={error} /></div>}

      <form id="form-router-mikrotik" onSubmit={enviarForm} className="space-y-4 text-xs">
        <div className="p-4 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-3.5">
          <div className="flex items-center justify-between pb-2 border-b border-ink-200/60">
            <h4 className="font-semibold text-ink-900 text-xs tracking-tight">
              Identificación y Ubicación del Nodo
            </h4>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <div className="sm:col-span-2">
              <label className="label">
                Nombre Identificador del Router <span className="text-red-500">*</span>
              </label>
              <input
                className="input font-medium"
                placeholder="Ej. Router AP-Teposcolula / Nodo Central OLT"
                value={form.nombre}
                onChange={(e) => setForm({ ...form, nombre: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">Modelo de Hardware</label>
              <input
                className="input"
                placeholder="Ej. RB750Gr3 / CCR1009 / Cloud Core"
                value={form.modelo_hardware}
                onChange={(e) => setForm({ ...form, modelo_hardware: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Ubicación Física / Caseta</label>
              <input
                className="input"
                placeholder="Ej. Torre Central Teposcolula / Caseta Nodo Norte"
                value={form.ubicacion}
                onChange={(e) => setForm({ ...form, ubicacion: e.target.value })}
              />
            </div>
          </div>
        </div>

        <div className="p-4 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-3.5">
          <div className="flex items-center justify-between pb-2 border-b border-ink-200/60">
            <h4 className="font-semibold text-ink-900 text-xs tracking-tight">
              Parámetros de Conexión API MikroTik
            </h4>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <div>
              <label className="label">
                Dirección IP o Dominio DDNS <span className="text-red-500">*</span>
              </label>
              <input
                className="input font-mono font-semibold text-brand-700 bg-white"
                placeholder="192.168.88.1, 10.8.0.2 o xxxx.sn.mynetname.net"
                value={form.host}
                onChange={(e) => setForm({ ...form, host: e.target.value })}
                required
              />
              <p className="text-[11px] text-ink-400 mt-1">
                Acepta IP local, IP de túnel VPN o dominio MikroTik Cloud DDNS.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="label">Puerto API</label>
                <input
                  className="input font-mono bg-white tabular"
                  type="number"
                  min={1}
                  max={65535}
                  value={form.puerto}
                  onChange={(e) => setForm({ ...form, puerto: e.target.value })}
                />
              </div>
              <div>
                <label className="label">Puerto SSH</label>
                <input
                  className="input font-mono bg-white tabular"
                  type="number"
                  min={1}
                  max={65535}
                  value={form.puerto_ssh}
                  onChange={(e) => setForm({ ...form, puerto_ssh: e.target.value })}
                />
              </div>
            </div>
            <div>
              <label className="label">
                Usuario API <span className="text-red-500">*</span>
              </label>
              <input
                className="input bg-white font-semibold"
                value={form.usuario}
                onChange={(e) => setForm({ ...form, usuario: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">
                {router ? 'Nueva Contraseña (opcional)' : 'Contraseña API *'}
              </label>
              <div className="relative">
                <input
                  className="input pr-10 bg-white"
                  type={verPassword ? 'text' : 'password'}
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  required={!router}
                  placeholder={router ? 'Dejar en blanco para conservar' : '••••••••'}
                />
                <button
                  type="button"
                  onClick={() => setVerPassword(!verPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-500 hover:text-ink-700 cursor-pointer p-1"
                  aria-label="Alternar visibilidad"
                >
                  {verPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div className="p-4 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-ink-200/60">
            <h4 className="font-semibold text-ink-900 text-xs tracking-tight">
              Control de Velocidad y Cortes
            </h4>
            {router?.id && (
              <button
                type="button"
                onClick={detectarConfiguracion}
                disabled={detectando}
                className="btn btn-secondary py-1 px-2.5 text-[11px] cursor-pointer"
              >
                {detectando ? (
                  <>
                    <Loader2 className="w-3 h-3 animate-spin" />
                    <span>Inspeccionando...</span>
                  </>
                ) : (
                  <>
                    <RefreshCw className="w-3 h-3" />
                    <span>Detectar desde MikroTik</span>
                  </>
                )}
              </button>
            )}
          </div>

          {avisoDeteccion && (
            <AlertBanner type="info" message={avisoDeteccion} onDismiss={() => setAvisoDeteccion('')} />
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <div>
              <label className="label">Método de Control de Velocidad</label>
              <select
                className="input bg-white font-semibold"
                value={form.modo_control}
                onChange={(e) => cambiarModoControl(e.target.value)}
              >
                {MODOS_CONTROL_ROUTER.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-ink-500 mt-1">
                {MODOS_CONTROL_ROUTER.find((m) => m.value === form.modo_control)?.detalle}
              </p>
            </div>

            <div>
              <label className="label">Método de Corte por Falta de Pago</label>
              <select
                className="input bg-white"
                value={form.modo_corte}
                onChange={(e) => setForm({ ...form, modo_corte: e.target.value })}
              >
                {MODOS_CORTE_ROUTER.filter((c) =>
                  form.modo_control === 'pppoe' ? c.value !== 'address_list' : c.value === 'address_list'
                ).map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            {form.modo_corte !== 'pppoe_disable' && (
              <div>
                <label className="label">Nombre de Address List (Cortes)</label>
                <input
                  className="input font-mono bg-white"
                  list="datalist-address-lists"
                  value={form.lista_morosos}
                  onChange={(e) => setForm({ ...form, lista_morosos: e.target.value })}
                  placeholder="morosos"
                />
                <datalist id="datalist-address-lists">
                  {opcionesDetectadas.address_lists.map((l) => (
                    <option key={l} value={l} />
                  ))}
                </datalist>
              </div>
            )}

            {form.modo_control === 'pcq_address_list' && (
              <div>
                <label className="label">Prefijo de Listas por Plan</label>
                <input
                  className="input font-mono bg-white"
                  value={form.prefijo_address_list}
                  onChange={(e) => setForm({ ...form, prefijo_address_list: e.target.value })}
                  placeholder="TSEE_PLAN_"
                />
              </div>
            )}

            {(form.modo_control === 'pcq_address_list' || form.modo_control === 'queue_tree_cliente') && (
              <>
                <div>
                  <label className="label">Cola Padre Descarga (/queue/tree)</label>
                  <input
                    className="input font-mono bg-white"
                    list="datalist-queue-parents"
                    value={form.queue_parent_down}
                    onChange={(e) => setForm({ ...form, queue_parent_down: e.target.value })}
                    placeholder="Download"
                  />
                </div>
                <div>
                  <label className="label">Cola Padre Subida (/queue/tree)</label>
                  <input
                    className="input font-mono bg-white"
                    list="datalist-queue-parents"
                    value={form.queue_parent_up}
                    onChange={(e) => setForm({ ...form, queue_parent_up: e.target.value })}
                    placeholder="Upload"
                  />
                </div>
                <datalist id="datalist-queue-parents">
                  {opcionesDetectadas.queue_parents.map((p) => (
                    <option key={p} value={p} />
                  ))}
                </datalist>

                <div>
                  <label className="label">Interfaz LAN (opcional)</label>
                  <input
                    className="input font-mono bg-white"
                    list="datalist-interfaces"
                    value={form.interfaz_lan}
                    onChange={(e) => setForm({ ...form, interfaz_lan: e.target.value })}
                    placeholder="LAN / bridge"
                  />
                </div>
                <div>
                  <label className="label">Interfaz WAN (opcional)</label>
                  <input
                    className="input font-mono bg-white"
                    list="datalist-interfaces"
                    value={form.interfaz_wan}
                    onChange={(e) => setForm({ ...form, interfaz_wan: e.target.value })}
                    placeholder="ether1"
                  />
                </div>
                <datalist id="datalist-interfaces">
                  {opcionesDetectadas.interfaces.map((i) => (
                    <option key={i} value={i} />
                  ))}
                </datalist>
              </>
            )}

            {(form.modo_control === 'queue_tree_cliente' || form.modo_control === 'simple_queue') && (
              <>
                <div>
                  <label className="label">Tipo de Cola Descarga (/queue/type)</label>
                  <input
                    className="input font-mono bg-white"
                    list="datalist-queue-types"
                    value={form.queue_type_down}
                    onChange={(e) => setForm({ ...form, queue_type_down: e.target.value })}
                    placeholder="default-small"
                  />
                </div>
                <div>
                  <label className="label">Tipo de Cola Subida (/queue/type)</label>
                  <input
                    className="input font-mono bg-white"
                    list="datalist-queue-types"
                    value={form.queue_type_up}
                    onChange={(e) => setForm({ ...form, queue_type_up: e.target.value })}
                    placeholder="default-small"
                  />
                </div>
                <datalist id="datalist-queue-types">
                  {opcionesDetectadas.queue_types.map((t) => (
                    <option key={t} value={t} />
                  ))}
                </datalist>
              </>
            )}

            <div className="sm:col-span-2 pt-1">
              <label className="flex items-center gap-2 text-xs text-ink-800 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={form.amarre_arp}
                  onChange={(e) => setForm({ ...form, amarre_arp: e.target.checked })}
                  className="rounded border-ink-300 text-brand-600 focus:ring-brand-500"
                />
                <span>Amarre ARP automático IP + MAC en <code className="font-mono">/ip/arp</code> (redes reply-only)</span>
              </label>
            </div>
          </div>
        </div>

        <div className="p-4 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-2">
          <label className="label text-ink-700 font-semibold text-xs">
            Notas Técnicas y Topología
          </label>
          <textarea
            className="input resize-none bg-white text-xs"
            rows={2}
            placeholder="Detalles sobre interfaz WAN/LAN, VLANs troncales, versión RouterOS o backup..."
            value={form.notas}
            onChange={(e) => setForm({ ...form, notas: e.target.value })}
          />
        </div>
      </form>
    </Modal>
  );
}

// Administra el catálogo de routers MikroTik, pruebas de conexión y antenas.
export default function RouteresAdmin() {
  const { user } = useAuth();
  const esAdmin = user?.rol_id === 1;
  const [tabActiva, setTabActiva] = useState('routers');
  const [routers, setRouters] = useState([]);
  const [antenas, setAntenas] = useState([]);
  const [estados, setEstados] = useState({});
  const [cargando, setCargando] = useState(true);
  const [loadingAntenas, setLoadingAntenas] = useState(true);
  const [pingLoading, setPingLoading] = useState({});
  const [respaldandoId, setRespaldandoId] = useState(null);
  const [modalForm, setModalForm] = useState(null);
  const [modalAntena, setModalAntena] = useState(null);
  const [routerAEliminar, setRouterAEliminar] = useState(null);
  const [eliminandoRouter, setEliminandoRouter] = useState(false);
  const [msg, setMsg] = useState(null);

  const cargarRouters = async () => {
    setCargando(true);
    try {
      const res = await api.get('/routers');
      setRouters(res.data);
    } finally {
      setCargando(false);
    }
  };

  const cargarAntenas = async () => {
    setLoadingAntenas(true);
    try {
      const res = await api.get('/sectores');
      setAntenas(res.data);
    } catch (err) {
      console.error('Error al cargar antenas:', err);
    } finally {
      setLoadingAntenas(false);
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      cargarRouters();
      cargarAntenas();
    });
    return () => {
      activo = false;
    };
  }, []);

  // Verifica si un router responde por API y consulta sus recursos.
  const pingRouter = async (r) => {
    setPingLoading((prev) => ({ ...prev, [r.id]: true }));
    try {
      const res = await api.get(`/routers/${r.id}/estado`);
      setEstados((prev) => ({ ...prev, [r.id]: res.data }));
    } catch {
      setEstados((prev) => ({
        ...prev,
        [r.id]: { estado: 'sin_conexion', error: 'No se pudo conectar' },
      }));
    } finally {
      setPingLoading((prev) => ({ ...prev, [r.id]: false }));
    }
  };

  const pingTodos = () => routers.forEach((r) => pingRouter(r));

  // Ejecuta un respaldo inmediato de la configuración del router.
  const respaldarRouterAhora = async (r) => {
    setRespaldandoId(r.id);
    setMsg(null);
    try {
      const res = await api.post('/respaldos-mikrotik/ejecutar', { router_id: r.id });
      const item = res.data?.items?.[0];
      if (item?.estado === 'error') {
        setMsg({ type: 'error', text: item.error_detalle || `Error al respaldar "${r.nombre}".` });
      } else {
        setMsg({
          type: 'success',
          text: `Respaldo de "${r.nombre}" guardado${item?.drive_estado === 'subido' ? ' y subido a Drive' : ''}.`,
        });
      }
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || `No se pudo respaldar "${r.nombre}".`,
      });
    } finally {
      setRespaldandoId(null);
    }
  };

  const desactivarRouter = (r) => {
    setRouterAEliminar(r);
  };

  const confirmarEliminarRouter = async () => {
    if (!routerAEliminar) return;
    setEliminandoRouter(true);
    try {
      await api.delete(`/routers/${routerAEliminar.id}`);
      setRouterAEliminar(null);
      setMsg({ type: 'success', text: `Router "${routerAEliminar.nombre}" eliminado correctamente.` });
      cargarRouters();
    } catch (e) {
      setRouterAEliminar(null);
      setMsg({
        type: 'error',
        text: e.response?.data?.detail || 'Error al eliminar el router.',
      });
    } finally {
      setEliminandoRouter(false);
    }
  };

  const estadoBadge = (r) => {
    const e = estados[r.id];
    if (!e) return <span className="text-xs font-medium text-ink-500">Sin verificar</span>;
    if (e.estado === 'conectado') {
      return (
        <span className="text-xs font-semibold text-emerald-700">
          Conectado
        </span>
      );
    }
    return (
      <span className="text-xs font-semibold text-red-700">
        Sin conexión
      </span>
    );
  };

  const headerActions =
    tabActiva === 'routers' ? (
      <>
        <ActionButton variant="secondary" icon={RefreshCw} onClick={pingTodos}>
          Verificar Conexión en Todos
        </ActionButton>
        <ActionButton variant="primary" icon={Plus} onClick={() => setModalForm('nuevo')}>
          Nuevo Router
        </ActionButton>
      </>
    ) : tabActiva === 'antenas' ? (
      <ActionButton variant="primary" icon={Plus} onClick={() => setModalAntena('nueva')}>
        Nueva Antena
      </ActionButton>
    ) : null;

  const titleActual =
    tabActiva === 'routers'
      ? 'Routers MikroTik'
      : tabActiva === 'antenas'
        ? 'Antenas Principales'
        : 'Diagnóstico de IPs';

  const iconActual =
    tabActiva === 'routers' ? Router : tabActiva === 'antenas' ? Radio : Activity;

  const tabsDisponibles = [
    { id: 'routers', label: 'Routers MikroTik', icon: Router },
    { id: 'antenas', label: 'Antenas Principales', icon: Radio },
    ...(esAdmin ? [{ id: 'diagnostico_ips', label: 'Diagnóstico de IPs', icon: Activity }] : []),
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title={titleActual}
        icon={iconActual}
        actions={headerActions}
      />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={setTabActiva}
        tabs={tabsDisponibles}
      />

      {tabActiva === 'routers' && (
        <div className="space-y-6">
          <div className="card overflow-hidden">
        {cargando ? (
          <div role="status" aria-label="Cargando catálogo de routers" className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-6 py-3.5">Router / Nodo</th>
                  <th scope="col" className="px-6 py-3.5">Dirección IP</th>
                  <th scope="col" className="px-6 py-3.5">Control / Corte</th>
                  <th scope="col" className="px-6 py-3.5">Modelo Hardware</th>
                  <th scope="col" className="px-6 py-3.5">Ubicación</th>
                  <th scope="col" className="px-6 py-3.5">Estado API</th>
                  <th scope="col" className="px-6 py-3.5 text-center">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                <SkeletonTableRows
                  rows={4}
                  columns={[
                    { type: 'title-sub', tdClass: 'px-6 py-3.5' },
                    { type: 'mono', tdClass: 'px-6 py-3.5' },
                    { type: 'title-sub', tdClass: 'px-6 py-3.5' },
                    { type: 'text', width: 'w-28', tdClass: 'px-6 py-3.5' },
                    { type: 'text', width: 'w-32', tdClass: 'px-6 py-3.5' },
                    { type: 'badge', tdClass: 'px-6 py-3.5' },
                    { type: 'actions-3', align: 'center', tdClass: 'px-6 py-3.5' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        ) : routers.length === 0 ? (
          <EmptyState
            icon={Router}
            title="No hay routers registrados"
            description="Agrega tu primer router MikroTik."
            action={
              <button onClick={() => setModalForm('nuevo')} className="btn btn-primary text-xs">
                <Plus className="h-3.5 w-3.5" />
                Registrar Router
              </button>
            }
          />
        ) : (
          <>
            {/* Vista móvil de routers */}
            <div className="md:hidden divide-y divide-ink-100">
              {routers.map((r) => {
                const e = estados[r.id];
                return (
                  <div
                    key={r.id}
                    className={`p-4 space-y-2.5 text-xs ${!r.activo ? 'opacity-50' : ''}`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-semibold text-sm text-ink-900 truncate">{r.nombre}</p>
                        <p className="font-mono text-[11px] text-ink-600 tabular mt-0.5">{r.host}</p>
                      </div>
                      <div className="shrink-0 text-right">{estadoBadge(r)}</div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-600">
                      <span>
                        {etiquetaModoControl(r.modo_control, true)} ·{' '}
                        {r.modo_corte === 'pppoe_disable'
                          ? 'Corte PPPoE'
                          : `Corte: ${r.lista_morosos || 'morosos'}`}
                      </span>
                      {r.modelo_hardware && (
                        <span className="font-mono text-ink-700">{r.modelo_hardware}</span>
                      )}
                    </div>

                    {e?.estado === 'conectado' && e.recursos && (
                      <div className="flex items-center gap-2 text-[11px] text-ink-500 font-mono tabular">
                        <span>CPU: <strong className="text-ink-800">{e.recursos.cpu_load}</strong></span>
                        <span>·</span>
                        <span>RAM libre: <strong className="text-ink-800">{e.recursos.free_memory_mb}MB</strong></span>
                      </div>
                    )}
                    {e?.estado === 'sin_conexion' && e.error && (
                      <p className="text-[11px] text-red-600 truncate">{e.error}</p>
                    )}

                    <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-100">
                      <span className="text-[11px] text-ink-500 truncate">
                        {r.ubicacion || 'Sin ubicación'}
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => pingRouter(r)}
                          disabled={pingLoading[r.id]}
                          title="Verificar conexión ahora"
                          className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:text-emerald-700 cursor-pointer"
                        >
                          <RefreshCw
                            className={`h-4 w-4 ${pingLoading[r.id] ? 'animate-spin text-emerald-600' : ''}`}
                          />
                        </button>
                        {esAdmin && (
                          <button
                            type="button"
                            onClick={() => respaldarRouterAhora(r)}
                            disabled={respaldandoId === r.id}
                            title="Respaldar configuración ahora"
                            className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:text-brand-700 cursor-pointer"
                          >
                            {respaldandoId === r.id ? (
                              <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
                            ) : (
                              <HardDrive className="h-4 w-4" />
                            )}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setModalForm(r)}
                          title="Editar configuración"
                          className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:text-brand-700 cursor-pointer"
                        >
                          <Edit className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => desactivarRouter(r)}
                          title="Eliminar router"
                          className="grid h-8 w-8 place-items-center rounded-lg border border-red-200 bg-white text-red-600 hover:bg-red-50 cursor-pointer"
                        >
                          <PowerOff className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-6 py-3.5">Router / Nodo</th>
                  <th scope="col" className="px-6 py-3.5">Dirección IP</th>
                  <th scope="col" className="px-6 py-3.5">Control / Corte</th>
                  <th scope="col" className="px-6 py-3.5">Modelo Hardware</th>
                  <th scope="col" className="px-6 py-3.5">Ubicación</th>
                  <th scope="col" className="px-6 py-3.5">Estado API</th>
                  <th scope="col" className="px-6 py-3.5 text-center">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {routers.map((r) => {
                  const e = estados[r.id];
                  return (
                    <tr
                      key={r.id}
                      className={`transition-colors hover:bg-ink-50/80 ${!r.activo ? 'opacity-50' : ''}`}
                    >
                      <td className="px-6 py-3.5">
                        <div className="font-semibold text-ink-900">{r.nombre}</div>
                        {r.descripcion && (
                          <div className="text-[11px] text-ink-500">{r.descripcion}</div>
                        )}
                      </td>
                      <td className="px-6 py-3.5">
                        <span className="font-mono text-ink-700 tabular">
                          {r.host}
                        </span>
                      </td>
                      <td className="px-6 py-3.5">
                        <div className="font-medium text-ink-900">
                          {etiquetaModoControl(r.modo_control, true)}
                        </div>
                        <div className="text-[11px] text-ink-500 flex items-center gap-1.5">
                          <span>
                            {r.modo_corte === 'pppoe_disable'
                              ? 'Corte: Deshabilitar PPPoE'
                              : `Corte: ${r.lista_morosos || 'morosos'}`}
                          </span>
                          {r.amarre_arp && (
                            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-ink-100 text-ink-700 border border-ink-200">
                              ARP
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-6 py-3.5 text-ink-600 font-medium">
                        {r.modelo_hardware || '—'}
                      </td>
                      <td className="px-6 py-3.5 text-ink-600 font-medium">
                        {r.ubicacion || '—'}
                      </td>
                      <td className="px-6 py-3.5">
                        <div className="flex flex-col gap-1">
                          {estadoBadge(r)}
                          {e?.estado === 'conectado' && e.recursos && (
                            <div className="flex items-center gap-2 text-[10px] text-ink-500">
                              <span>CPU: <strong>{e.recursos.cpu_load}</strong></span>
                              <span>·</span>
                              <span>RAM: <strong>{e.recursos.free_memory_mb}MB</strong></span>
                            </div>
                          )}
                          {e?.estado === 'sin_conexion' && (
                            <span className="text-[10px] text-red-500 font-medium truncate max-w-[180px]">
                              {e.error}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-6 py-3.5 text-center">
                        <div className="flex items-center justify-center gap-1">
                          <button
                            onClick={() => pingRouter(r)}
                            disabled={pingLoading[r.id]}
                            title="Verificar conexión ahora"
                            className="rounded-lg p-2 text-ink-500 hover:bg-emerald-50 hover:text-emerald-700 transition-colors cursor-pointer"
                          >
                            <RefreshCw
                              className={`h-4 w-4 ${pingLoading[r.id] ? 'animate-spin text-emerald-600' : ''}`}
                            />
                          </button>
                          {esAdmin && (
                            <button
                              onClick={() => respaldarRouterAhora(r)}
                              disabled={respaldandoId === r.id}
                              title="Respaldar configuración ahora"
                              className="rounded-lg p-2 text-ink-500 hover:bg-brand-50 hover:text-brand-700 transition-colors cursor-pointer"
                            >
                              {respaldandoId === r.id ? (
                                <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
                              ) : (
                                <HardDrive className="h-4 w-4" />
                              )}
                            </button>
                          )}
                          <button
                            onClick={() => setModalForm(r)}
                            title="Editar configuración"
                            className="rounded-lg p-2 text-ink-500 hover:bg-brand-50 hover:text-brand-700 transition-colors cursor-pointer"
                          >
                            <Edit className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => desactivarRouter(r)}
                            title="Eliminar router"
                            className="rounded-lg p-2 text-ink-500 hover:bg-red-50 hover:text-red-700 transition-colors cursor-pointer"
                          >
                            <PowerOff className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </>
        )}
      </div>

      {modalForm && (
        <ModalRouter
          router={modalForm === 'nuevo' ? null : modalForm}
          onClose={() => setModalForm(null)}
          onGuardado={() => {
            setModalForm(null);
            cargarRouters();
          }}
        />
      )}
    </div>
  )}

      {tabActiva === 'antenas' && (
        <TablaAntenas
          antenas={antenas}
          routers={routers}
          loading={loadingAntenas}
          onRecargar={cargarAntenas}
          modalAntena={modalAntena}
          setModalAntena={setModalAntena}
        />
      )}

      {tabActiva === 'diagnostico_ips' && esAdmin && (
        <TabDiagnosticoIps
          onNotificar={(type, _title, message) => {
            setMsg({ type, text: message });
            setTimeout(() => setMsg(null), 4000);
          }}
        />
      )}

      {msg && (
        <ToastNotification
          type={msg.type}
          message={msg.text}
          onClose={() => setMsg(null)}
        />
      )}

      <ConfirmModal
        open={Boolean(routerAEliminar)}
        title="Eliminar router"
        message={
          routerAEliminar
            ? `¿Eliminar el router "${routerAEliminar.nombre}"? Las antenas vinculadas quedarán sin router asignado.`
            : ''
        }
        confirmLabel="Eliminar"
        cancelLabel="Cancelar"
        tone="danger"
        loading={eliminandoRouter}
        onConfirm={confirmarEliminarRouter}
        onCancel={() => setRouterAEliminar(null)}
      />
    </div>
  );
}
