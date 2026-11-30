import React, { useState, useEffect, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import api from '../services/api';
import {
  Router,
  RefreshCw,
  Cpu,
  HardDrive,
  Activity,
  Server,
  ArrowDownUp,
  Sliders,
  Download,
  Search,
  Plus,
  X,
  Layers,
  Settings,
  ArrowLeft,
} from 'lucide-react';
import {
  PageHeader,
  StatCard,
  MetricGauge,
  Badge,
  ToastNotification,
  EmptyState,
  Skeleton,
  SkeletonCard,
  SkeletonTableRows,
} from '../components/ui';
import TabImportarWinbox from '../components/mikrotik/TabImportarWinbox';
import TabAddressLists from '../components/mikrotik/TabAddressLists';
import {
  ModalColaSimple,
  ModalAddressList,
} from '../components/mikrotik/ModalesMikrotik';
import { etiquetaModoControl, etiquetaModoCorte } from '../utils/modosRouter';

export default function MikroTikView({ embedded = false }) {
  const [routers, setRouters] = useState([]);
  const [routerSel, setRouterSel] = useState(null); // null = global .env
  const [tabActiva, setTabActiva] = useState('estado'); // 'estado' | 'queues' | 'arbol' | 'morosos' | 'importar'
  const [estado, setEstado] = useState(null);
  const [morosos, setMorosos] = useState([]);
  const [queues, setQueues] = useState([]);
  const [queueTree, setQueueTree] = useState([]);
  const [addressListsData, setAddressListsData] = useState({
    total_entradas: 0,
    listas: [],
    entradas: [],
  });
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [msg, setMsg] = useState(null);

  // Filtros de búsqueda
  const [busquedaQueues, setBusquedaQueues] = useState('');
  const [busquedaQueueTree, setBusquedaQueueTree] = useState('');
  const [busquedaMorosos, setBusquedaMorosos] = useState('');
  const [filtroListaFirewall, setFiltroListaFirewall] = useState('todas');
  const [autoScanKey, setAutoScanKey] = useState(0);

  // Modales
  const [modalQueueAbierto, setModalQueueAbierto] = useState(false);
  const [queueForm, setQueueForm] = useState({
    nombre: '',
    ip: '',
    bajada: 20,
    subida: 5,
  });

  const [modalSuspenderAbierto, setModalSuspenderAbierto] = useState(false);
  const [suspenderForm, setSuspenderForm] = useState({
    ip: '',
    lista: 'morosos',
    motivo: 'Suspensión manual administrativa',
  });

  const [copiadoIp, setCopiadoIp] = useState(null);

  const copiarAlPortapapeles = (ip) => {
    if (!ip) return;
    navigator.clipboard.writeText(ip);
    setCopiadoIp(ip);
    setTimeout(() => setCopiadoIp(null), 2000);
  };

  const cargarRouters = async () => {
    setLoading(true);
    try {
      const res = await api.get('/routers');
      const lista = res.data || [];
      setRouters(lista);
      if (lista.length > 0) {
        setRouterSel((prev) => (prev && lista.some((r) => r.id === prev) ? prev : lista[0].id));
      } else {
        setRouterSel(null);
        setEstado(null);
        setMorosos([]);
        setQueues([]);
        setQueueTree([]);
        setAddressListsData({ total_entradas: 0, listas: [], entradas: [] });
      }
    } catch {
      setRouters([]);
      setRouterSel(null);
    } finally {
      setLoading(false);
    }
  };

  const cargarDatos = async () => {
    if (!routerSel) {
      setEstado(null);
      setMorosos([]);
      setQueues([]);
      setQueueTree([]);
      setAddressListsData({ total_entradas: 0, listas: [], entradas: [] });
      return;
    }
    setLoading(true);
    try {
      const estadoUrl = `/routers/${routerSel}/estado`;
      const morososUrl = `/routers/${routerSel}/morosos`;
      const queuesUrl = `/mikrotik/queues?router_id=${routerSel}`;
      const arbolUrl = `/mikrotik/arbol-colas?router_id=${routerSel}`;
      const addrListsUrl = `/mikrotik/address-lists?router_id=${routerSel}`;

      const [resEstado, resMorosos, resQueues, resArbol, resAddrLists] = await Promise.allSettled([
        api.get(estadoUrl),
        api.get(morososUrl),
        api.get(queuesUrl),
        api.get(arbolUrl),
        api.get(addrListsUrl),
      ]);

      if (resEstado.status === 'fulfilled') setEstado(resEstado.value.data);
      else setEstado(null);

      if (resMorosos.status === 'fulfilled') setMorosos(resMorosos.value.data || []);
      else setMorosos([]);

      if (resQueues.status === 'fulfilled') setQueues(resQueues.value.data || []);
      else setQueues([]);

      if (resArbol.status === 'fulfilled') setQueueTree(resArbol.value.data || []);
      else setQueueTree([]);

      if (resAddrLists.status === 'fulfilled' && resAddrLists.value.data) {
        setAddressListsData(resAddrLists.value.data);
      } else {
        setAddressListsData({ total_entradas: 0, listas: [], entradas: [] });
      }
    } finally {
      setLoading(false);
    }
  };

  const cargarDatosRef = useRef(cargarDatos);
  useEffect(() => {
    cargarDatosRef.current = cargarDatos;
  });

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarRouters();
    });
    return () => {
      activo = false;
    };
  }, []);

  useEffect(() => {
    if (!routerSel) return;
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      setFiltroListaFirewall('todas');
      cargarDatosRef.current();
    });
    return () => {
      activo = false;
    };
  }, [routerSel]);

  const handleSuspenderSubmit = async (e) => {
    e.preventDefault();
    if (!suspenderForm.ip || !routerSel) return;
    const listaDestino = (suspenderForm.lista || 'morosos').trim();
    setActionLoading(true);
    try {
      const res = await api.post('/mikrotik/address-lists', {
        ip: suspenderForm.ip.trim(),
        lista: listaDestino,
        comentario: suspenderForm.motivo.trim() || 'Registro manual administrativo',
        router_id: routerSel,
      });
      setMsg({
        type: 'success',
        text: res.data.mensaje || `IP ${suspenderForm.ip} agregada a la lista '${listaDestino}'`,
      });
      setModalSuspenderAbierto(false);
      setSuspenderForm({ ip: '', lista: 'morosos', motivo: 'Suspensión manual administrativa' });
      cargarDatos();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'Error al registrar la IP en la Address List de MikroTik',
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleEliminarDeAddressList = async (entry) => {
    if (!entry || !routerSel) return;
    setActionLoading(true);
    try {
      const res = await api.post('/mikrotik/address-lists/eliminar', {
        entry_id: entry.id || null,
        ip: entry.address || entry.ip || null,
        lista: entry.list || entry.lista || 'morosos',
        router_id: routerSel,
      });
      setMsg({
        type: 'success',
        text:
          res.data.mensaje ||
          `Dirección ${entry.address || entry.ip} retirada de '${entry.list || 'morosos'}'`,
      });
      cargarDatos();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'Error al retirar la IP de la Address List en MikroTik',
      });
    } finally {
      setActionLoading(false);
    }
  };

  const handleGuardarQueue = async (e) => {
    e.preventDefault();
    if (!queueForm.ip || !queueForm.nombre || !routerSel) return;
    setActionLoading(true);
    try {
      const res = await api.post('/mikrotik/configurar-queue', {
        nombre_cliente: queueForm.nombre.trim(),
        ip_cliente: queueForm.ip.trim(),
        bajada_mbps: parseInt(queueForm.bajada) || 20,
        subida_mbps: parseInt(queueForm.subida) || 5,
        router_id: routerSel,
      });
      setMsg({
        type: 'success',
        text: `Cola simple configurada (${res.data.max_limit}) para la IP ${res.data.ip}`,
      });
      setModalQueueAbierto(false);
      cargarDatos();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'Error al configurar la cola simple en MikroTik',
      });
    } finally {
      setActionLoading(false);
    }
  };

  const routerActual = routers.find((r) => r.id === routerSel);
  const routerHost = routerActual ? routerActual.host : '—';
  const estaConectado = estado?.estado === 'conectado' || Boolean(estado?.recursos?.uptime);

  const cpuPercent = parseFloat(estado?.recursos?.cpu_load) || 0;
  const freeMemoryMb = estado?.recursos?.free_memory_mb || 0;
  const totalMemoryMb = estado?.recursos?.total_memory_mb || (freeMemoryMb ? freeMemoryMb * 2 : 128);
  const ramPercent = Math.max(0, Math.min(100, Math.round(((totalMemoryMb - freeMemoryMb) / totalMemoryMb) * 100)));

  // Detectar modos de control activos en el router actual
  const modosActivos = useMemo(() => {
    const modos = [];
    if (queues.length > 0) modos.push('Colas Simples');
    if (queueTree.length > 0) modos.push('Árbol de Colas');
    if ((addressListsData.listas || []).length > 0) modos.push('Address Lists');
    return modos.length > 0 ? modos.join(' + ') : 'Sin reglas configuradas';
  }, [queues.length, queueTree.length, addressListsData.listas]);

  // Filtrado de colas simples
  const queuesFiltradas = queues.filter((q) => {
    if (!busquedaQueues) return true;
    const termino = busquedaQueues.toLowerCase();
    return (
      (q.name && q.name.toLowerCase().includes(termino)) ||
      (q.target && q.target.toLowerCase().includes(termino)) ||
      (q.comment && q.comment.toLowerCase().includes(termino))
    );
  });

  // Filtrado de Árbol de Colas (Queue Tree)
  const queueTreeFiltradas = queueTree.filter((qt) => {
    if (!busquedaQueueTree) return true;
    const termino = busquedaQueueTree.toLowerCase();
    return (
      (qt.name && qt.name.toLowerCase().includes(termino)) ||
      (qt.parent && qt.parent.toLowerCase().includes(termino)) ||
      (qt.packet_mark && qt.packet_mark.toLowerCase().includes(termino)) ||
      (qt.comment && qt.comment.toLowerCase().includes(termino))
    );
  });

  // Unificar entradas de Address Lists (o fallback a morosos)
  const entradasFirewall = useMemo(() => {
    if (addressListsData.entradas && addressListsData.entradas.length > 0) {
      return addressListsData.entradas;
    }
    return morosos.map((m) => ({
      id: m.id,
      list: m.lista || 'morosos',
      address: m.ip,
      comment: m.comentario,
      creado: m.creado,
      disabled: Boolean(m.disabled),
    }));
  }, [addressListsData.entradas, morosos]);

  const entradasFirewallFiltradas = useMemo(() => {
    return entradasFirewall.filter((e) => {
      if (filtroListaFirewall !== 'todas' && e.list !== filtroListaFirewall) {
        return false;
      }
      if (!busquedaMorosos) return true;
      const termino = busquedaMorosos.toLowerCase();
      return (
        (e.address && e.address.toLowerCase().includes(termino)) ||
        (e.list && e.list.toLowerCase().includes(termino)) ||
        (e.comment && e.comment.toLowerCase().includes(termino))
      );
    });
  }, [entradasFirewall, filtroListaFirewall, busquedaMorosos]);

  if (!loading && routers.length === 0) {
    return (
      <div className="space-y-5">
        {!embedded && (
          <PageHeader
            title="MikroTik"
            icon={Sliders}
            actions={
              <Link to="/routers" className="btn btn-primary text-xs">
                <Plus className="h-3.5 w-3.5" />
                <span>Registrar Router</span>
              </Link>
            }
          />
        )}
        <div className="card">
          <EmptyState
            icon={Router}
            title="No hay routers MikroTik registrados"
            description="Registra tu primer router para gestionarlo."
            action={
              <Link to="/routers" className="btn btn-primary text-xs">
                <Settings className="h-3.5 w-3.5" />
                <span>Ir a Routers y Antenas</span>
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Encabezado principal o barra compacta embebida */}
      {!embedded ? (
        <PageHeader
          title="MikroTik"
          icon={Sliders}
          actions={
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setTabActiva('importar');
                  setAutoScanKey((k) => k + 1);
                }}
                disabled={!routerSel}
                className="btn btn-secondary text-xs cursor-pointer"
                title="Importar clientes y colas desde WinBox / RouterOS"
              >
                <Download className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Importar desde WinBox</span>
              </button>
              <Link
                to="/routers"
                className="btn btn-secondary text-xs"
                title="Administrar routers físicos y antenas"
              >
                <Settings className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Administrar Routers</span>
              </Link>
              <button
                onClick={cargarDatos}
                disabled={loading || !routerSel}
                className="btn btn-secondary text-xs"
                title="Refrescar datos en vivo"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                <span>Refrescar</span>
              </button>
            </div>
          }
        />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink-900">Control MikroTik y Colas</h2>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setTabActiva('importar');
                setAutoScanKey((k) => k + 1);
              }}
              disabled={!routerSel}
              className="btn btn-secondary text-xs cursor-pointer"
              title="Importar clientes y colas desde WinBox / RouterOS"
            >
              <Download className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Importar desde WinBox</span>
            </button>
            <button
              onClick={cargarDatos}
              disabled={loading || !routerSel}
              className="btn btn-secondary text-xs cursor-pointer"
              title="Refrescar datos en vivo"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refrescar</span>
            </button>
          </div>
        </div>
      )}

      {/* Alerta de notificación si existe */}
      {msg && (
        <ToastNotification
          type={msg.type}
          message={msg.text}
          onClose={() => setMsg(null)}
        />
      )}

      {/* Barra de Selección de Routers (Multi-Router) */}
      <div className="card p-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
          <div className="flex items-center gap-2 text-xs font-medium text-ink-500">
            <Server className="h-4 w-4 text-ink-500 shrink-0" />
            <span className="shrink-0">Equipo en operación:</span>
          </div>

          <div className="flex items-center gap-1.5 overflow-x-auto rounded-lg bg-ink-100 p-1 sm:pb-0">
            {loading && routers.length === 0 ? (
              <>
                <Skeleton className="h-7 w-44 rounded-md" />
                <Skeleton className="h-7 w-36 rounded-md" />
              </>
            ) : (
              routers.map((r) => (
                <button
                  key={r.id}
                  onClick={() => {
                    setRouterSel(r.id);
                    setTabActiva('estado');
                  }}
                  className={`flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors shrink-0 cursor-pointer ${
                    routerSel === r.id
                      ? 'bg-white text-ink-900 shadow-xs font-semibold'
                      : 'text-ink-500 hover:text-ink-800'
                  }`}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${
                      routerSel === r.id && estaConectado
                        ? 'bg-emerald-400'
                        : routerSel === r.id
                        ? 'bg-red-400'
                        : 'bg-ink-400'
                    }`}
                  />
                  <span>{r.nombre}</span>
                  <span className="font-mono text-[11px] opacity-70 tabular-nums">
                    ({r.host})
                  </span>
                </button>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Barra de retorno cuando se abre una sección desde el Resumen Operativo */}
      {tabActiva !== 'estado' && (
        <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-ink-200 pb-3">
          <button
            type="button"
            onClick={() => setTabActiva('estado')}
            className="btn btn-secondary text-xs cursor-pointer"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Volver al Estado del Router</span>
          </button>

          <span className="text-xs font-semibold text-ink-700">
            {tabActiva === 'queues' && 'Colas Simples (/queue/simple)'}
            {tabActiva === 'arbol' && 'Árbol de Colas (/queue/tree)'}
            {tabActiva === 'morosos' && 'Address Lists y Cortes (/ip/firewall/address-list)'}
            {tabActiva === 'importar' && 'Importación desde WinBox'}
          </span>
        </div>
      )}

      {tabActiva === 'estado' && (
        <div className="space-y-5 animate-fade-in">
          {loading && !estado ? (
            <div role="status" aria-label="Consultando estado de MikroTik" className="space-y-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <SkeletonCard />
                <div className="card p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <Skeleton className="h-3.5 w-24" />
                    <Skeleton className="h-4 w-4 rounded" />
                  </div>
                  <Skeleton className="h-7 w-16" />
                  <Skeleton className="h-2 w-full rounded-full" />
                </div>
                <div className="card p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <Skeleton className="h-3.5 w-24" />
                    <Skeleton className="h-4 w-4 rounded" />
                  </div>
                  <Skeleton className="h-7 w-24" />
                  <Skeleton className="h-2 w-full rounded-full" />
                </div>
                <SkeletonCard />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="card p-5 space-y-4">
                  <div className="flex items-center justify-between border-b border-ink-100 pb-3">
                    <Skeleton className="h-4 w-44" />
                    <Skeleton className="h-5 w-28 rounded-md" />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {Array.from({ length: 4 }).map((_, idx) => (
                      <div key={idx} className="p-3 rounded-lg bg-ink-50/70 border border-ink-100 space-y-1.5">
                        <Skeleton className="h-2.5 w-24" />
                        <Skeleton className="h-4 w-28" />
                      </div>
                    ))}
                    <div className="sm:col-span-2 p-3 rounded-lg bg-ink-50/70 border border-ink-100 flex items-center justify-between gap-2">
                      <div className="space-y-1.5">
                        <Skeleton className="h-2.5 w-44" />
                        <Skeleton className="h-4 w-36" />
                      </div>
                      <Skeleton className="h-7 w-28 rounded-lg" />
                    </div>
                  </div>
                </div>

                <div className="card p-5 space-y-4">
                  <div className="flex items-center justify-between border-b border-ink-100 pb-3">
                    <Skeleton className="h-4 w-48" />
                    <Skeleton className="h-3 w-36" />
                  </div>
                  <div className="space-y-2.5">
                    {Array.from({ length: 3 }).map((_, idx) => (
                      <div key={idx} className="flex items-center justify-between p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                        <div className="space-y-1.5">
                          <Skeleton className="h-3.5 w-48" />
                          <Skeleton className="h-2.5 w-40" />
                        </div>
                        <div className="flex items-center gap-2">
                          <Skeleton className="h-5 w-8" />
                          <Skeleton className="h-7 w-16 rounded-lg" />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Equipo / Modelo"
              value={estado?.recursos?.board_name || (loading ? 'Consultando…' : '—')}
              hint={estado?.recursos?.architecture || 'Arquitectura de hardware'}
              icon={Server}
              tone={estaConectado ? 'brand' : 'ink'}
            />

            <div className="card p-5">
              <MetricGauge
                label="Carga de CPU"
                value={estado?.recursos?.cpu_load ?? (loading ? '…' : '—')}
                percent={cpuPercent}
                icon={Cpu}
              />
            </div>

            <div className="card p-5">
              <MetricGauge
                label="Memoria RAM"
                value={
                  estado?.recursos
                    ? `${freeMemoryMb} MB libre`
                    : loading
                    ? '…'
                    : '—'
                }
                percent={ramPercent}
                icon={HardDrive}
              />
            </div>

            <StatCard
              label="Tiempo Activo (Uptime)"
              value={
                loading
                  ? 'Verificando…'
                  : estaConectado
                  ? estado?.recursos?.uptime || 'En línea'
                  : 'Sin conexión'
              }
              hint={estaConectado ? 'Conexión API activa' : 'Verifique IP, puerto 8728 y credenciales'}
              icon={Activity}
              tone={estaConectado ? 'ok' : 'bad'}
              dot={estaConectado ? 'bg-emerald-500' : 'bg-red-500'}
            />
          </div>

          {/* Tarjetas de detalle técnico del router */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {/* Parámetros de conexión */}
            <div className="card p-5 space-y-4">
              <div className="flex items-center justify-between border-b border-ink-100 pb-3">
                <div className="flex items-center gap-2">
                  <Router className="h-4 w-4 text-ink-500" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-900">
                    Parámetros de RouterOS
                  </h3>
                </div>
                <Badge tone={estaConectado ? 'ok' : 'bad'}>
                  {estaConectado ? 'Conectado por API' : 'Desconectado'}
                </Badge>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <span className="text-[11px] text-ink-500 block">Dirección IP Host</span>
                  <span className="font-mono font-semibold text-ink-900 tabular-nums">
                    {routerHost}
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <span className="text-[11px] text-ink-500 block">Puerto API RouterOS</span>
                  <span className="font-mono font-semibold text-ink-900 tabular-nums">
                    {routerActual ? routerActual.puerto : 8728}
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <span className="text-[11px] text-ink-500 block">Versión RouterOS</span>
                  <span className="font-mono font-semibold text-ink-900">
                    {estado?.recursos?.version || '—'}
                  </span>
                </div>
                <div className="p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <span className="text-[11px] text-ink-500 block">Reglas Detectadas en MikroTik</span>
                  <span className="font-semibold text-ink-900">
                    {modosActivos}
                  </span>
                </div>
                {routerActual && (
                  <div className="sm:col-span-2 p-3 rounded-lg bg-ink-50/70 border border-ink-100 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="text-[11px] text-ink-500 block">
                        Perfil TSEE Configurado para este Router
                      </span>
                      <span className="font-semibold text-ink-900">
                        {etiquetaModoControl(routerActual.modo_control)}
                      </span>
                      <span className="text-[11px] text-ink-500 block mt-0.5">
                        Corte: {etiquetaModoCorte(routerActual.modo_corte, true)}
                        {routerActual.modo_corte !== 'pppoe_disable'
                          ? ` (${routerActual.lista_morosos || 'morosos'})`
                          : ''}
                        {routerActual.amarre_arp ? ' · Amarre ARP activo' : ''}
                      </span>
                    </div>
                    <Link to="/routers" className="btn btn-secondary py-1 px-2.5 text-[11px]">
                      Cambiar en Routers
                    </Link>
                  </div>
                )}
              </div>
            </div>

            {/* Resumen operativo dinámico del nodo */}
            <div className="card p-5 space-y-4">
              <div className="flex items-center justify-between border-b border-ink-100 pb-3">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-ink-500" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-900">
                    Resumen Operativo del Equipo
                  </h3>
                </div>
                <span className="text-[11px] text-ink-500">Lectura dinámica de RouterOS</span>
              </div>

              <div className="space-y-2.5">
                <div className="flex items-center justify-between p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <div>
                    <p className="text-xs font-semibold text-ink-900">Colas Simples (/queue/simple)</p>
                    <p className="text-[11px] text-ink-500">Control por IP o destino individual</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-ink-900 tabular-nums">
                      {queues.length}
                    </span>
                    <button
                      onClick={() => setTabActiva('queues')}
                      className="btn btn-ghost px-2 py-1 text-[11px]"
                    >
                      Ver colas
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <div>
                    <p className="text-xs font-semibold text-ink-900">Árbol de Colas (/queue/tree)</p>
                    <p className="text-[11px] text-ink-500">Reglas PCQ, Mangle y jerarquía de tráfico</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-ink-900 tabular-nums">
                      {queueTree.length}
                    </span>
                    <button
                      onClick={() => setTabActiva('arbol')}
                      className="btn btn-ghost px-2 py-1 text-[11px]"
                    >
                      Ver árbol
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between p-3 rounded-lg bg-ink-50/70 border border-ink-100">
                  <div>
                    <p className="text-xs font-semibold text-ink-900">Address Lists (/ip/firewall/address-list)</p>
                    <p className="text-[11px] text-ink-500">
                      {(addressListsData.listas || []).length > 0
                        ? `Listas: ${(addressListsData.listas || []).map((l) => l.nombre).join(', ')}`
                        : 'Listas de firewall y cortes por morosidad'}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={`font-mono text-sm font-semibold tabular-nums ${
                        morosos.length > 0 ? 'text-red-700' : 'text-ink-900'
                      }`}
                    >
                      {entradasFirewall.length}
                    </span>
                    <button
                      onClick={() => setTabActiva('morosos')}
                      className="btn btn-ghost px-2 py-1 text-[11px]"
                    >
                      Ver listas
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
            </>
          )}
        </div>
      )}

      {tabActiva === 'queues' && (
        <div className="space-y-4 animate-fade-in">
          <div className="card p-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="relative flex-1 max-w-md">
                <input
                  type="text"
                  value={busquedaQueues}
                  onChange={(e) => setBusquedaQueues(e.target.value)}
                  placeholder="Buscar cola simple por nombre, IP target o comentario..."
                  className="input pl-9 text-xs"
                />
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-500" />
                {busquedaQueues && (
                  <button
                    onClick={() => setBusquedaQueues('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-500 hover:text-ink-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    setQueueForm({ nombre: '', ip: '', bajada: 20, subida: 5 });
                    setModalQueueAbierto(true);
                  }}
                  className="btn btn-primary text-xs"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Nueva Cola Simple</span>
                </button>
              </div>
            </div>
          </div>

          {/* Tabla de colas */}
          <div className="card overflow-hidden">
            {loading && queues.length === 0 ? (
              <div role="status" aria-label="Cargando colas simples" className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                      <th scope="col" className="px-4 py-3">Nombre Identificador</th>
                      <th scope="col" className="px-4 py-3">Target IP</th>
                      <th scope="col" className="px-4 py-3">Límite (Subida / Bajada)</th>
                      <th scope="col" className="px-4 py-3">Comentario / Plan</th>
                      <th scope="col" className="px-4 py-3">Bytes</th>
                      <th scope="col" className="px-4 py-3 text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    <SkeletonTableRows
                      rows={6}
                      columns={[
                        { type: 'text', width: 'w-40', tdClass: 'px-4 py-3' },
                        { type: 'mono', tdClass: 'px-4 py-3' },
                        { type: 'mono-sm', tdClass: 'px-4 py-3' },
                        { type: 'text', width: 'w-36', tdClass: 'px-4 py-3' },
                        { type: 'mono', tdClass: 'px-4 py-3' },
                        { type: 'actions-2', align: 'right', tdClass: 'px-4 py-3' },
                      ]}
                    />
                  </tbody>
                </table>
              </div>
            ) : queuesFiltradas.length === 0 ? (
              <EmptyState
                icon={ArrowDownUp}
                title={
                  queues.length === 0
                    ? 'Este router no tiene Colas Simples (/queue/simple)'
                    : 'Sin resultados de búsqueda'
                }
                description={
                  queues.length === 0
                    ? 'Puedes consultar Árbol de Colas o crear una cola simple manualmente.'
                    : 'Prueba buscando con otra IP o nombre de cliente.'
                }
                action={
                  queues.length === 0 ? (
                    <button
                      onClick={() => setModalQueueAbierto(true)}
                      className="btn btn-primary text-xs"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      <span>Crear Cola Simple</span>
                    </button>
                  ) : null
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                      <th scope="col" className="px-4 py-3">Nombre Identificador</th>
                      <th scope="col" className="px-4 py-3">Target IP</th>
                      <th scope="col" className="px-4 py-3">Límite (Subida / Bajada)</th>
                      <th scope="col" className="px-4 py-3">Comentario / Plan</th>
                      <th scope="col" className="px-4 py-3">Bytes</th>
                      <th scope="col" className="px-4 py-3 text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    {queuesFiltradas.map((q) => {
                      const ipLimpia = q.target?.replace('/32', '');
                      return (
                        <tr key={q.id || q.name} className="hover:bg-ink-50/70 transition-colors">
                          <td className="px-4 py-3 font-semibold text-ink-900 max-w-[220px] truncate" title={q.name}>
                            {q.name}
                          </td>
                          <td className="px-4 py-3">
                            <span className="font-mono text-ink-800 tabular-nums">
                              {q.target}
                            </span>
                          </td>
                          <td className="px-4 py-3 font-mono font-semibold text-ink-800">
                            {q.max_limit || '—'}
                          </td>
                          <td className="px-4 py-3 text-ink-500 text-[11px] max-w-[200px] truncate" title={q.comment}>
                            {q.comment || '—'}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px] text-ink-500 tabular-nums">
                            {q.bytes || '—'}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                onClick={() => {
                                  const partes = (q.max_limit || '5M/20M').split('/');
                                  const subida = parseInt(partes[0]) || 5;
                                  const bajada = parseInt(partes[1]) || 20;
                                  setQueueForm({
                                    nombre: q.name,
                                    ip: ipLimpia,
                                    bajada,
                                    subida,
                                  });
                                  setModalQueueAbierto(true);
                                }}
                                className="btn btn-ghost px-2 py-1 text-[11px]"
                                title="Editar límite de velocidad"
                              >
                                Editar
                              </button>
                              <button
                                onClick={() => {
                                  setSuspenderForm({
                                    ip: ipLimpia,
                                    lista: 'morosos',
                                    motivo: `Suspensión manual: ${q.name}`,
                                  });
                                  setModalSuspenderAbierto(true);
                                }}
                                className="btn btn-ghost px-2 py-1 text-[11px] text-red-600 hover:text-red-700 hover:bg-red-50"
                                title="Suspender IP en firewall"
                              >
                                Suspender
                              </button>
                            </div>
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

      {tabActiva === 'arbol' && (
        <div className="space-y-4 animate-fade-in">
          <div className="card p-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="relative flex-1 max-w-md">
                <input
                  type="text"
                  value={busquedaQueueTree}
                  onChange={(e) => setBusquedaQueueTree(e.target.value)}
                  placeholder="Buscar por nombre de cola, parent o packet-mark..."
                  className="input pl-9 text-xs"
                />
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-500" />
                {busquedaQueueTree && (
                  <button
                    onClick={() => setBusquedaQueueTree('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-500 hover:text-ink-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              <div className="text-xs text-ink-500">
                Lectura directa de <code className="font-mono text-ink-800">/queue/tree</code>
              </div>
            </div>
          </div>

          <div className="card overflow-hidden">
            {loading && queueTree.length === 0 ? (
              <div role="status" aria-label="Cargando árbol de colas" className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                      <th scope="col" className="px-4 py-3">Nombre de Regla</th>
                      <th scope="col" className="px-4 py-3">Padre (Parent)</th>
                      <th scope="col" className="px-4 py-3">Packet Mark</th>
                      <th scope="col" className="px-4 py-3">Tipo (Queue)</th>
                      <th scope="col" className="px-4 py-3">Limit-At / Max-Limit</th>
                      <th scope="col" className="px-4 py-3">Prioridad</th>
                      <th scope="col" className="px-4 py-3">Bytes</th>
                      <th scope="col" className="px-4 py-3 text-right">Estado</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    <SkeletonTableRows
                      rows={6}
                      columns={[
                        { type: 'title-sub', tdClass: 'px-4 py-3' },
                        { type: 'mono', tdClass: 'px-4 py-3' },
                        { type: 'mono', tdClass: 'px-4 py-3' },
                        { type: 'mono-sm', tdClass: 'px-4 py-3' },
                        { type: 'mono', tdClass: 'px-4 py-3' },
                        { type: 'mono-sm', tdClass: 'px-4 py-3' },
                        { type: 'mono', tdClass: 'px-4 py-3' },
                        { type: 'price-right', align: 'right', tdClass: 'px-4 py-3' },
                      ]}
                    />
                  </tbody>
                </table>
              </div>
            ) : queueTreeFiltradas.length === 0 ? (
              <EmptyState
                icon={Layers}
                title={
                  queueTree.length === 0
                    ? 'Este router no tiene reglas en Árbol de Colas (/queue/tree)'
                    : 'Sin resultados de búsqueda'
                }
                description={
                  queueTree.length === 0
                    ? 'Este router no tiene reglas en /queue/tree.'
                    : 'No se encontraron reglas que coincidan con la búsqueda.'
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                      <th scope="col" className="px-4 py-3">Nombre de Regla</th>
                      <th scope="col" className="px-4 py-3">Padre (Parent)</th>
                      <th scope="col" className="px-4 py-3">Packet Mark</th>
                      <th scope="col" className="px-4 py-3">Tipo (Queue)</th>
                      <th scope="col" className="px-4 py-3">Limit-At / Max-Limit</th>
                      <th scope="col" className="px-4 py-3">Prioridad</th>
                      <th scope="col" className="px-4 py-3">Bytes</th>
                      <th scope="col" className="px-4 py-3 text-right">Estado</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    {queueTreeFiltradas.map((qt) => (
                      <tr key={qt.id || qt.name} className="hover:bg-ink-50/70 transition-colors">
                        <td className="px-4 py-3 font-semibold text-ink-900">
                          {qt.name}
                          {qt.comment && (
                            <p className="text-[11px] font-normal text-ink-500 truncate max-w-[220px]">
                              {qt.comment}
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-3 font-mono text-ink-700">
                          {qt.parent || 'global'}
                        </td>
                        <td className="px-4 py-3 font-mono text-ink-700">
                          {qt.packet_mark || '—'}
                        </td>
                        <td className="px-4 py-3 font-mono text-ink-600">
                          {qt.queue || 'default'}
                        </td>
                        <td className="px-4 py-3 font-mono font-semibold text-ink-800 tabular-nums">
                          {qt.limit_at ? `${qt.limit_at} / ` : ''}
                          {qt.max_limit || 'Ilimitado'}
                        </td>
                        <td className="px-4 py-3 font-mono text-ink-600 tabular-nums">
                          {qt.priority || '8'}
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-ink-500 tabular-nums">
                          {qt.bytes || '—'}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <span
                            className={`text-xs font-semibold ${
                              qt.disabled ? 'text-ink-400' : 'text-emerald-700'
                            }`}
                          >
                            {qt.disabled ? 'Inactiva' : 'Activa'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {tabActiva === 'morosos' && (
        <TabAddressLists
          busquedaMorosos={busquedaMorosos}
          onBusquedaChange={setBusquedaMorosos}
          filtroListaFirewall={filtroListaFirewall}
          onFiltroListaChange={setFiltroListaFirewall}
          listas={addressListsData.listas || []}
          entradasFirewall={entradasFirewall}
          entradasFiltradas={entradasFirewallFiltradas}
          actionLoading={actionLoading}
          copiadoIp={copiadoIp}
          onCopiarIp={copiarAlPortapapeles}
          onAbrirModalAgregar={() => {
            setSuspenderForm({
              ip: '',
              lista: filtroListaFirewall !== 'todas' ? filtroListaFirewall : 'morosos',
              motivo: 'Suspensión manual administrativa',
            });
            setModalSuspenderAbierto(true);
          }}
          onEliminarEntrada={handleEliminarDeAddressList}
        />
      )}

      {tabActiva === 'importar' && (
        <TabImportarWinbox
          routerSel={routerSel}
          autoScanKey={autoScanKey}
          onMensaje={setMsg}
          onImportado={cargarDatos}
        />
      )}

      <ModalColaSimple
        open={modalQueueAbierto}
        onClose={() => setModalQueueAbierto(false)}
        queueForm={queueForm}
        setQueueForm={setQueueForm}
        onSubmit={handleGuardarQueue}
        actionLoading={actionLoading}
      />

      <ModalAddressList
        open={modalSuspenderAbierto}
        onClose={() => setModalSuspenderAbierto(false)}
        suspenderForm={suspenderForm}
        setSuspenderForm={setSuspenderForm}
        listas={addressListsData.listas || []}
        onSubmit={handleSuspenderSubmit}
        actionLoading={actionLoading}
      />
    </div>
  );
}
