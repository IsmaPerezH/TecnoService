// Listado y mapa de clientes de internet y compradores con filtros y acciones rápidas.
import React, { useState, useEffect, useCallback, useRef, Suspense, lazy } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../services/api';
import {
  Users,
  Plus,
  Wifi,
  Edit,
  Trash2,
  Map as MapIcon,
  List,
  Loader2,
  ShoppingBag,
  Eye,
  ChevronLeft,
  ChevronRight,
  Activity,
  Power,
} from 'lucide-react';
import ModalClienteForm from '../components/clientes/ModalClienteForm';
import ModalBajaCliente from '../components/clientes/ModalBajaCliente';
import {
  PageHeader,
  PageTabs,
  ActionButton,
  SearchInput,
  FilterPills,
  ToastNotification,
  ConfirmModal,
  SemaforoBadge,
  ClasificacionBadge,
  EmptyState,
  Badge,
  Th,
  Skeleton,
  SkeletonTableRows,
} from '../components/ui';

const MapaClientes = lazy(() => import('../components/clientes/MapaClientes'));

// Muestra el listado paginado, vista en mapa, altas, bajas y corte rápido.
export default function Clientes() {
  const FILAS_POR_PAGINA = 15;
  const navigate = useNavigate();
  const [clientes, setClientes] = useState([]);
  const [clientesMapa, setClientesMapa] = useState([]);
  const [totalClientes, setTotalClientes] = useState(0);
  const [totalPaginas, setTotalPaginas] = useState(1);
  const [cargandoClientes, setCargandoClientes] = useState(true);
  const [buscar, setBuscar] = useState('');
  const [buscarDebounced, setBuscarDebounced] = useState('');
  const [filtroSemaforo, setFiltroSemaforo] = useState('todos');
  const [tabPadron, setTabPadron] = useState('internet');
  const [vista, setVista] = useState('tabla');
  const [pagina, setPagina] = useState(1);
  const vistaRef = useRef(vista);
  useEffect(() => {
    vistaRef.current = vista;
  });
  const prevFiltrosRef = useRef({
    buscarDebounced: '',
    filtroSemaforo: 'todos',
    tabPadron: 'internet',
  });

  const [catalogos, setCatalogos] = useState({
    tipos_cliente: [],
    sectores: [],
    planes: [],
    siguiente_ip: '192.168.88.50',
  });

  const [modalAbierto, setModalAbierto] = useState(false);
  const [clienteAEditar, setClienteAEditar] = useState(null);
  const [errorForm, setErrorForm] = useState('');
  const [exitoMensaje, setExitoMensaje] = useState('');

  const [clienteABajar, setClienteABajar] = useState(null);

  // Carga los clientes con coordenadas para mostrarlos en el mapa.
  const cargarClientesMapa = useCallback(async () => {
    try {
      const res = await api.get('/clientes/mapa', {
        params: {
          solo_internet: tabPadron === 'internet',
          solo_compradores: tabPadron === 'compradores',
          ...(filtroSemaforo !== 'todos' ? { semaforo: filtroSemaforo } : {}),
          ...(buscarDebounced ? { buscar: buscarDebounced } : {}),
          limite: 5000,
        },
      });
      setClientesMapa(Array.isArray(res.data) ? res.data : []);
    } catch {
      setClientesMapa([]);
    }
  }, [tabPadron, filtroSemaforo, buscarDebounced]);

  // Consulta la página actual de clientes según pestaña, búsqueda y estado.
  const cargarClientes = useCallback(async () => {
    setCargandoClientes(true);
    try {
      const res = await api.get('/clientes/paginado', {
        params: {
          pagina,
          por_pagina: FILAS_POR_PAGINA,
          solo_internet: tabPadron === 'internet',
          solo_compradores: tabPadron === 'compradores',
          ...(filtroSemaforo !== 'todos' ? { semaforo: filtroSemaforo } : {}),
          ...(buscarDebounced ? { buscar: buscarDebounced } : {}),
        },
      });
      const data = res.data || {};
      setClientes(Array.isArray(data.items) ? data.items : []);
      setTotalClientes(Number(data.total || 0));
      setTotalPaginas(Math.max(1, Number(data.total_paginas || 1)));
    } catch {
      setClientes([]);
      setTotalClientes(0);
      setTotalPaginas(1);
    } finally {
      setCargandoClientes(false);
    }
    if (vistaRef.current === 'mapa') {
      cargarClientesMapa();
    }
  }, [pagina, tabPadron, filtroSemaforo, buscarDebounced, cargarClientesMapa]);

  const cargarCatalogos = async () => {
    try {
      const res = await api.get('/clientes/aux/catalogos');
      setCatalogos(res.data);
      return res.data;
    } catch {
      return null;
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarCatalogos();
    });
    return () => {
      activo = false;
    };
  }, []);

  const abrirModalNuevo = () => {
    setClienteAEditar(null);
    setModalAbierto(true);
  };

  const abrirModalEditar = async (c) => {
    let clienteCompleto = c;
    try {
      const resDetalle = await api.get(`/clientes/${c.id}`);
      if (resDetalle.data) clienteCompleto = resDetalle.data;
    } catch {
      // Fallback al objeto de la fila si falla la consulta individual
    }
    setClienteAEditar(clienteCompleto);
    setModalAbierto(true);
  };

  const clienteGuardado = (data, fueEdicion) => {
    setModalAbierto(false);
    setClienteAEditar(null);
    setExitoMensaje(
      fueEdicion
        ? `¡Cliente "${data?.nombre_completo || ''}" actualizado exitosamente!`
        : `¡Cliente "${data?.nombre_completo || ''}" registrado exitosamente!`
    );
    cargarClientes();
    cargarCatalogos();
    setTimeout(() => setExitoMensaje(''), 4000);
  };

  const bajaProcesada = (mensaje) => {
    setClienteABajar(null);
    setExitoMensaje(mensaje);
    cargarClientes();
    setTimeout(() => setExitoMensaje(''), 4000);
  };

  const clientesConGps = clientesMapa.filter(
    (c) => c.latitud != null && c.longitud != null
  );

  const esCompradorCliente = (c) =>
    c.tipo_cliente_id === 3 || c.tipo_cliente?.codigo === 'inter_compra';

  const abrirModalBaja = (c) => setClienteABajar(c);

  const indiceInicio = (pagina - 1) * FILAS_POR_PAGINA;
  const itemsPaginados = clientes;

  const [monitoreoTablaEnVivo, setMonitoreoTablaEnVivo] = useState(false);
  const [traficoLote, setTraficoLote] = useState({});
  const [procesandoCorteId, setProcesandoCorteId] = useState(null);
  const [clienteAConfirmarCorte, setClienteAConfirmarCorte] = useState(null);

  // Suspende o reactiva el servicio del cliente directamente en MikroTik.
  const toggleCorteServicioCliente = async (cliente) => {
    const estaSuspendido = cliente.estado === 'suspendido' || cliente.semaforo === 'rojo';
    const endpoint = estaSuspendido
      ? `/mikrotik/clientes/${cliente.id}/reactivar`
      : `/mikrotik/clientes/${cliente.id}/suspender`;

    setProcesandoCorteId(cliente.id);
    try {
      const res = await api.post(endpoint);
      setExitoMensaje(
        res.data?.mensaje ||
          (estaSuspendido
            ? `Servicio reactivado para ${cliente.nombre_completo}.`
            : `Servicio suspendido para ${cliente.nombre_completo}.`)
      );
      setClienteAConfirmarCorte(null);
      await cargarClientes();
      setTimeout(() => setExitoMensaje(''), 4000);
    } catch (err) {
      setClienteAConfirmarCorte(null);
      setErrorForm(
        err.response?.data?.detail ||
          err.response?.data?.mensaje ||
          'No se pudo ejecutar la acción en el router MikroTik.'
      );
    } finally {
      setProcesandoCorteId(null);
    }
  };

  const idsMonitoreoKey = itemsPaginados
    .filter((c) => !esCompradorCliente(c) && (c.ip_asignada || c.pppoe_usuario))
    .map((c) => c.id)
    .slice(0, 5)
    .join(',');

  useEffect(() => {
    if (!monitoreoTablaEnVivo || tabPadron !== 'internet' || !idsMonitoreoKey) {
      return;
    }

    const idsParaMonitorear = idsMonitoreoKey.split(',').map((id) => Number(id));
    let cancelado = false;
    let enCurso = false;

    const consultarTraficoLote = async () => {
      if (enCurso || document.hidden) return;
      enCurso = true;
      try {
        const res = await api.post('/mikrotik/trafico-lote', {
          cliente_ids: idsParaMonitorear,
        });
        if (!cancelado && res.data?.trafico) {
          setTraficoLote(res.data.trafico);
        }
      } catch {
        // Ignorar fallo transitorio
      } finally {
        enCurso = false;
      }
    };

    consultarTraficoLote();
    const intervalId = setInterval(consultarTraficoLote, 2500);

    return () => {
      cancelado = true;
      clearInterval(intervalId);
    };
  }, [monitoreoTablaEnVivo, tabPadron, pagina, idsMonitoreoKey]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setBuscarDebounced(buscar.trim());
    }, 250);
    return () => clearTimeout(timer);
  }, [buscar]);

  useEffect(() => {
    let activo = true;
    const prev = prevFiltrosRef.current;
    const filtrosCambiaron =
      prev.buscarDebounced !== buscarDebounced ||
      prev.filtroSemaforo !== filtroSemaforo ||
      prev.tabPadron !== tabPadron;
    if (filtrosCambiaron) {
      prevFiltrosRef.current = { buscarDebounced, filtroSemaforo, tabPadron };
      if (pagina !== 1) {
        queueMicrotask(() => {
          if (activo) setPagina(1);
        });
        return () => {
          activo = false;
        };
      }
    }
    queueMicrotask(() => {
      if (activo) cargarClientes();
    });
    return () => {
      activo = false;
    };
  }, [buscarDebounced, filtroSemaforo, tabPadron, pagina, cargarClientes]);

  useEffect(() => {
    if (vista !== 'mapa') return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarClientesMapa();
    });
    return () => {
      activo = false;
    };
  }, [vista, cargarClientesMapa]);

  return (
    <div className="space-y-6">
      {/* Notificaciones flotantes de operación */}
      {exitoMensaje && (
        <ToastNotification
          type="success"
          message={exitoMensaje}
          onClose={() => setExitoMensaje('')}
        />
      )}
      {errorForm && (
        <ToastNotification
          type="error"
          message={errorForm}
          onClose={() => setErrorForm('')}
        />
      )}

      {/* Encabezado */}
      <PageHeader
        title="Clientes"
        icon={Users}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <FilterPills
              value={vista}
              onChange={setVista}
              options={[
                { id: 'tabla', label: 'Tabla', icon: List },
                { id: 'mapa', label: 'Mapa GPS', icon: MapIcon },
              ]}
            />

            <ActionButton variant="primary" icon={Plus} onClick={abrirModalNuevo}>
              Nuevo Cliente
            </ActionButton>
          </div>
        }
      />

      {/* Pestañas Principales: Clientes de Internet y Compradores */}
      <PageTabs
        activeTab={tabPadron}
        onTabChange={setTabPadron}
        tabs={[
          { id: 'internet', label: 'Clientes de Internet', icon: Wifi },
          { id: 'compradores', label: 'Compradores', icon: ShoppingBag },
        ]}
      />

      {/* Barra de Filtros */}
      <div className="card flex flex-col gap-3 p-4 sm:flex-row items-center justify-between">
          <SearchInput
            value={buscar}
            onChange={setBuscar}
            placeholder="Buscar por nombre, teléfono o IP..."
            className="flex-1 w-full"
          />

          {tabPadron === 'internet' && (
            <FilterPills
              value={filtroSemaforo}
              onChange={setFiltroSemaforo}
              options={[
                { id: 'todos', label: 'Todos' },
                { id: 'verde', label: 'Al corriente', dot: 'bg-emerald-600' },
                { id: 'ambar', label: 'En gracia', dot: 'bg-amber-500' },
                { id: 'rojo', label: 'Suspendidos', dot: 'bg-red-600' },
              ]}
            />
          )}
        </div>

      {/* VISTA 1: TABLA Densa de Clientes */}
      {vista === 'tabla' && (
        <div className="card overflow-hidden">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between border-b border-ink-100 px-5 py-4 gap-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-ink-900">
                {tabPadron === 'compradores' ? 'Compradores' : 'Clientes de Internet'}
              </h2>
            </div>

            <div className="flex items-center gap-3">
              {tabPadron === 'internet' && (
                <button
                  type="button"
                  onClick={() => setMonitoreoTablaEnVivo((prev) => !prev)}
                  className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                    monitoreoTablaEnVivo
                      ? 'bg-brand-50 text-brand-700 border-brand-300'
                      : 'bg-white text-ink-600 border-ink-200 hover:bg-ink-50'
                  }`}
                  title="Monitorea el consumo de velocidad en tiempo real de los clientes mostrados en pantalla"
                >
                  <Activity className={`w-3.5 h-3.5 ${monitoreoTablaEnVivo ? 'text-brand-600' : 'text-ink-400'}`} />
                  <span>{monitoreoTablaEnVivo ? 'Tráfico en vivo' : 'Monitorear tráfico'}</span>
                </button>
              )}
              <span className="text-[11px] text-ink-500 tabular">
                Página {pagina} de {totalPaginas}
              </span>
            </div>
          </div>

          {cargandoClientes && itemsPaginados.length === 0 ? (
            <div role="status" aria-label="Cargando clientes">
              <div className="md:hidden divide-y divide-ink-100">
                {Array.from({ length: 6 }).map((_, idx) => (
                  <div key={idx} className="p-4 space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="space-y-1.5">
                        <div className="flex items-center gap-1.5">
                          <Skeleton className="h-4 w-36" />
                          {tabPadron !== 'compradores' && <Skeleton className="h-4 w-12 rounded" />}
                        </div>
                        <Skeleton className="h-3 w-24" />
                      </div>
                      <Skeleton className="h-5 w-20 rounded-md" />
                    </div>
                    {tabPadron !== 'compradores' && (
                      <div className="flex items-center justify-between gap-2 pt-0.5">
                        <Skeleton className="h-3 w-28" />
                        <Skeleton className="h-3.5 w-16" />
                      </div>
                    )}
                    <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-ink-100">
                      {tabPadron !== 'compradores' && <Skeleton className="h-8 w-8 rounded-lg" />}
                      <Skeleton className="h-8 w-8 rounded-lg" />
                      <span className="h-4 w-px bg-ink-200" aria-hidden="true" />
                      {tabPadron !== 'compradores' && <Skeleton className="h-8 w-8 rounded-lg" />}
                      <Skeleton className="h-8 w-8 rounded-lg" />
                    </div>
                  </div>
                ))}
              </div>

              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50">
                      <Th>{tabPadron === 'compradores' ? 'Comprador' : 'Cliente'}</Th>
                      {tabPadron === 'compradores' && <Th>Teléfono</Th>}
                      {tabPadron !== 'compradores' && <Th>IP Asignada</Th>}
                      {tabPadron !== 'compradores' && <Th>Consumo</Th>}
                      {tabPadron !== 'compradores' && <Th>Corte / Vencimiento</Th>}
                      {tabPadron !== 'compradores' && <Th>Tarifa</Th>}
                      <Th>{tabPadron === 'compradores' ? 'Tipo' : 'Estado'}</Th>
                      <Th align="right" className="w-28">
                        Acciones
                      </Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    <SkeletonTableRows
                      rows={8}
                      columns={
                        tabPadron === 'compradores'
                          ? [
                              { type: 'text', width: 'w-44', tdClass: 'px-5 py-3.5' },
                              { type: 'mono', tdClass: 'px-4 py-3.5' },
                              { type: 'badge', tdClass: 'px-4 py-3.5' },
                              { type: 'actions-2', align: 'right', tdClass: 'px-5 py-3.5' },
                            ]
                          : [
                              { type: 'title-badge', tdClass: 'px-5 py-3.5' },
                              { type: 'mono', tdClass: 'px-4 py-3.5' },
                              { type: 'mono-sm', tdClass: 'px-4 py-3.5' },
                              { type: 'text', width: 'w-24', tdClass: 'px-4 py-3.5' },
                              { type: 'mono-sm', tdClass: 'px-4 py-3.5' },
                              { type: 'badge', tdClass: 'px-4 py-3.5' },
                              { type: 'actions-4', align: 'right', tdClass: 'px-5 py-3.5' },
                            ]
                      }
                    />
                  </tbody>
                </table>
              </div>
            </div>
          ) : !cargandoClientes && totalClientes === 0 ? (
            <EmptyState
              icon={Users}
              title="No se encontraron clientes"
              description="Ajusta el término de búsqueda o el filtro semafórico."
              action={
                buscar || filtroSemaforo !== 'todos' ? (
                  <ActionButton
                    variant="secondary"
                    onClick={() => {
                      setBuscar('');
                      setFiltroSemaforo('todos');
                    }}
                  >
                    Limpiar filtros
                  </ActionButton>
                ) : (
                  <ActionButton variant="primary" icon={Plus} onClick={abrirModalNuevo}>
                    Nuevo Cliente
                  </ActionButton>
                )
              }
            />
          ) : (
            <div
              className={`transition-opacity duration-150 ${
                cargandoClientes ? 'opacity-55 pointer-events-none' : ''
              }`}
            >
              <div className="md:hidden divide-y divide-ink-100">
            {itemsPaginados.map((c) => {
              const esComprador =
                c.tipo_cliente_id === 3 ||
                c.tipo_cliente?.codigo === 'inter_compra' ||
                tabPadron === 'compradores';

              return (
                <div
                  key={c.id}
                  onClick={esComprador ? undefined : () => navigate(`/clientes/${c.id}`)}
                  className={`p-4 space-y-2.5 text-xs ${esComprador ? '' : 'cursor-pointer active:bg-ink-50/80'}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <p className="font-semibold text-sm text-ink-900 truncate">
                          {c.nombre_completo || '—'}
                        </p>
                        {!esComprador && (
                          <ClasificacionBadge clasificacion={c.clasificacion_cliente} />
                        )}
                      </div>
                      <p className="text-[11px] font-mono text-ink-600 mt-0.5 tabular">
                        {esComprador ? c.telefono || 'Sin teléfono' : c.ip_asignada || 'Sin IP'}
                      </p>
                    </div>
                    <div className="shrink-0">
                      {esComprador ? (
                        <Badge tone="ink">Comprador</Badge>
                      ) : (
                        <SemaforoBadge semaforo={c.semaforo} />
                      )}
                    </div>
                  </div>

                  {!esComprador && (
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-600">
                      <span className="tabular">
                        Corte: <strong className="text-ink-800">{c.fecha_vencimiento || (c.dia_pago ? `Día ${c.dia_pago}` : '—')}</strong>
                      </span>
                      <span className="font-mono font-semibold text-ink-900 tabular">
                        ${parseFloat(c.precio_contratado ?? 350).toFixed(2)}
                      </span>
                      {monitoreoTablaEnVivo && traficoLote[c.id] && (
                        <span className="font-mono text-ink-800 tabular">
                          ↓ {traficoLote[c.id].bajada_mbps}M / ↑ {traficoLote[c.id].subida_mbps}M
                        </span>
                      )}
                    </div>
                  )}

                  <div
                    className="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-ink-100"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {!esComprador && (
                      <button
                        type="button"
                        onClick={() => navigate(`/clientes/${c.id}`)}
                        className="p-2 text-ink-600 rounded-lg border border-ink-200 bg-white cursor-pointer"
                        title="Ver ficha técnica completa"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => abrirModalEditar(c)}
                      className="p-2 text-ink-600 rounded-lg border border-ink-200 bg-white cursor-pointer"
                      title={esComprador ? 'Editar comprador' : 'Editar cliente'}
                    >
                      <Edit className="w-4 h-4" />
                    </button>
                    <span className="h-4 w-px bg-ink-200" aria-hidden="true" />
                    {!esComprador && (
                      <button
                        type="button"
                        disabled={procesandoCorteId === c.id}
                        onClick={() => setClienteAConfirmarCorte(c)}
                        className={`p-2 rounded-lg border transition-colors cursor-pointer disabled:opacity-50 ${
                          c.estado === 'suspendido' || c.semaforo === 'rojo'
                            ? 'text-emerald-600 border-emerald-200 bg-emerald-50/40'
                            : 'text-ink-600 border-ink-200 bg-white'
                        }`}
                        title={
                          c.estado === 'suspendido' || c.semaforo === 'rojo'
                            ? 'Reactivar servicio manualmente'
                            : 'Cortar / suspender servicio manualmente'
                        }
                      >
                        {procesandoCorteId === c.id ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <Power className="w-4 h-4" />
                        )}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => abrirModalBaja(c)}
                      className="p-2 text-red-600 rounded-lg border border-red-200 bg-white cursor-pointer"
                      title={esComprador ? 'Dar de baja o eliminar comprador' : 'Dar de baja o eliminar cliente'}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50">
                  <Th>{tabPadron === 'compradores' ? 'Comprador' : 'Cliente'}</Th>
                  {tabPadron === 'compradores' && <Th>Teléfono</Th>}
                  {tabPadron !== 'compradores' && <Th>IP Asignada</Th>}
                  {tabPadron !== 'compradores' && <Th>Consumo</Th>}
                  {tabPadron !== 'compradores' && <Th>Corte / Vencimiento</Th>}
                  {tabPadron !== 'compradores' && <Th>Tarifa</Th>}
                  <Th>{tabPadron === 'compradores' ? 'Tipo' : 'Estado'}</Th>
                  <Th align="right" className="w-28">
                    Acciones
                  </Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {itemsPaginados.map((c) => {
                  const esComprador = c.tipo_cliente_id === 3 || c.tipo_cliente?.codigo === 'inter_compra' || tabPadron === 'compradores';

                  return (
                    <tr
                      key={c.id}
                      onClick={esComprador ? undefined : () => navigate(`/clientes/${c.id}`)}
                      className={`transition-colors ${
                        esComprador
                          ? 'hover:bg-ink-50/50'
                          : 'hover:bg-ink-50/80 cursor-pointer'
                      }`}
                    >
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-ink-900">
                            {c.nombre_completo || '—'}
                          </span>
                          {!esComprador && (
                            <ClasificacionBadge clasificacion={c.clasificacion_cliente} />
                          )}
                        </div>
                      </td>
                      {tabPadron === 'compradores' && (
                        <td className="px-4 py-3.5 text-ink-600 font-medium whitespace-nowrap">{c.telefono || '—'}</td>
                      )}
                      {tabPadron !== 'compradores' && (
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span className="font-mono text-[12px] text-ink-800 tabular">
                            {c.ip_asignada || '—'}
                          </span>
                        </td>
                      )}
                      {tabPadron !== 'compradores' && (
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          {monitoreoTablaEnVivo ? (
                            traficoLote[c.id] ? (
                              <div className="flex items-center gap-1.5 font-mono text-[12px] tabular">
                                <span className="text-ink-900 font-semibold">
                                  ↓ {traficoLote[c.id].bajada_mbps}M
                                </span>
                                <span className="text-ink-300">/</span>
                                <span className="text-ink-600">
                                  ↑ {traficoLote[c.id].subida_mbps}M
                                </span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-ink-400 font-mono">Sondeando...</span>
                            )
                          ) : (
                            <span className="text-[11px] text-ink-400 font-medium">
                              En pausa
                            </span>
                          )}
                        </td>
                      )}
                      {tabPadron !== 'compradores' && (
                        <td className="px-4 py-3.5 text-ink-600 font-medium whitespace-nowrap">
                          {c.fecha_vencimiento || (c.dia_pago ? `Día ${c.dia_pago}` : '—')}
                        </td>
                      )}
                      {tabPadron !== 'compradores' && (
                        <td className="px-4 py-3.5 font-mono font-semibold whitespace-nowrap text-ink-900 tabular">
                          ${parseFloat(c.precio_contratado ?? 350).toFixed(2)}
                          {c.modalidad_cobro === 'diario' && (
                            <span className="ml-1 text-[10px] font-normal text-ink-500">
                              (${(parseFloat(c.precio_contratado ?? 350) / 30).toFixed(2)}/día)
                            </span>
                          )}
                        </td>
                      )}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        {esComprador ? (
                          <Badge tone="ink">Comprador</Badge>
                        ) : (
                          <SemaforoBadge semaforo={c.semaforo} />
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-right whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1.5" onClick={(e) => e.stopPropagation()}>
                          {!esComprador && (
                            <button
                              type="button"
                              onClick={() => navigate(`/clientes/${c.id}`)}
                              className="grid h-8 w-8 place-items-center text-ink-500 hover:text-brand-700 hover:bg-brand-50 rounded-lg border border-ink-200 hover:border-brand-300 transition-colors cursor-pointer"
                              title="Ver ficha técnica completa"
                            >
                              <Eye className="w-3.5 h-3.5" />
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => abrirModalEditar(c)}
                            className="grid h-8 w-8 place-items-center text-ink-500 hover:text-amber-700 hover:bg-amber-50 rounded-lg border border-ink-200 hover:border-amber-300 transition-colors cursor-pointer"
                            title={esComprador ? 'Editar comprador' : 'Editar cliente'}
                          >
                            <Edit className="w-3.5 h-3.5" />
                          </button>
                          <span className="h-4 w-px bg-ink-200 mx-0.5" aria-hidden="true" />
                          {!esComprador && (
                            <button
                              type="button"
                              disabled={procesandoCorteId === c.id}
                              onClick={() => setClienteAConfirmarCorte(c)}
                              className={`grid h-8 w-8 place-items-center rounded-lg border transition-colors cursor-pointer disabled:opacity-50 ${
                                c.estado === 'suspendido' || c.semaforo === 'rojo'
                                  ? 'text-emerald-600 hover:text-emerald-800 hover:bg-emerald-50 border-emerald-200 hover:border-emerald-300'
                                  : 'text-ink-500 hover:text-red-700 hover:bg-red-50 border-ink-200 hover:border-red-300'
                              }`}
                              title={
                                c.estado === 'suspendido' || c.semaforo === 'rojo'
                                  ? 'Reactivar servicio manualmente'
                                  : 'Cortar / suspender servicio manualmente'
                              }
                            >
                              {procesandoCorteId === c.id ? (
                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                              ) : (
                                <Power className="w-3.5 h-3.5" />
                              )}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => abrirModalBaja(c)}
                            className="grid h-8 w-8 place-items-center text-ink-500 hover:text-red-700 hover:bg-red-50 rounded-lg border border-ink-200 hover:border-red-300 transition-colors cursor-pointer"
                            title={esComprador ? 'Dar de baja o eliminar comprador' : 'Dar de baja o eliminar cliente'}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Paginación de 15 clientes */}
          {totalClientes > 0 && (
            <div className="flex flex-col sm:flex-row items-center justify-between gap-3 p-4 border-t border-ink-200 text-xs text-ink-600 bg-white">
              <span className="tabular-nums">
                Mostrando{' '}
                <strong className="text-ink-900 font-semibold">
                  {Math.min(indiceInicio + 1, totalClientes)}
                </strong>{' '}
                a{' '}
                <strong className="text-ink-900 font-semibold">
                  {Math.min(indiceInicio + FILAS_POR_PAGINA, totalClientes)}
                </strong>{' '}
                de{' '}
                <strong className="text-ink-900 font-semibold">{totalClientes}</strong>{' '}
                {tabPadron === 'compradores' ? 'compradores' : 'clientes'}
              </span>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setPagina((prev) => Math.max(1, prev - 1))}
                  disabled={pagina === 1}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-ink-200 bg-white text-ink-700 hover:bg-ink-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors font-medium text-xs cursor-pointer"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Anterior</span>
                </button>

                <div className="px-2.5 py-1 rounded-lg bg-ink-100 text-ink-800 font-semibold text-xs tabular-nums">
                  Página {pagina} de {totalPaginas}
                </div>

                <button
                  type="button"
                  onClick={() => setPagina((prev) => Math.min(totalPaginas, prev + 1))}
                  disabled={pagina >= totalPaginas}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-ink-200 bg-white text-ink-700 hover:bg-ink-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors font-medium text-xs cursor-pointer"
                >
                  <span>Siguiente</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
            </div>
          )}
        </div>
      )}

      {/* VISTA 3: MAPA LEAFLET (CARGA DIFERIDA) */}
      {vista === 'mapa' && (
        <Suspense
          fallback={
            <div role="status" aria-label="Cargando mapa de cobertura" className="card p-5 h-[550px] flex flex-col justify-between">
              <div className="flex items-center justify-between gap-3">
                <Skeleton className="h-4 w-40" />
                <div className="flex items-center gap-3">
                  <Skeleton className="h-4 w-24" />
                  <Skeleton className="h-4 w-20" />
                  <Skeleton className="h-4 w-24" />
                </div>
              </div>
              <Skeleton className="flex-1 mt-3 w-full rounded-lg" />
            </div>
          }
        >
          <MapaClientes
            clientesConGps={clientesConGps}
            totalFiltrados={clientesMapa.length}
            onVerDetalle={(c) => navigate(`/clientes/${c.id}`)}
            onEditar={abrirModalEditar}
            onDarBaja={abrirModalBaja}
          />
        </Suspense>
      )}

      <ModalClienteForm
        open={modalAbierto}
        onClose={() => setModalAbierto(false)}
        cliente={clienteAEditar}
        catalogos={catalogos}
        tipoInicialComprador={tabPadron === 'compradores'}
        onGuardado={clienteGuardado}
        onAbrirPlanes={() => {
          setModalAbierto(false);
          navigate('/planes');
        }}
      />

      <ModalBajaCliente
        cliente={clienteABajar}
        onClose={() => setClienteABajar(null)}
        onProcesado={bajaProcesada}
      />

      <ConfirmModal
        open={Boolean(clienteAConfirmarCorte)}
        title={
          clienteAConfirmarCorte &&
          (clienteAConfirmarCorte.estado === 'suspendido' || clienteAConfirmarCorte.semaforo === 'rojo')
            ? 'Reactivar servicio en MikroTik'
            : 'Suspender servicio en MikroTik'
        }
        message={
          clienteAConfirmarCorte
            ? clienteAConfirmarCorte.estado === 'suspendido' || clienteAConfirmarCorte.semaforo === 'rojo'
              ? `¿Confirmas reactivar el servicio de internet de ${clienteAConfirmarCorte.nombre_completo}?`
              : `¿Confirmas cortar manualmente el servicio de internet de ${clienteAConfirmarCorte.nombre_completo}?`
            : ''
        }
        confirmLabel={
          clienteAConfirmarCorte &&
          (clienteAConfirmarCorte.estado === 'suspendido' || clienteAConfirmarCorte.semaforo === 'rojo')
            ? 'Reactivar servicio'
            : 'Cortar servicio'
        }
        tone={
          clienteAConfirmarCorte &&
          (clienteAConfirmarCorte.estado === 'suspendido' || clienteAConfirmarCorte.semaforo === 'rojo')
            ? 'primary'
            : 'danger'
        }
        loading={Boolean(clienteAConfirmarCorte && procesandoCorteId === clienteAConfirmarCorte.id)}
        onConfirm={() => clienteAConfirmarCorte && toggleCorteServicioCliente(clienteAConfirmarCorte)}
        onCancel={() => setClienteAConfirmarCorte(null)}
      />
    </div>
  );
}
