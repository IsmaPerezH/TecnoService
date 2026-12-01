// Historial de ventas en mostrador con reimpresion de nota y cancelacion.
import React, { useMemo } from 'react';
import {
  Search,
  RefreshCw,
  Printer,
  ChevronLeft,
  ChevronRight,
  ShoppingBag,
  XCircle,
} from 'lucide-react';
import { EmptyState, Badge, ToastNotification, Skeleton, SkeletonTableRows } from '../ui';
import { formatearFechaHora } from '../../utils/fechas';

const FILAS_HISTORIAL = 6;

// Muestra el historial paginado de ventas de mostrador con búsqueda, reimpresión y cancelación.
export default function TabHistorialVentas({
  ventas = [],
  cargando = false,
  buscar = '',
  onBuscarChange,
  pagina = 1,
  onPaginaChange,
  onRefrescar,
  onImprimirTicket,
  esAdmin = false,
  onCancelarVenta = null,
  errorHistorial = '',
  onDismissError = null,
}) {
  const ventasFiltradas = useMemo(() => {
    if (!buscar.trim()) return ventas;
    const term = buscar.toLowerCase().trim();
    return ventas.filter((v) => {
      const cli = v.nombre_comprador_snapshot?.toLowerCase() || '';
      const folio = (v.id || '').toString();
      return cli.includes(term) || folio.includes(term);
    });
  }, [ventas, buscar]);

  const totalPaginas = Math.max(1, Math.ceil(ventasFiltradas.length / FILAS_HISTORIAL));
  const ventasPaginadas = ventasFiltradas.slice(
    (pagina - 1) * FILAS_HISTORIAL,
    pagina * FILAS_HISTORIAL
  );

  return (
    <div className="card p-5 space-y-4">
      {errorHistorial && (
        <ToastNotification type="error" message={errorHistorial} onClose={onDismissError} />
      )}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-ink-100 pb-3">
        <div className="relative flex-1 w-full sm:max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-400" />
          <input
            type="text"
            placeholder="Buscar por folio o comprador..."
            value={buscar}
            onChange={(e) => {
              onBuscarChange(e.target.value);
              onPaginaChange(1);
            }}
            className="input pl-8 text-xs py-1.5 w-full"
          />
        </div>
        <button
          type="button"
          onClick={onRefrescar}
          disabled={cargando}
          className="btn btn-secondary text-xs flex items-center gap-1.5 cursor-pointer shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${cargando ? 'animate-spin' : ''}`} />
          <span>Actualizar</span>
        </button>
      </div>

      {cargando ? (
        <div role="status" aria-label="Cargando historial de ventas">
          <div className="space-y-2.5 md:hidden">
            {Array.from({ length: 5 }).map((_, idx) => (
              <div key={idx} className="rounded-xl border border-ink-200 bg-white p-3.5 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="space-y-1.5">
                    <Skeleton className="h-3.5 w-36" />
                    <Skeleton className="h-2.5 w-44" />
                  </div>
                  <Skeleton className="h-4 w-16" />
                </div>
                <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-100">
                  <Skeleton className="h-3 w-36" />
                  <Skeleton className="h-7 w-20 rounded-lg" />
                </div>
              </div>
            ))}
          </div>
          <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
            <table className="w-full table-fixed text-left text-xs">
              <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                <tr>
                  <th className="w-[10%] px-4 py-3">Ticket</th>
                  <th className="w-[18%] px-4 py-3">Fecha y Hora</th>
                  <th className="w-[20%] px-4 py-3">Comprador</th>
                  <th className="w-[22%] px-4 py-3">Artículos</th>
                  <th className="w-[10%] px-4 py-3">Método</th>
                  <th className="w-[10%] px-4 py-3 text-right">Total</th>
                  <th className="w-[10%] px-4 py-3 text-right">Acción</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                <SkeletonTableRows
                  rows={6}
                  columns={[
                    { type: 'mono-sm', tdClass: 'px-4 py-3.5' },
                    { type: 'mono', tdClass: 'px-4 py-3.5' },
                    { type: 'text', width: 'w-32', tdClass: 'px-4 py-3.5' },
                    { type: 'text', width: 'w-40', tdClass: 'px-4 py-3.5' },
                    { type: 'text', width: 'w-16', tdClass: 'px-4 py-3.5' },
                    { type: 'price-right', align: 'right', tdClass: 'px-4 py-3.5' },
                    { type: 'actions-2', align: 'right', tdClass: 'px-4 py-3.5' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        </div>
      ) : ventasPaginadas.length > 0 ? (
        <>
          <div className="space-y-2.5 md:hidden">
            {ventasPaginadas.map((v) => {
              const estaCancelada = v.estado === 'cancelada';
              return (
                <div
                  key={v.id}
                  className={`rounded-xl border border-ink-200 bg-white p-3.5 space-y-2 text-xs ${estaCancelada ? 'opacity-65' : ''}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="font-semibold text-ink-900 truncate">
                          {v.nombre_comprador_snapshot || 'Público en General'}
                        </p>
                        {estaCancelada && <Badge tone="bad">Cancelada</Badge>}
                      </div>
                      <p className="text-[11px] text-ink-500 mt-0.5 line-clamp-2">
                        {(v.detalles || []).map((d) => `${d.cantidad}x ${d.nombre_producto}`).join(', ') || '—'}
                      </p>
                    </div>
                    <span className={`font-mono font-bold tabular shrink-0 ${estaCancelada ? 'line-through text-ink-400' : 'text-ink-900'}`}>
                      ${parseFloat(v.total || 0).toFixed(2)}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-ink-100 text-[11px] text-ink-500">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      <span className="font-mono font-bold text-ink-800">#{v.id}</span>
                      <span>·</span>
                      <span>{formatearFechaHora(v.creado_en || v.fecha_venta)}</span>
                      <span>·</span>
                      <span className="capitalize text-ink-700">{v.metodo_pago || 'efectivo'}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => onImprimirTicket(v)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-ink-200 text-ink-700 hover:bg-ink-50 font-medium cursor-pointer"
                      >
                        <Printer className="w-3.5 h-3.5" />
                        <span>Ticket</span>
                      </button>
                      {esAdmin && onCancelarVenta && !estaCancelada && (
                        <button
                          type="button"
                          onClick={() => onCancelarVenta(v)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 font-medium cursor-pointer"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Cancelar</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
            <table className="w-full table-fixed text-left text-xs">
              <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                <tr>
                  <th className="w-[10%] px-4 py-3">Ticket</th>
                  <th className="w-[18%] px-4 py-3">Fecha y Hora</th>
                  <th className="w-[20%] px-4 py-3">Comprador</th>
                  <th className="w-[22%] px-4 py-3">Artículos</th>
                  <th className="w-[10%] px-4 py-3">Método</th>
                  <th className="w-[10%] px-4 py-3 text-right">Total</th>
                  <th className="w-[10%] px-4 py-3 text-right">Acción</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                {ventasPaginadas.map((v) => {
                  const estaCancelada = v.estado === 'cancelada';
                  return (
                    <tr key={v.id} className={`hover:bg-ink-50/50 transition-colors ${estaCancelada ? 'opacity-65' : ''}`}>
                      <td className="px-4 py-3.5 font-mono font-bold text-ink-900">
                        <div>#{v.id}</div>
                        {estaCancelada && <Badge tone="bad">Cancelada</Badge>}
                      </td>
                      <td className="px-4 py-3.5 text-ink-600">
                        {formatearFechaHora(v.creado_en || v.fecha_venta)}
                      </td>
                      <td className="px-4 py-3.5">
                        <p className="font-semibold text-ink-900 truncate">
                          {v.nombre_comprador_snapshot || 'Público en General'}
                        </p>
                      </td>
                      <td className="px-4 py-3.5 text-ink-700">
                        <div className="truncate text-[11px]">
                          {(v.detalles || []).map((d) => `${d.cantidad}x ${d.nombre_producto}`).join(', ') || '—'}
                        </div>
                      </td>
                      <td className="px-4 py-3.5 capitalize text-ink-700">
                        {v.metodo_pago || 'efectivo'}
                      </td>
                      <td className={`px-4 py-3.5 text-right font-mono font-bold tabular ${estaCancelada ? 'line-through text-ink-400' : 'text-ink-900'}`}>
                        ${parseFloat(v.total || 0).toFixed(2)}
                      </td>
                      <td className="px-4 py-3.5 text-right">
                        <div className="inline-flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => onImprimirTicket(v)}
                            className="p-1.5 text-ink-500 hover:text-ink-900 hover:bg-ink-100 rounded-lg transition-colors cursor-pointer"
                            title="Reimprimir Ticket de Venta"
                          >
                            <Printer className="w-4 h-4" />
                          </button>
                          {esAdmin && onCancelarVenta && !estaCancelada && (
                            <button
                              type="button"
                              onClick={() => onCancelarVenta(v)}
                              className="p-1.5 text-ink-500 hover:text-red-700 hover:bg-red-50 rounded-lg transition-colors cursor-pointer"
                              title="Cancelar venta y devolver stock"
                            >
                              <XCircle className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {totalPaginas > 1 && (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-ink-100 pt-3 text-xs text-ink-500">
              <span className="tabular">
                Mostrando {(pagina - 1) * FILAS_HISTORIAL + 1} a{' '}
                {Math.min(pagina * FILAS_HISTORIAL, ventasFiltradas.length)} de{' '}
                {ventasFiltradas.length} ventas
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={pagina === 1}
                  onClick={() => onPaginaChange((p) => Math.max(1, p - 1))}
                  className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  <span>Anterior</span>
                </button>
                <span className="tabular font-medium text-ink-700">
                  {pagina} / {totalPaginas}
                </span>
                <button
                  type="button"
                  disabled={pagina >= totalPaginas}
                  onClick={() => onPaginaChange((p) => Math.min(totalPaginas, p + 1))}
                  className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                >
                  <span>Siguiente</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="py-12">
          <EmptyState
            icon={ShoppingBag}
            title="No hay ventas registradas"
            description="Los tickets generados en mostrador aparecerán listados aquí."
          />
        </div>
      )}
    </div>
  );
}
