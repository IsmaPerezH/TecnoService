// Visor filtrado de la bitácora de eventos y auditoría del sistema.
import React, { useState, useEffect, useCallback } from 'react';
import {
  FileText,
  RefreshCw,
  Search,
  X,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import api from '../services/api';
import {
  PageHeader,
  EmptyState,
  ToastNotification,
  Skeleton,
} from '../components/ui';

const LIMITE_POR_PAGINA = 100;

// Formatea una fecha y hora corta al estilo dd/mm/aa hh:mm:ss.
function formatearHoraWinbox(valor) {
  if (!valor) return '—';
  const d = new Date(valor);
  if (Number.isNaN(d.getTime())) return String(valor);
  const dd = String(d.getDate()).padStart(2, '0');
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const yy = String(d.getFullYear()).slice(-2);
  const hh = String(d.getHours()).padStart(2, '0');
  const mi = String(d.getMinutes()).padStart(2, '0');
  const ss = String(d.getSeconds()).padStart(2, '0');
  return `${dd}/${mm}/${yy} ${hh}:${mi}:${ss}`;
}

// Asigna color visual según si la acción es crítica, advertencia o informativa.
function obtenerSeveridadWinbox(accion = '') {
  const txt = accion.toUpperCase();
  if (
    txt.includes('SUSPEND') ||
    txt.includes('ELIMIN') ||
    txt.includes('BAJA') ||
    txt.includes('CANCEL') ||
    txt.includes('ERROR') ||
    txt.includes('FALL')
  ) {
    return {
      rowText: 'text-red-800',
      topicText: 'text-red-700 font-semibold',
      nivel: 'critical',
    };
  }
  if (
    txt.includes('PROMESA') ||
    txt.includes('ACTUALIZ') ||
    txt.includes('EDIT') ||
    txt.includes('WARN')
  ) {
    return {
      rowText: 'text-amber-900',
      topicText: 'text-amber-700 font-semibold',
      nivel: 'warning',
    };
  }
  if (
    txt.includes('REACTIV') ||
    txt.includes('PAGO') ||
    txt.includes('CREAR') ||
    txt.includes('ACTIV')
  ) {
    return {
      rowText: 'text-emerald-900',
      topicText: 'text-emerald-700 font-semibold',
      nivel: 'info',
    };
  }
  return {
    rowText: 'text-ink-800',
    topicText: 'text-ink-600 font-medium',
    nivel: 'info',
  };
}

// Agrupa módulo, tabla y tipo de evento para mostrar etiquetas rápidas.
function obtenerTopicosWinbox(log) {
  const mod = String(log.modulo || 'sistema').toLowerCase();
  const tabla = String(log.referencia_tabla || '').toLowerCase();
  const accion = String(log.accion || '').toLowerCase();
  const parts = [mod];
  if (tabla && !parts.includes(tabla)) parts.push(tabla);
  if (accion.includes('suspend')) parts.push('corte');
  else if (accion.includes('reactiv')) parts.push('reconexion');
  else if (accion.includes('promesa')) parts.push('promesa');
  else if (accion.includes('reiniciar')) parts.push('sesion');
  return parts.join(', ');
}

// Convierte cualquier valor a texto breve para el resumen de cambios.
function formatearValorCorto(val) {
  if (val === null || val === undefined) return 'null';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

// Construye una línea legible con usuario, acción y campos modificados.
function construirMensajeWinbox(log) {
  const actor = log.usuario_username || log.usuario_nombre || `uid:${log.usuario_id}`;
  const accion = String(log.accion || '').toLowerCase();
  const ref = `${log.referencia_tabla}#${log.referencia_id}`;

  const ant = log.datos_anteriores && typeof log.datos_anteriores === 'object' ? log.datos_anteriores : {};
  const nvo = log.datos_nuevos && typeof log.datos_nuevos === 'object' ? log.datos_nuevos : {};
  const claves = Array.from(new Set([...Object.keys(ant), ...Object.keys(nvo)]));

  const cambios = [];
  for (const k of claves) {
    const tieneAnt = Object.prototype.hasOwnProperty.call(ant, k);
    const tieneNvo = Object.prototype.hasOwnProperty.call(nvo, k);
    if (tieneAnt && tieneNvo) {
      const va = formatearValorCorto(ant[k]);
      const vn = formatearValorCorto(nvo[k]);
      if (va !== vn) {
        cambios.push(`${k}: ${va} -> ${vn}`);
      } else {
        cambios.push(`${k}=${vn}`);
      }
    } else if (tieneNvo) {
      cambios.push(`${k}=${formatearValorCorto(nvo[k])}`);
    } else if (tieneAnt) {
      cambios.push(`${k}=${formatearValorCorto(ant[k])}`);
    }
  }

  const sufijoCambios = cambios.length > 0 ? ` (${cambios.join(', ')})` : '';
  const sufijoIp = log.ip_origen ? ` from ${log.ip_origen}` : '';
  return `${actor}: ${accion} on ${ref}${sufijoCambios}${sufijoIp}`;
}

// Formatea un objeto como texto JSON legible para el detalle del evento.
function formatearJson(obj) {
  if (!obj || (typeof obj === 'object' && Object.keys(obj).length === 0)) {
    return null;
  }
  try {
    return JSON.stringify(obj, null, 2);
  } catch {
    return String(obj);
  }
}

// Muestra la bitácora del sistema con filtros, paginación y detalle por evento.
export default function Logs() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [modulos, setModulos] = useState([]);
  const [acciones, setAcciones] = useState([]);

  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  const [buscar, setBuscar] = useState('');
  const [buscarAplicado, setBuscarAplicado] = useState('');
  const [modulo, setModulo] = useState('');
  const [accion, setAccion] = useState('');
  const [fechaDesde, setFechaDesde] = useState('');
  const [fechaHasta, setFechaHasta] = useState('');
  const [offset, setOffset] = useState(0);

  const [logSeleccionado, setLogSeleccionado] = useState(null);

  useEffect(() => {
    const t = setTimeout(() => {
      setOffset(0);
      setBuscarAplicado(buscar.trim());
    }, 280);
    return () => clearTimeout(t);
  }, [buscar]);

  // Consulta la página actual de registros aplicando los filtros activos.
  const cargarLogs = useCallback(async () => {
    try {
      setCargando(true);
      setError('');
      const params = {
        limite: LIMITE_POR_PAGINA,
        offset,
      };
      if (buscarAplicado) params.buscar = buscarAplicado;
      if (modulo) params.modulo = modulo;
      if (accion) params.accion = accion;
      if (fechaDesde) params.fecha_desde = fechaDesde;
      if (fechaHasta) params.fecha_hasta = fechaHasta;

      const res = await api.get('/logs', { params });
      const data = res.data || {};
      setItems(Array.isArray(data.items) ? data.items : []);
      setTotal(Number(data.total || 0));
      setModulos(Array.isArray(data.modulos) ? data.modulos : []);
      setAcciones(Array.isArray(data.acciones) ? data.acciones : []);
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudieron cargar los logs del sistema.');
    } finally {
      setCargando(false);
    }
  }, [offset, buscarAplicado, modulo, accion, fechaDesde, fechaHasta]);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarLogs();
    });
    return () => {
      activo = false;
    };
  }, [cargarLogs]);

  const hayFiltros = Boolean(buscar || modulo || accion || fechaDesde || fechaHasta);

  const limpiarFiltros = () => {
    setBuscar('');
    setBuscarAplicado('');
    setModulo('');
    setAccion('');
    setFechaDesde('');
    setFechaHasta('');
    setOffset(0);
  };

  const paginaActual = Math.floor(offset / LIMITE_POR_PAGINA) + 1;
  const totalPaginas = Math.max(1, Math.ceil(total / LIMITE_POR_PAGINA));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Logs"
        actions={
          <button
            type="button"
            onClick={cargarLogs}
            disabled={cargando}
            className="btn btn-secondary text-xs cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${cargando ? 'animate-spin' : ''}`} />
            <span>Actualizar</span>
          </button>
        }
      />

      {error && <ToastNotification type="error" message={error} onClose={() => setError('')} />}

      {/* Barra de filtros estilo consola */}
      <div className="card p-3 sm:p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-2.5 items-end">
          <div className="lg:col-span-4">
            <label className="label">Filtrar mensaje</label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-400" />
              <input
                type="text"
                value={buscar}
                onChange={(e) => setBuscar(e.target.value)}
                placeholder="usuario, tópico, tabla, ID o IP..."
                className="input pl-8 pr-8 text-xs h-8"
              />
              {buscar && (
                <button
                  type="button"
                  onClick={() => setBuscar('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 cursor-pointer"
                  aria-label="Limpiar búsqueda"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          <div className="lg:col-span-2">
            <label className="label">Tópico / Módulo</label>
            <select
              value={modulo}
              onChange={(e) => {
                setModulo(e.target.value);
                setOffset(0);
              }}
              className="input text-xs h-8"
            >
              <option value="">todos</option>
              {modulos.map((m) => (
                <option key={m} value={m}>
                  {m.toLowerCase()}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <label className="label">Acción</label>
            <select
              value={accion}
              onChange={(e) => {
                setAccion(e.target.value);
                setOffset(0);
              }}
              className="input text-xs h-8"
            >
              <option value="">todas</option>
              {acciones.map((a) => (
                <option key={a} value={a}>
                  {a.toLowerCase()}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <label className="label">Desde</label>
            <input
              type="date"
              value={fechaDesde}
              onChange={(e) => {
                setFechaDesde(e.target.value);
                setOffset(0);
              }}
              className="input text-xs h-8 tabular"
            />
          </div>

          <div className="lg:col-span-2 flex items-end gap-2">
            <div className="flex-1">
              <label className="label">Hasta</label>
              <input
                type="date"
                value={fechaHasta}
                onChange={(e) => {
                setFechaHasta(e.target.value);
                setOffset(0);
              }}
              className="input text-xs h-8 tabular"
            />
            </div>
            {hayFiltros && (
              <button
                type="button"
                onClick={limpiarFiltros}
                className="btn btn-secondary h-8 px-2.5 text-xs shrink-0 cursor-pointer"
              >
                Limpiar
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Tabla estilo WinBox */}
      <div className="card overflow-hidden">
        {cargando ? (
          <div role="status" aria-label="Cargando bitácora del sistema">
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left border-collapse text-[12px]">
                <thead className="bg-ink-100 border-b border-ink-200 select-none">
                  <tr>
                    <th className="py-1.5 px-3 text-[12px] font-medium text-ink-600 border-r border-ink-200 w-[145px] whitespace-nowrap">
                      Time
                    </th>
                    <th className="py-1.5 px-3 text-[12px] font-medium text-ink-600 border-r border-ink-200 w-[220px] whitespace-nowrap">
                      Topics
                    </th>
                    <th className="py-1.5 px-3 text-[12px] font-medium text-ink-600">
                      Message
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {Array.from({ length: 12 }).map((_, idx) => (
                    <tr key={idx} className="odd:bg-white even:bg-ink-50/40">
                      <td className="py-2 px-3 border-r border-ink-100">
                        <Skeleton className="h-3 w-28" />
                      </td>
                      <td className="py-2 px-3 border-r border-ink-100">
                        <Skeleton className={`h-3 ${idx % 2 === 0 ? 'w-32' : 'w-24'}`} />
                      </td>
                      <td className="py-2 px-3">
                        <Skeleton className={`h-3 ${idx % 3 === 0 ? 'w-4/5' : idx % 3 === 1 ? 'w-3/5' : 'w-2/3'}`} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="md:hidden divide-y divide-ink-100">
              {Array.from({ length: 8 }).map((_, idx) => (
                <div key={idx} className="p-3 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <Skeleton className="h-3 w-28" />
                    <Skeleton className="h-3 w-24" />
                  </div>
                  <Skeleton className="h-3 w-full" />
                </div>
              ))}
            </div>
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="Sin entradas en el log"
            description={
              hayFiltros
                ? 'No hay registros que coincidan con el filtro aplicado.'
                : 'Aún no existen eventos guardados en la bitácora.'
            }
            action={
              hayFiltros && (
                <button
                  type="button"
                  onClick={limpiarFiltros}
                  className="btn btn-secondary text-xs cursor-pointer"
                >
                  Limpiar filtros
                </button>
              )
            }
          />
        ) : (
          <>
            {/* Escritorio: columnas clásicas Time | Topics | Message */}
            <div className="hidden md:block overflow-x-auto max-h-[62vh] overflow-y-auto">
              <table className="w-full text-left border-collapse text-[12px]">
                <thead className="sticky top-0 z-10 bg-ink-100 border-b border-ink-200 select-none">
                  <tr>
                    <th className="py-1.5 px-3 text-[12px] font-medium text-ink-600 border-r border-ink-200 w-[145px] whitespace-nowrap">
                      Time
                    </th>
                    <th className="py-1.5 px-3 text-[12px] font-medium text-ink-600 border-r border-ink-200 w-[220px] whitespace-nowrap">
                      Topics
                    </th>
                    <th className="py-1.5 px-3 text-[12px] font-medium text-ink-600">
                      Message
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {items.map((log) => {
                    const sev = obtenerSeveridadWinbox(log.accion);
                    const activo = logSeleccionado?.id === log.id;
                    return (
                      <tr
                        key={log.id}
                        onClick={() => setLogSeleccionado(activo ? null : log)}
                        className={`cursor-pointer transition-colors ${
                          activo
                            ? 'bg-brand-50'
                            : 'odd:bg-white even:bg-ink-50/40 hover:bg-ink-100/70'
                        }`}
                      >
                        <td className="py-1.5 px-3 text-ink-500 whitespace-nowrap border-r border-ink-100 tabular">
                          {formatearHoraWinbox(log.fecha)}
                        </td>
                        <td
                          className={`py-1.5 px-3 whitespace-nowrap border-r border-ink-100 ${sev.topicText}`}
                        >
                          {obtenerTopicosWinbox(log)}
                        </td>
                        <td className={`py-1.5 px-3 break-words ${sev.rowText}`}>
                          {construirMensajeWinbox(log)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Móvil: líneas compactas tipo log */}
            <div className="md:hidden divide-y divide-ink-100 text-[12px]">
              {items.map((log) => {
                const sev = obtenerSeveridadWinbox(log.accion);
                const activo = logSeleccionado?.id === log.id;
                return (
                  <div
                    key={log.id}
                    onClick={() => setLogSeleccionado(activo ? null : log)}
                    className={`px-3 py-2 space-y-0.5 cursor-pointer ${
                      activo ? 'bg-brand-50' : 'odd:bg-white even:bg-ink-50/40'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="text-ink-500 tabular">
                        {formatearHoraWinbox(log.fecha)}
                      </span>
                      <span className={`truncate ${sev.topicText}`}>
                        {obtenerTopicosWinbox(log)}
                      </span>
                    </div>
                    <p className={`break-words leading-snug ${sev.rowText}`}>
                      {construirMensajeWinbox(log)}
                    </p>
                  </div>
                );
              })}
            </div>

            {/* Panel inspector inferior al seleccionar una línea (estilo Log Entry de WinBox) */}
            {logSeleccionado && (
              <div className="border-t border-ink-200 bg-ink-50 p-3 sm:p-4 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-ink-700">
                    <span>
                      <strong className="text-ink-900">#{logSeleccionado.id}</strong>
                    </span>
                    <span className="tabular-nums">
                      Time: {formatearHoraWinbox(logSeleccionado.fecha)}
                    </span>
                    <span>Topics: {obtenerTopicosWinbox(logSeleccionado)}</span>
                    <span>
                      User: {logSeleccionado.usuario_username || logSeleccionado.usuario_nombre || `uid:${logSeleccionado.usuario_id}`}
                    </span>
                    {logSeleccionado.ip_origen && (
                      <span className="tabular-nums">IP: {logSeleccionado.ip_origen}</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => setLogSeleccionado(null)}
                    className="btn btn-secondary py-0.5 px-2 text-[11px] cursor-pointer"
                  >
                    <X className="h-3 w-3" />
                    <span>Cerrar</span>
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <span className="text-[11px] font-medium text-ink-500 block mb-1">
                      Datos anteriores
                    </span>
                    {formatearJson(logSeleccionado.datos_anteriores) ? (
                      <pre className="p-2.5 rounded-lg bg-white border border-ink-200 font-mono text-[11px] text-ink-800 overflow-x-auto max-h-44">
                        {formatearJson(logSeleccionado.datos_anteriores)}
                      </pre>
                    ) : (
                      <div className="p-2.5 rounded-lg bg-white border border-ink-200 font-mono text-[11px] text-ink-400">
                        —
                      </div>
                    )}
                  </div>
                  <div>
                    <span className="text-[11px] font-medium text-ink-500 block mb-1">
                      Datos nuevos
                    </span>
                    {formatearJson(logSeleccionado.datos_nuevos) ? (
                      <pre className="p-2.5 rounded-lg bg-white border border-ink-200 font-mono text-[11px] text-ink-800 overflow-x-auto max-h-44">
                        {formatearJson(logSeleccionado.datos_nuevos)}
                      </pre>
                    ) : (
                      <div className="p-2.5 rounded-lg bg-white border border-ink-200 font-mono text-[11px] text-ink-400">
                        —
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Paginación */}
            {totalPaginas > 1 && (
              <div className="flex items-center justify-between border-t border-ink-200 bg-white px-3 py-2.5 text-xs text-ink-600">
                <span className="font-mono text-[11px] tabular-nums">
                  Página {paginaActual} de {totalPaginas}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setOffset((prev) => Math.max(0, prev - LIMITE_POR_PAGINA))}
                    disabled={offset === 0 || cargando}
                    className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    <span>Anterior</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setOffset((prev) => prev + LIMITE_POR_PAGINA)}
                    disabled={paginaActual >= totalPaginas || cargando}
                    className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                  >
                    <span>Siguiente</span>
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
