import React, { useState, useEffect, useLayoutEffect, useMemo, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import {
  RefreshCw,
  Clock,
  Radar,
  Router as RouterIcon,
  Users,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Minimize2,
  ChevronLeft,
  ChevronRight,
  Layers,
  List,
  Pause,
  Play,
} from 'lucide-react';
import api from '../../services/api';
import { FilterPills, EmptyState, Skeleton } from '../ui';
import ModalEscanerVecinos from './ModalEscanerVecinos';
import NodoClienteDiagrama from './NodoClienteDiagrama';
import BuscadorTopologia from './BuscadorTopologia';

const LIMITE_RAMAS_INDIVIDUALES = 12;

function TopologiaSkeleton() {
  return (
    <div
      role="status"
      aria-label="Cargando topología de red"
      className="card p-4 sm:p-6 lg:p-8 space-y-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-ink-100 pb-3">
        <div className="flex items-center gap-2.5">
          <Skeleton className="h-4 w-36" />
          <Skeleton className="h-3.5 w-24" />
        </div>
        <Skeleton className="h-7 w-40 rounded-lg" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 items-center gap-6 py-4 md:py-6 md:min-h-[380px]">
        <div className="space-y-3">
          <Skeleton className="h-16 w-full sm:w-40 rounded-xl" />
          <Skeleton className="h-16 w-full sm:w-40 rounded-xl" />
        </div>
        <div className="space-y-4 mx-auto w-full md:w-48">
          <Skeleton className="h-16 w-full rounded-xl" />
          <Skeleton className="h-16 w-full rounded-xl" />
          <Skeleton className="h-16 w-full rounded-xl" />
        </div>
        <div className="space-y-3 md:ml-auto w-full md:w-52">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-8 w-full rounded-lg" />
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 pt-4">
        <div className="flex flex-wrap items-center gap-3">
          <Skeleton className="h-3.5 w-20" />
          <Skeleton className="h-3.5 w-20" />
          <Skeleton className="h-3.5 w-20" />
        </div>
        <Skeleton className="h-8 w-36 rounded-lg" />
      </div>
    </div>
  );
}

export default function DiagramaTopologiaRed({ onRecargarTodo, embedded = false }) {
  const [topologia, setTopologia] = useState(null);
  const [cargandoBase, setCargandoBase] = useState(true);
  const [filtroEstado, setFiltroEstado] = useState('todos'); // 'todos' | 'en_linea' | 'regular' | 'sin_conexion'
  const [routerSeleccionadoId, setRouterSeleccionadoId] = useState(null);
  const [sectorSeleccionadoId, setSectorSeleccionadoId] = useState(null);
  const [datosSectorEnVivo, setDatosSectorEnVivo] = useState(null);
  const [verificandoEnVivo, setVerificandoEnVivo] = useState(false);
  const [ultimaActualizacion, setUltimaActualizacion] = useState(null);
  const [autoSondeo, setAutoSondeo] = useState(true);
  const [pantallaCompleta, setPantallaCompleta] = useState(false);

  // Control de visualización de ramas (auto / individual / agrupado) y paginación de nodos
  const [modoRamas, setModoRamas] = useState('auto');
  const [paginaRamas, setPaginaRamas] = useState(1);

  // Tooltip flotante en portal para APs
  const [apTooltip, setApTooltip] = useState(null);

  // Buscador desplegable inline
  const [dropdownAbierto, setDropdownAbierto] = useState(false);
  const [modoBuscador, setModoBuscador] = useState('red'); // 'red' | 'sector'
  const [busquedaCliente, setBusquedaCliente] = useState('');
  const [clientesRed, setClientesRed] = useState([]);
  const [buscandoRed, setBuscandoRed] = useState(false);
  const [clienteEnfocado, setClienteEnfocado] = useState(null);
  const [avisoBuscador, setAvisoBuscador] = useState('');
  const refBuscador = useRef(null);
  const inputBusquedaRef = useRef(null);

  const [modalVecinosAbierto, setModalVecinosAbierto] = useState(false);

  // Refs para trazado exacto de curvas SVG Bézier en cualquier resolución y zoom
  const viewportRef = useRef(null);
  const canvasRef = useRef(null);
  const routerRefs = useRef({});
  const apRefs = useRef({});
  const nodoDerRefs = useRef({});
  const [lineasSvg, setLineasSvg] = useState({ routerAps: [], apDerecha: [] });
  const [escala, setEscala] = useState(() =>
    typeof window !== 'undefined' && window.innerWidth < 640 ? 0.65 : 1
  );
  const [tamanoCanvas, setTamanoCanvas] = useState({ w: 720, h: 430 });

  const cambiarEscala = useCallback((delta) => {
    setEscala((prev) => Math.min(1.3, Math.max(0.45, Math.round((prev + delta) * 20) / 20)));
  }, []);

  const ajustarAlAncho = useCallback(() => {
    const vp = viewportRef.current;
    const canvasEl = canvasRef.current;
    if (!vp) return;
    const baseW = Math.max(canvasEl?.offsetWidth || 720, 680);
    const ratio = (vp.clientWidth - 4) / baseW;
    setEscala(Math.min(1, Math.max(0.45, Math.floor(ratio * 20) / 20)));
  }, []);

  const refSectorId = useRef(sectorSeleccionadoId);
  useEffect(() => {
    refSectorId.current = sectorSeleccionadoId;
  }, [sectorSeleccionadoId]);

  // Cargar estructura base de topología desde la BD
  const cargarTopologiaBase = useCallback(async () => {
    setCargandoBase(true);
    try {
      const res = await api.get('/routers/topologia', {
        params: { escanear_ping: false },
      });
      setTopologia(res.data);
    } catch (err) {
      console.error('Error al cargar topología base:', err);
    } finally {
      setCargandoBase(false);
    }
  }, []);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarTopologiaBase();
    });
    return () => {
      activo = false;
    };
  }, [cargarTopologiaBase]);

  // Normalizar lista de routers
  const listaRouters = useMemo(() => {
    if (!topologia) return [];

    const routersDb = (topologia.routers || []).map((r) => ({
      ...r,
      esVirtual: false,
      sectores: r.sectores || [],
    }));

    const sinRouter = topologia.sectores_sin_router || [];
    if (sinRouter.length > 0) {
      routersDb.push({
        id: 'sin_router',
        nombre: 'Sin router asignado',
        host: null,
        modelo_hardware: 'Sectores independientes',
        en_linea: true,
        esVirtual: true,
        sectores: sinRouter,
      });
    }

    return routersDb;
  }, [topologia]);

  useEffect(() => {
    if (listaRouters.length === 0) return;
    const existe = listaRouters.some((r) => r.id === routerSeleccionadoId);
    if (!existe) {
      const conSectores = listaRouters.find((r) => r.sectores.length > 0) || listaRouters[0];
      let activo = true;
      queueMicrotask(() => {
        if (activo) setRouterSeleccionadoId(conSectores.id);
      });
      return () => {
        activo = false;
      };
    }
    return undefined;
  }, [listaRouters, routerSeleccionadoId]);

  const routerActivo = useMemo(() => {
    return listaRouters.find((r) => r.id === routerSeleccionadoId) || listaRouters[0] || null;
  }, [listaRouters, routerSeleccionadoId]);

  const sectores = useMemo(() => routerActivo?.sectores || [], [routerActivo]);

  useEffect(() => {
    let activo = true;
    if (sectores.length === 0) {
      queueMicrotask(() => {
        if (!activo) return;
        setSectorSeleccionadoId(null);
        setDatosSectorEnVivo(null);
      });
      return () => {
        activo = false;
      };
    }
    const pertenece = sectores.some((s) => s.id === sectorSeleccionadoId);
    if (!pertenece) {
      queueMicrotask(() => {
        if (activo) setSectorSeleccionadoId(sectores[0].id);
      });
    }
    return () => {
      activo = false;
    };
  }, [sectores, sectorSeleccionadoId]);

  const sectorActivoBase = useMemo(() => {
    return sectores.find((s) => s.id === sectorSeleccionadoId) || sectores[0] || null;
  }, [sectores, sectorSeleccionadoId]);

  // Consultar estado en vivo del sector seleccionado directamente en MikroTik / ICMP
  const verificarSectorEnVivo = useCallback(async (secId) => {
    const id = secId || refSectorId.current;
    if (!id) return;
    setVerificandoEnVivo(true);
    try {
      const res = await api.get(`/routers/topologia/sector/${id}/en-vivo`);
      setDatosSectorEnVivo(res.data);
      setUltimaActualizacion(
        new Date().toLocaleTimeString('es-MX', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        })
      );
    } catch (err) {
      console.error(`Error al verificar sector #${id} en vivo:`, err);
    } finally {
      setVerificandoEnVivo(false);
    }
  }, []);

  useEffect(() => {
    if (!sectorSeleccionadoId) return;
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      setBusquedaCliente('');
      setPaginaRamas(1);
      verificarSectorEnVivo(sectorSeleccionadoId);
    });
    return () => {
      activo = false;
    };
  }, [sectorSeleccionadoId, verificarSectorEnVivo]);

  // Sondeo periódico cada 20s del sector activo (pausa si la pestaña está oculta o el usuario lo pausa)
  useEffect(() => {
    if (!autoSondeo) return undefined;
    const interval = setInterval(() => {
      if (!document.hidden && refSectorId.current) {
        verificarSectorEnVivo(refSectorId.current);
      }
    }, 20_000);
    return () => clearInterval(interval);
  }, [verificarSectorEnVivo, autoSondeo]);

  // Clientes reales del sector con telemetría en vivo
  const clientesSectorEnVivo = useMemo(() => {
    if (datosSectorEnVivo && datosSectorEnVivo.sector_id === sectorSeleccionadoId) {
      return datosSectorEnVivo.clientes || [];
    }
    return sectorActivoBase?.clientes_muestra || [];
  }, [datosSectorEnVivo, sectorSeleccionadoId, sectorActivoBase]);

  // Métricas resumidas del sector
  const { buenosCount, regularesCount, offlineCount } = useMemo(() => {
    const buenos = clientesSectorEnVivo.filter(
      (c) => c.en_linea && c.estadoSenal !== 'regular'
    ).length;
    const regulares = clientesSectorEnVivo.filter(
      (c) => c.en_linea && c.estadoSenal === 'regular'
    ).length;
    const offline = clientesSectorEnVivo.filter((c) => !c.en_linea).length;
    return {
      buenosCount: buenos,
      regularesCount: regulares,
      offlineCount: offline,
    };
  }, [clientesSectorEnVivo]);

  // Filtrado por estado
  const clientesFiltrados = useMemo(() => {
    if (filtroEstado === 'en_linea') {
      return clientesSectorEnVivo.filter((c) => c.en_linea);
    }
    if (filtroEstado === 'regular') {
      return clientesSectorEnVivo.filter((c) => c.en_linea && c.estadoSenal === 'regular');
    }
    if (filtroEstado === 'sin_conexion') {
      return clientesSectorEnVivo.filter((c) => !c.en_linea);
    }
    return clientesSectorEnVivo;
  }, [clientesSectorEnVivo, filtroEstado]);

  const totalPaginasRamas = Math.max(
    1,
    Math.ceil(clientesFiltrados.length / LIMITE_RAMAS_INDIVIDUALES)
  );
  const paginaSegura = Math.min(paginaRamas, totalPaginasRamas);

  const usarVistaAgrupada =
    modoRamas === 'agrupado' ||
    (modoRamas === 'auto' && clientesFiltrados.length > LIMITE_RAMAS_INDIVIDUALES);

  const clientesPaginadosDiagrama = useMemo(() => {
    const inicio = (paginaSegura - 1) * LIMITE_RAMAS_INDIVIDUALES;
    return clientesFiltrados.slice(inicio, inicio + LIMITE_RAMAS_INDIVIDUALES);
  }, [clientesFiltrados, paginaSegura]);

  const nodosResumen = useMemo(() => {
    const grupos = [];
    if (filtroEstado === 'todos' || filtroEstado === 'en_linea') {
      grupos.push({
        key: 'grupo-buena',
        label: 'En línea (señal buena)',
        count: buenosCount,
        tone: 'buena',
        filtroDestino: 'en_linea',
        online: true,
      });
    }
    if (filtroEstado === 'todos' || filtroEstado === 'regular' || filtroEstado === 'en_linea') {
      grupos.push({
        key: 'grupo-regular',
        label: 'Señal regular / latencia',
        count: regularesCount,
        tone: 'regular',
        filtroDestino: 'regular',
        online: true,
      });
    }
    if (filtroEstado === 'todos' || filtroEstado === 'sin_conexion') {
      grupos.push({
        key: 'grupo-offline',
        label: 'Sin conexión',
        count: offlineCount,
        tone: 'offline',
        filtroDestino: 'sin_conexion',
        online: false,
      });
    }
    return grupos;
  }, [filtroEstado, buenosCount, regularesCount, offlineCount]);

  // Filtrado de clientes para el dropdown en modo 'sector'
  const clientesSectorDropdown = useMemo(() => {
    const q = busquedaCliente.trim().toLowerCase();
    const lista = !q
      ? clientesFiltrados
      : clientesFiltrados.filter(
          (c) =>
            (c.nombre || '').toLowerCase().includes(q) ||
            (c.ip || '').toLowerCase().includes(q)
        );
    return lista.slice(0, 50);
  }, [clientesFiltrados, busquedaCliente]);

  // Cerrar dropdown o salir de pantalla completa al presionar Escape
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (refBuscador.current && !refBuscador.current.contains(e.target)) {
        setDropdownAbierto(false);
      }
    };
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (dropdownAbierto) {
          setDropdownAbierto(false);
        } else if (pantallaCompleta && !modalVecinosAbierto) {
          setPantallaCompleta(false);
        }
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [dropdownAbierto, pantallaCompleta, modalVecinosAbierto]);

  // Índice rápido de sector_id -> { sector, routerId, routerNombre }
  const mapaSectores = useMemo(() => {
    const mapa = {};
    listaRouters.forEach((r) => {
      (r.sectores || []).forEach((s) => {
        mapa[s.id] = { sector: s, routerId: r.id, routerNombre: r.nombre };
      });
    });
    return mapa;
  }, [listaRouters]);

  // Búsqueda global de clientes en la red cuando el dropdown está abierto en modo 'red'
  useEffect(() => {
    if (!dropdownAbierto || modoBuscador !== 'red') return;
    let cancelado = false;
    queueMicrotask(() => {
      if (!cancelado) setBuscandoRed(true);
    });
    const timer = setTimeout(async () => {
      try {
        const res = await api.get('/clientes', {
          params: {
            buscar: busquedaCliente.trim() || undefined,
            solo_internet: true,
            limite: 30,
          },
        });
        if (!cancelado) {
          setClientesRed(res.data || []);
        }
      } catch (err) {
        console.error('Error al buscar clientes en red:', err);
      } finally {
        if (!cancelado) setBuscandoRed(false);
      }
    }, 180);

    return () => {
      cancelado = true;
      clearTimeout(timer);
    };
  }, [dropdownAbierto, modoBuscador, busquedaCliente]);

  const clienteEnfocadoActivo = useMemo(() => {
    if (!clienteEnfocado || clienteEnfocado.sector_id !== sectorSeleccionadoId) return null;
    const enVivo = clientesSectorEnVivo.find((c) => c.id === clienteEnfocado.id);
    if (enVivo) return enVivo;
    return {
      id: clienteEnfocado.id,
      nombre: clienteEnfocado.nombre,
      ip: clienteEnfocado.ip,
      plan: clienteEnfocado.plan || 'Sin plan',
      en_linea: false,
      estadoSenal: 'sin_conexion',
    };
  }, [clienteEnfocado, sectorSeleccionadoId, clientesSectorEnVivo]);

  const seleccionarClienteEnTopologia = (cliente, esDeRedGlobal = false) => {
    setAvisoBuscador('');
    if (esDeRedGlobal) {
      if (!cliente?.sector_id || !mapaSectores[cliente.sector_id]) {
        setAvisoBuscador(`"${cliente.nombre_completo}" aún no tiene un AP/sector asignado.`);
        return;
      }
      const info = mapaSectores[cliente.sector_id];
      setRouterSeleccionadoId(info.routerId);
      setSectorSeleccionadoId(info.sector.id);
      setFiltroEstado('todos');
      setClienteEnfocado({
        id: cliente.id,
        nombre: cliente.nombre_completo,
        ip: cliente.ip_asignada,
        sector_id: cliente.sector_id,
      });
      setDropdownAbierto(false);
    } else {
      const idxEnFiltrados = clientesFiltrados.findIndex((x) => x.id === cliente.id);
      if (idxEnFiltrados >= 0 && !usarVistaAgrupada) {
        setPaginaRamas(Math.floor(idxEnFiltrados / LIMITE_RAMAS_INDIVIDUALES) + 1);
      }
      setClienteEnfocado({
        id: cliente.id,
        nombre: cliente.nombre,
        ip: cliente.ip,
        plan: cliente.plan,
        sector_id: sectorSeleccionadoId,
      });
      setDropdownAbierto(false);
    }
  };

  const abrirBuscadorSector = () => {
    setModoBuscador('sector');
    setAvisoBuscador('');
    setDropdownAbierto(true);
    setTimeout(() => inputBusquedaRef.current?.focus(), 0);
  };

  // Medir posiciones reales de los nodos para trazar las curvas Bézier exactamente
  const recalcularLineas = useCallback(() => {
    const canvasEl = canvasRef.current;
    if (!canvasEl || !routerActivo) {
      setLineasSvg({ routerAps: [], apDerecha: [] });
      return;
    }

    const factor = escala || 1;
    setTamanoCanvas((prev) => {
      const nextW = canvasEl.offsetWidth || prev.w;
      const nextH = canvasEl.offsetHeight || prev.h;
      return prev.w === nextW && prev.h === nextH ? prev : { w: nextW, h: nextH };
    });

    const canvasRect = canvasEl.getBoundingClientRect();
    const routerEl = routerRefs.current[routerActivo.id];
    const nuevasRouterAps = [];
    const nuevasApDerecha = [];

    if (routerEl) {
      const rRect = routerEl.getBoundingClientRect();
      const x1 = (rRect.right - canvasRect.left) / factor;
      const y1 = (rRect.top + rRect.height / 2 - canvasRect.top) / factor;

      sectores.forEach((sec) => {
        const apEl = apRefs.current[sec.id];
        if (!apEl) return;
        const aRect = apEl.getBoundingClientRect();
        const x2 = (aRect.left - canvasRect.left) / factor;
        const y2 = (aRect.top + aRect.height / 2 - canvasRect.top) / factor;
        nuevasRouterAps.push({
          id: sec.id,
          activo: sec.id === sectorSeleccionadoId,
          x1,
          y1,
          x2,
          y2,
        });
      });
    }

    if (sectorActivoBase) {
      const apEl = apRefs.current[sectorActivoBase.id];
      if (apEl) {
        const aRect = apEl.getBoundingClientRect();
        const x1 = (aRect.right - canvasRect.left) / factor;
        const y1 = (aRect.top + aRect.height / 2 - canvasRect.top) / factor;

        const clavesDestino = usarVistaAgrupada
          ? [
              ...(clienteEnfocadoActivo
                ? [
                    {
                      id: 'cli-enfocado',
                      online: clienteEnfocadoActivo.en_linea,
                      tone: clienteEnfocadoActivo.estadoSenal,
                      resaltado: true,
                    },
                  ]
                : []),
              ...nodosResumen.map((g) => ({
                id: g.key,
                online: g.online,
                tone: g.tone,
                resaltado: false,
              })),
            ]
          : clientesPaginadosDiagrama.map((c) => ({
              id: `cli-${c.id}`,
              online: c.en_linea,
              tone: c.estadoSenal,
              resaltado: clienteEnfocadoActivo?.id === c.id,
            }));

        clavesDestino.forEach((dest) => {
          const destEl = nodoDerRefs.current[dest.id];
          if (!destEl) return;
          const dRect = destEl.getBoundingClientRect();
          const x2 = (dRect.left - canvasRect.left) / factor;
          const y2 = (dRect.top + dRect.height / 2 - canvasRect.top) / factor;
          nuevasApDerecha.push({
            id: dest.id,
            online: dest.online,
            tone: dest.tone,
            resaltado: dest.resaltado,
            x1,
            y1,
            x2,
            y2,
          });
        });
      }
    }

    setLineasSvg({ routerAps: nuevasRouterAps, apDerecha: nuevasApDerecha });
  }, [
    routerActivo,
    sectores,
    sectorSeleccionadoId,
    sectorActivoBase,
    usarVistaAgrupada,
    nodosResumen,
    clientesPaginadosDiagrama,
    clienteEnfocadoActivo,
    escala,
  ]);

  useLayoutEffect(() => {
    recalcularLineas();
    const observer = new ResizeObserver(() => recalcularLineas());
    if (canvasRef.current) observer.observe(canvasRef.current);
    window.addEventListener('resize', recalcularLineas);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', recalcularLineas);
    };
  }, [recalcularLineas, cargandoBase, pantallaCompleta]);

  const routersRealesCount = listaRouters.filter((r) => !r.esVirtual).length;
  const totalOnlineSector = buenosCount + regularesCount;

  const mostrarTooltipAp = (e, sec, onlineSec) => {
    const rect = e.currentTarget.getBoundingClientRect();
    setApTooltip({
      sec,
      onlineSec,
      top: Math.max(12, rect.top - 8),
      left: Math.max(16, Math.min(window.innerWidth - 240, rect.left + rect.width / 2 - 112)),
    });
  };

  return (
    <div
      className={
        pantallaCompleta
          ? 'fixed inset-0 z-40 overflow-y-auto bg-[#f6f6f7] p-4 sm:p-6 space-y-4 animate-fade-in'
          : 'space-y-5'
      }
    >
      {/* ── ENCABEZADO Y CONTROLES SUPERIORES ──────────────────────────────────── */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          {embedded && !pantallaCompleta ? (
            <h2 className="text-sm font-semibold text-ink-900">Topología de red</h2>
          ) : (
            <h2 className="text-lg font-semibold text-ink-900 tracking-tight">
              Topología de red
            </h2>
          )}
          {pantallaCompleta && (
            <span className="rounded-md bg-ink-200/70 px-2 py-0.5 text-[11px] font-medium text-ink-700">
              Pantalla completa · Esc para salir
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3 w-full xl:w-auto">
          <BuscadorTopologia
            refBuscador={refBuscador}
            inputBusquedaRef={inputBusquedaRef}
            busquedaCliente={busquedaCliente}
            onBusquedaChange={setBusquedaCliente}
            dropdownAbierto={dropdownAbierto}
            setDropdownAbierto={setDropdownAbierto}
            modoBuscador={modoBuscador}
            setModoBuscador={setModoBuscador}
            avisoBuscador={avisoBuscador}
            setAvisoBuscador={setAvisoBuscador}
            sectorActivoBase={sectorActivoBase}
            buscandoRed={buscandoRed}
            clientesRed={clientesRed}
            clientesSectorDropdown={clientesSectorDropdown}
            mapaSectores={mapaSectores}
            onSeleccionarCliente={seleccionarClienteEnTopologia}
          />

          <button
            type="button"
            onClick={() => setModalVecinosAbierto(true)}
            disabled={routersRealesCount === 0}
            className="btn btn-secondary py-1.5 px-3 h-9 text-xs inline-flex items-center gap-1.5 cursor-pointer"
            title="Detectar MikroTiks o antenas AP conectadas en la red (MNDP/LLDP)"
          >
            <Radar className="w-3.5 h-3.5 text-ink-500" />
            <span>Escanear red</span>
          </button>

          <FilterPills
            value={filtroEstado}
            onChange={(nuevo) => {
              setFiltroEstado(nuevo);
              setPaginaRamas(1);
            }}
            options={[
              { id: 'todos', label: `Todos (${clientesSectorEnVivo.length})` },
              {
                id: 'en_linea',
                label: `En línea (${totalOnlineSector})`,
                dot: 'bg-emerald-600',
              },
              {
                id: 'regular',
                label: `Regular (${regularesCount})`,
                dot: 'bg-amber-500',
              },
              {
                id: 'sin_conexion',
                label: `Offline (${offlineCount})`,
                dot: 'bg-ink-400',
              },
            ]}
          />
        </div>
      </div>

      {/* ── LIENZO PRINCIPAL DE TOPOLOGÍA ──────────────────────────────────────── */}
      {cargandoBase ? (
        <TopologiaSkeleton />
      ) : listaRouters.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={RouterIcon}
            title="Sin routers ni sectores registrados"
            description="Registra tu primer router MikroTik para visualizar y monitorear los enlaces de tu red."
            action={
              <Link to="/routers" className="btn btn-primary text-xs cursor-pointer">
                Ir a Routers y Antenas
              </Link>
            }
          />
        </div>
      ) : (
        <div className="card p-4 sm:p-6 relative md:min-h-[540px] flex flex-col justify-between gap-4">
          {/* ── BARRA COMPACTA DE AP SELECCIONADO, VISTA DE RAMAS Y ZOOM ─────── */}
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-ink-100 text-xs">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 min-w-0">
              {sectorActivoBase ? (
                <>
                  <span className="font-semibold text-ink-900 truncate">
                    {sectorActivoBase.nombre}
                  </span>
                  {sectorActivoBase.ip_antena && (
                    <span className="font-mono text-[11px] text-ink-500 tabular">
                      {sectorActivoBase.ip_antena}
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1 rounded-md border border-ink-200 bg-ink-50 px-2 py-0.5 text-[11px] font-mono font-medium text-ink-700 tabular">
                    {totalOnlineSector}/{clientesSectorEnVivo.length} en línea
                  </span>
                </>
              ) : (
                <span className="text-ink-500">Vista de topología</span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {clientesFiltrados.length > LIMITE_RAMAS_INDIVIDUALES && (
                <button
                  type="button"
                  onClick={() => {
                    setModoRamas(usarVistaAgrupada ? 'individual' : 'agrupado');
                    setPaginaRamas(1);
                  }}
                  className="btn btn-secondary py-1 px-2.5 h-8 text-[11px] font-medium inline-flex items-center gap-1.5 cursor-pointer"
                  title={
                    usarVistaAgrupada
                      ? 'Expandir ramas individuales paginadas'
                      : 'Agrupar ramas por estado de señal'
                  }
                >
                  {usarVistaAgrupada ? (
                    <>
                      <List className="w-3.5 h-3.5 text-ink-500" />
                      <span>Ver nodos ({clientesFiltrados.length})</span>
                    </>
                  ) : (
                    <>
                      <Layers className="w-3.5 h-3.5 text-ink-500" />
                      <span>Agrupar resumen</span>
                    </>
                  )}
                </button>
              )}

              <div className="flex items-center gap-0.5 bg-ink-50 border border-ink-200 rounded-lg p-0.5">
                <button
                  type="button"
                  onClick={() => cambiarEscala(-0.1)}
                  disabled={escala <= 0.45}
                  className="p-1.5 rounded text-ink-600 hover:bg-white hover:text-ink-900 disabled:opacity-40 cursor-pointer"
                  title="Reducir tamaño"
                  aria-label="Reducir tamaño del diagrama"
                >
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setEscala(1)}
                  className="px-2 py-1 text-[11px] font-mono font-semibold text-ink-800 hover:bg-white rounded tabular cursor-pointer min-w-[46px]"
                  title="Restablecer al 100%"
                >
                  {Math.round(escala * 100)}%
                </button>
                <button
                  type="button"
                  onClick={() => cambiarEscala(0.1)}
                  disabled={escala >= 1.3}
                  className="p-1.5 rounded text-ink-600 hover:bg-white hover:text-ink-900 disabled:opacity-40 cursor-pointer"
                  title="Aumentar tamaño"
                  aria-label="Aumentar tamaño del diagrama"
                >
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
                <div className="w-px h-4 bg-ink-200 mx-0.5" />
                <button
                  type="button"
                  onClick={ajustarAlAncho}
                  className="px-2 py-1 rounded text-[11px] font-medium text-ink-700 hover:bg-white hover:text-ink-900 inline-flex items-center gap-1 cursor-pointer"
                  title="Ajustar al ancho disponible"
                >
                  <span>Ajustar</span>
                </button>
                <button
                  type="button"
                  onClick={() => setPantallaCompleta((prev) => !prev)}
                  className="p-1.5 rounded text-ink-600 hover:bg-white hover:text-ink-900 cursor-pointer"
                  title={pantallaCompleta ? 'Salir de pantalla completa' : 'Pantalla completa'}
                  aria-label={
                    pantallaCompleta ? 'Salir de pantalla completa' : 'Ver topología en pantalla completa'
                  }
                >
                  {pantallaCompleta ? (
                    <Minimize2 className="w-3.5 h-3.5" />
                  ) : (
                    <Maximize2 className="w-3.5 h-3.5" />
                  )}
                </button>
              </div>
            </div>
          </div>

          {/* ── LIENZO DE TOPOLOGÍA CON SCROLL HORIZONTAL Y ZOOM ─────────────── */}
          <div ref={viewportRef} className="w-full overflow-x-auto pb-2">
            <div
              style={
                escala === 1
                  ? undefined
                  : {
                      width: `${Math.max(tamanoCanvas.w, 720) * escala}px`,
                      height: `${Math.max(tamanoCanvas.h, 430) * escala}px`,
                      margin: '0 auto',
                    }
              }
            >
              <div
                ref={canvasRef}
                style={
                  escala === 1
                    ? undefined
                    : {
                        width: `${Math.max(tamanoCanvas.w, 720)}px`,
                        transform: `scale(${escala})`,
                        transformOrigin: 'top left',
                      }
                }
                className="relative w-full min-w-[720px] py-4 min-h-[430px] flex items-center justify-between gap-8 max-w-5xl mx-auto"
              >
                {/* CAPA DE LÍNEAS SVG BÉZIER CONECTORAS */}
                <svg
                  className="absolute inset-0 w-full h-full pointer-events-none"
                  style={{ overflow: 'visible' }}
                  aria-hidden="true"
                >
                  {lineasSvg.routerAps.map((l) => {
                    const mx = (l.x1 + l.x2) / 2;
                    return (
                      <path
                        key={`svg-r-ap-${l.id}`}
                        d={`M ${l.x1} ${l.y1} C ${mx} ${l.y1}, ${mx} ${l.y2}, ${l.x2} ${l.y2}`}
                        fill="none"
                        stroke={l.activo ? 'var(--color-brand-600)' : 'var(--color-ink-200)'}
                        strokeWidth={l.activo ? 2 : 1.5}
                        strokeLinecap="round"
                        className="transition-colors duration-200"
                      />
                    );
                  })}

                  {lineasSvg.apDerecha.map((l) => {
                    const mx = (l.x1 + l.x2) / 2;
                    const strokeColor = l.resaltado
                      ? 'var(--color-brand-600)'
                      : !l.online
                      ? 'var(--color-ink-300)'
                      : l.tone === 'regular'
                      ? 'var(--color-amber-500)'
                      : 'var(--color-emerald-500)';
                    return (
                      <path
                        key={`svg-ap-der-${l.id}`}
                        d={`M ${l.x1} ${l.y1} C ${mx} ${l.y1}, ${mx} ${l.y2}, ${l.x2} ${l.y2}`}
                        fill="none"
                        stroke={strokeColor}
                        strokeWidth={l.resaltado ? 2.25 : l.online ? 1.5 : 1}
                        strokeDasharray={l.online ? 'none' : '3 3'}
                        strokeLinecap="round"
                        className="transition-all duration-200"
                      />
                    );
                  })}
                </svg>

                {/* COLUMNA 1 (IZQUIERDA): ROUTERS MIKROTIK */}
                <div className="z-10 w-44 shrink-0 flex flex-col justify-center gap-3">
                  {listaRouters.map((r) => {
                    const esActivo = routerActivo?.id === r.id;
                    return (
                      <button
                        key={r.id}
                        type="button"
                        ref={(el) => {
                          if (el) routerRefs.current[r.id] = el;
                          else delete routerRefs.current[r.id];
                        }}
                        onClick={() => {
                          setClienteEnfocado(null);
                          setPaginaRamas(1);
                          setRouterSeleccionadoId(r.id);
                        }}
                        className={`w-full rounded-xl p-3 text-left transition-all cursor-pointer select-none border ${
                          esActivo
                            ? 'bg-side-900 text-white border-side-800 shadow-xs'
                            : 'bg-white text-ink-800 border-ink-200 hover:border-ink-300'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1.5">
                          <span className="text-xs font-semibold truncate">{r.nombre}</span>
                          {!r.esVirtual && (
                            <RouterIcon
                              className={`w-3.5 h-3.5 shrink-0 ${
                                esActivo ? 'text-side-300' : 'text-ink-400'
                              }`}
                            />
                          )}
                        </div>
                        <p
                          className={`text-[10px] font-mono mt-0.5 truncate tabular ${
                            esActivo ? 'text-side-300' : 'text-ink-500'
                          }`}
                        >
                          {r.host || r.modelo_hardware || 'Sin IP'}
                        </p>
                        <p
                          className={`text-[10px] mt-1 tabular ${
                            esActivo ? 'text-side-400' : 'text-ink-400'
                          }`}
                        >
                          {(r.sectores || []).length}{' '}
                          {(r.sectores || []).length === 1 ? 'sector' : 'sectores'}
                        </p>
                      </button>
                    );
                  })}
                </div>

                {/* COLUMNA 2 (CENTRO): APs CON TELEMETRÍA VISIBLE Y MICRO-BARRA */}
                <div className="z-20 flex flex-col justify-around min-h-[360px] w-52 shrink-0 gap-3">
                  {sectores.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-ink-200 p-4 text-center text-xs text-ink-400">
                      Sin APs vinculados a este router
                    </div>
                  ) : (
                    sectores.map((sec) => {
                      const esActivo = sec.id === sectorSeleccionadoId;
                      const esEsteEnVivo =
                        datosSectorEnVivo && datosSectorEnVivo.sector_id === sec.id;
                      const totalSec = esEsteEnVivo
                        ? (datosSectorEnVivo.clientes || []).length
                        : sec.total_clientes ?? 0;
                      const onlineSec = esEsteEnVivo
                        ? datosSectorEnVivo.clientes_online
                        : sec.clientes_activos ?? 0;
                      const pctOnline =
                        totalSec > 0 ? Math.min(100, Math.round((onlineSec / totalSec) * 100)) : 0;
                      const barColor =
                        totalSec === 0 || onlineSec === 0
                          ? 'bg-ink-300'
                          : pctOnline >= 75
                          ? 'bg-emerald-500'
                          : 'bg-amber-500';

                      return (
                        <button
                          key={sec.id}
                          type="button"
                          ref={(el) => {
                            if (el) apRefs.current[sec.id] = el;
                            else delete apRefs.current[sec.id];
                          }}
                          onClick={() => {
                            if (sec.id !== sectorSeleccionadoId) {
                              setClienteEnfocado(null);
                              setPaginaRamas(1);
                            }
                            setSectorSeleccionadoId(sec.id);
                          }}
                          onMouseEnter={(e) => mostrarTooltipAp(e, sec, onlineSec)}
                          onMouseLeave={() => setApTooltip(null)}
                          className={`w-full rounded-xl px-3.5 py-2.5 text-left transition-all cursor-pointer select-none border ${
                            esActivo
                              ? 'border-brand-500 ring-2 ring-brand-500/15 shadow-2xs bg-white'
                              : 'border-ink-200 bg-white hover:border-ink-300'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-ink-900 truncate">
                              {sec.nombre}
                            </span>
                            <span
                              className={`h-2 w-2 rounded-full shrink-0 ${
                                onlineSec > 0 ? 'bg-emerald-600' : 'bg-ink-300'
                              }`}
                              aria-hidden="true"
                            />
                          </div>

                          <div className="mt-1 flex items-center justify-between gap-2 text-[10px] font-mono tabular">
                            <span className="text-ink-500 truncate">
                              {sec.ip_antena || 'Sin IP'}
                            </span>
                            <span className="font-semibold text-ink-700 shrink-0">
                              {onlineSec}/{totalSec}
                            </span>
                          </div>

                          <div
                            className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-ink-100"
                            aria-hidden="true"
                          >
                            <div
                              className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                              style={{ width: `${totalSec > 0 ? Math.max(pctOnline, onlineSec > 0 ? 12 : 0) : 0}%` }}
                            />
                          </div>
                        </button>
                      );
                    })
                  )}
                </div>

                {/* COLUMNA 3 (DERECHA): CLIENTES AGRUPADOS O RAMAS PAGINADAS */}
                <div className="z-20 flex flex-col justify-around min-h-[360px] w-60 shrink-0 pl-2 gap-2">
                  {sectores.length === 0 ? null : clientesFiltrados.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-ink-200 p-4 text-center text-xs text-ink-500 space-y-2">
                      <p>Sin clientes en este estado</p>
                      {filtroEstado !== 'todos' && (
                        <button
                          type="button"
                          onClick={() => setFiltroEstado('todos')}
                          className="text-[11px] font-semibold text-brand-600 hover:text-brand-700 cursor-pointer"
                        >
                          Ver todos
                        </button>
                      )}
                    </div>
                  ) : usarVistaAgrupada ? (
                    /* MODO RESUMEN AGRUPADO */
                    <div className="flex flex-col gap-2.5">
                      {clienteEnfocadoActivo && (
                        <div className="rounded-lg border border-brand-200 bg-brand-50/40 px-2 py-1">
                          <NodoClienteDiagrama
                            cliente={clienteEnfocadoActivo}
                            resaltado={true}
                            nodoRef={(el) => {
                              if (el) nodoDerRefs.current['cli-enfocado'] = el;
                              else delete nodoDerRefs.current['cli-enfocado'];
                            }}
                            onQuitarEnfoque={() => setClienteEnfocado(null)}
                          />
                        </div>
                      )}

                      {nodosResumen.map((grupo) => (
                        <button
                          key={grupo.key}
                          type="button"
                          ref={(el) => {
                            if (el) nodoDerRefs.current[grupo.key] = el;
                            else delete nodoDerRefs.current[grupo.key];
                          }}
                          onClick={() => {
                            setFiltroEstado(grupo.filtroDestino);
                            setModoRamas('individual');
                            setPaginaRamas(1);
                          }}
                          className="rounded-lg border border-ink-200 bg-white hover:border-brand-400 px-3.5 py-2.5 text-left transition-all cursor-pointer flex items-center justify-between gap-3"
                          title="Clic para inspeccionar nodos de este grupo"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            {grupo.tone === 'offline' ? (
                              <span className="h-2.5 w-2.5 rounded-full border-2 border-ink-400 bg-transparent shrink-0" />
                            ) : (
                              <span
                                className={`h-2.5 w-2.5 rounded-full shrink-0 ${
                                  grupo.tone === 'buena' ? 'bg-emerald-600' : 'bg-amber-500'
                                }`}
                              />
                            )}
                            <span className="text-xs font-medium text-ink-800 truncate">
                              {grupo.label}
                            </span>
                          </div>
                          <span className="text-xs font-mono font-bold text-ink-900 tabular shrink-0">
                            {grupo.count}
                          </span>
                        </button>
                      ))}

                      <div className="flex items-center justify-between pt-1 px-1">
                        <button
                          type="button"
                          onClick={() => {
                            setModoRamas('individual');
                            setPaginaRamas(1);
                          }}
                          className="text-[11px] text-ink-600 hover:text-ink-900 font-medium cursor-pointer"
                        >
                          Expandir nodos
                        </button>
                        <button
                          type="button"
                          onClick={abrirBuscadorSector}
                          className="text-[11px] text-brand-600 hover:text-brand-700 font-medium inline-flex items-center gap-1 cursor-pointer"
                        >
                          <Users className="w-3 h-3" />
                          <span>Buscar</span>
                        </button>
                      </div>
                    </div>
                  ) : (
                    /* MODO RAMAS INDIVIDUALES (CON PAGINACIÓN SI SUPERA 12) */
                    <div className="flex flex-col justify-around gap-1.5 flex-1">
                      {clientesPaginadosDiagrama.map((c) => (
                        <NodoClienteDiagrama
                          key={c.id}
                          cliente={c}
                          resaltado={clienteEnfocadoActivo?.id === c.id}
                          nodoRef={(el) => {
                            if (el) nodoDerRefs.current[`cli-${c.id}`] = el;
                            else delete nodoDerRefs.current[`cli-${c.id}`];
                          }}
                          onQuitarEnfoque={
                            clienteEnfocadoActivo?.id === c.id
                              ? () => setClienteEnfocado(null)
                              : null
                          }
                        />
                      ))}

                      {totalPaginasRamas > 1 && (
                        <div className="mt-2 pt-2 border-t border-ink-100 flex items-center justify-between text-[11px] text-ink-600">
                          <button
                            type="button"
                            disabled={paginaSegura <= 1}
                            onClick={() => setPaginaRamas((p) => Math.max(1, p - 1))}
                            className="p-1 rounded hover:bg-ink-100 disabled:opacity-40 cursor-pointer"
                            aria-label="Página anterior de nodos"
                          >
                            <ChevronLeft className="w-3.5 h-3.5" />
                          </button>
                          <span className="font-mono tabular">
                            {(paginaSegura - 1) * LIMITE_RAMAS_INDIVIDUALES + 1}–
                            {Math.min(
                              paginaSegura * LIMITE_RAMAS_INDIVIDUALES,
                              clientesFiltrados.length
                            )}{' '}
                            de {clientesFiltrados.length}
                          </span>
                          <button
                            type="button"
                            disabled={paginaSegura >= totalPaginasRamas}
                            onClick={() =>
                              setPaginaRamas((p) => Math.min(totalPaginasRamas, p + 1))
                            }
                            className="p-1 rounded hover:bg-ink-100 disabled:opacity-40 cursor-pointer"
                            aria-label="Página siguiente de nodos"
                          >
                            <ChevronRight className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* ── LEYENDA TÉCNICA INFERIOR Y SONDEO EN VIVO ────────────────────── */}
          <div className="pt-3.5 border-t border-ink-100 flex flex-wrap items-center justify-between gap-3 text-xs text-ink-600 select-none">
            <div className="flex flex-wrap items-center gap-5">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" />
                <span>Señal buena</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-amber-500" />
                <span>Señal regular</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full border-2 border-ink-400 bg-transparent" />
                <span>Sin conexión</span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {ultimaActualizacion && (
                <span className="text-[11px] text-ink-400 font-mono tabular hidden sm:inline-flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  <span>{ultimaActualizacion}</span>
                </span>
              )}

              <button
                type="button"
                onClick={() => setAutoSondeo((prev) => !prev)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                  autoSondeo
                    ? 'border-emerald-200 bg-emerald-50/70 text-emerald-800'
                    : 'border-ink-200 bg-white text-ink-600 hover:bg-ink-50'
                }`}
                title={
                  autoSondeo
                    ? 'Sondeo automático cada 20 segundos activo (clic para pausar)'
                    : 'Sondeo automático en pausa (clic para reanudar)'
                }
              >
                {autoSondeo ? (
                  <Pause className="w-3 h-3 text-emerald-700" />
                ) : (
                  <Play className="w-3 h-3 text-ink-500" />
                )}
                <span>{autoSondeo ? 'Auto 20s' : 'En pausa'}</span>
              </button>

              <button
                type="button"
                onClick={() => verificarSectorEnVivo(sectorSeleccionadoId)}
                disabled={verificandoEnVivo || !sectorSeleccionadoId}
                className="btn btn-secondary py-1 px-2.5 text-xs inline-flex items-center gap-1.5 cursor-pointer text-ink-700 hover:text-ink-900"
                title="Comprobar ARP/Ping en tiempo real en RouterOS"
              >
                <RefreshCw
                  className={`w-3.5 h-3.5 ${verificandoEnVivo ? 'animate-spin text-brand-600' : ''}`}
                />
                <span>{verificandoEnVivo ? 'Comprobando...' : 'Comprobar ahora'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Tooltip flotante en portal para detalles de AP */}
      {apTooltip &&
        createPortal(
          <div
            role="tooltip"
            style={{ top: `${apTooltip.top}px`, left: `${apTooltip.left}px` }}
            className="fixed -translate-y-full w-56 rounded-xl bg-white border border-ink-200 shadow-[var(--shadow-float)] p-3 z-[80] pointer-events-none text-left hidden sm:block animate-fade-in"
          >
            <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-ink-100">
              <span className="text-xs font-semibold text-ink-900 truncate">
                {apTooltip.sec.nombre}
              </span>
              <span
                className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border tabular ${
                  apTooltip.onlineSec > 0
                    ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                    : 'bg-ink-50 text-ink-600 border-ink-200'
                }`}
              >
                {apTooltip.onlineSec > 0 ? 'Activo' : 'Sin tráfico'}
              </span>
            </div>
            <div className="mt-2 space-y-1 text-[11px]">
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-500">IP Antena:</span>
                <span className="font-mono text-ink-900 tabular">
                  {apTooltip.sec.ip_antena || 'Sin IP'}
                </span>
              </div>
              <div className="flex items-start justify-between gap-2">
                <span className="text-ink-500 shrink-0">Ubicación:</span>
                <span className="text-ink-800 text-right truncate">
                  {apTooltip.sec.ubicacion || apTooltip.sec.frecuencia || 'Sin ubicación'}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-500">Conectados:</span>
                <span className="font-mono font-semibold text-ink-900 tabular">
                  {apTooltip.onlineSec} / {apTooltip.sec.total_clientes || 0}
                </span>
              </div>
            </div>
          </div>,
          document.body
        )}

      {/* Modal de autodetección física de equipos vecinos (MNDP / LLDP) */}
      <ModalEscanerVecinos
        open={modalVecinosAbierto}
        onClose={() => setModalVecinosAbierto(false)}
        routers={listaRouters}
        routerInicialId={!routerActivo?.esVirtual ? routerActivo?.id : null}
        onEquipoRegistrado={() => {
          cargarTopologiaBase();
          onRecargarTodo?.();
        }}
      />
    </div>
  );
}
