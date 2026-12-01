// Listado de vales de salida de bodega con impresion y cierre.
import React, { useMemo } from 'react';
import { Truck, Printer } from 'lucide-react';
import { EmptyState, FilterPills, Skeleton, SkeletonTableRows } from '../ui';

// Muestra los vales de salida pendientes y liquidados con búsqueda, impresión y cierre.
export default function TabValesSalida({
  vales = [],
  cargando = false,
  buscar = '',
  onBuscarChange,
  filtroEstado = 'todos',
  onFiltroEstadoChange,
  onImprimirVale,
  onLiquidarVale,
}) {
  const valesFiltrados = useMemo(() => {
    return vales.filter((v) => {
      const matchEstado = filtroEstado === 'todos' || v.estado === filtroEstado;
      const term = buscar.toLowerCase().trim();
      const matchSearch =
        !term ||
        v.folio?.toLowerCase().includes(term) ||
        v.nombre_tecnico?.toLowerCase().includes(term) ||
        v.motivo?.toLowerCase().includes(term);
      return matchEstado && matchSearch;
    });
  }, [vales, filtroEstado, buscar]);

  return (
    <div className="card p-5 space-y-4">
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-ink-100 pb-3">
        <div className="flex items-center gap-2 flex-1 w-full sm:max-w-md">
          <input
            type="text"
            aria-label="Buscar vale de salida"
            placeholder="Buscar por folio, técnico o motivo..."
            value={buscar}
            onChange={(e) => onBuscarChange(e.target.value)}
            className="input text-xs py-1.5 w-full"
          />
        </div>

        <FilterPills
          value={filtroEstado}
          onChange={onFiltroEstadoChange}
          options={[
            { id: 'todos', label: 'Todos los vales' },
            { id: 'pendiente', label: 'Pendientes', dot: 'bg-amber-500' },
            { id: 'liquidado', label: 'Liquidados', dot: 'bg-emerald-600' },
          ]}
        />
      </div>

      {cargando ? (
        <div role="status" aria-label="Cargando vales de salida">
          <div className="md:hidden divide-y divide-ink-100 rounded-xl border border-ink-200 bg-white">
            {Array.from({ length: 4 }).map((_, idx) => (
              <div key={idx} className="p-4 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <Skeleton className="h-3.5 w-20" />
                      <Skeleton className="h-3 w-20" />
                    </div>
                    <Skeleton className="h-4 w-36" />
                    <Skeleton className="h-3 w-44" />
                  </div>
                  <Skeleton className="h-5 w-20 rounded-md" />
                </div>
                <Skeleton className="h-3 w-56 max-w-full" />
                <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-ink-100">
                  <Skeleton className="h-8 w-24 rounded-lg" />
                  <Skeleton className="h-8 w-20 rounded-lg" />
                </div>
              </div>
            ))}
          </div>

          <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-ink-200 bg-ink-50 text-[11px] font-medium text-ink-500">
                <tr>
                  <th className="px-3 py-2.5">Folio</th>
                  <th className="px-3 py-2.5">Fecha</th>
                  <th className="px-3 py-2.5">Técnico</th>
                  <th className="px-3 py-2.5">Motivo / Destino</th>
                  <th className="px-3 py-2.5">Artículos Asignados</th>
                  <th className="px-3 py-2.5 text-center">Estado</th>
                  <th className="px-3 py-2.5 text-right w-36">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                <SkeletonTableRows
                  rows={5}
                  columns={[
                    { type: 'mono-sm', tdClass: 'px-3 py-3' },
                    { type: 'mono', tdClass: 'px-3 py-3' },
                    { type: 'text', width: 'w-32', tdClass: 'px-3 py-3' },
                    { type: 'text', width: 'w-40', tdClass: 'px-3 py-3' },
                    { type: 'text', width: 'w-44', tdClass: 'px-3 py-3' },
                    { type: 'badge-center', align: 'center', tdClass: 'px-3 py-3' },
                    { type: 'actions-2', align: 'right', tdClass: 'px-3 py-3' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        </div>
      ) : valesFiltrados.length === 0 ? (
        <div className="py-12">
          <EmptyState
            icon={Truck}
            title="No hay vales de salida registrados"
            description="Genera un vale para registrar equipos y materiales que los instaladores llevan a campo."
            action={
              (buscar || filtroEstado !== 'todos') && (
                <button
                  type="button"
                  onClick={() => {
                    onBuscarChange('');
                    onFiltroEstadoChange('todos');
                  }}
                  className="btn btn-secondary text-xs cursor-pointer"
                >
                  Limpiar filtros
                </button>
              )
            }
          />
        </div>
      ) : (
        <>
          {/* Vista móvil para técnicos en campo */}
          <div className="md:hidden divide-y divide-ink-100 rounded-xl border border-ink-200 bg-white">
            {valesFiltrados.map((v) => {
              const resumenArticulos =
                (v.detalles || [])
                  .map((d) => {
                    const ent = parseFloat(d.cantidad_entregada) || 0;
                    const usa = parseFloat(d.cantidad_utilizada) || 0;
                    const dev = parseFloat(d.cantidad_devuelta) || 0;
                    if (v.estado === 'pendiente') {
                      return `${d.nombre_producto} (${usa}/${ent} usados)`;
                    }
                    return `${d.nombre_producto} (${usa} inst · ${dev} dev)`;
                  })
                  .join(', ') || 'Sin artículos detallados';

              return (
                <div key={v.id} className="p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-bold text-ink-900">{v.folio}</span>
                        <span className="text-[11px] text-ink-500 tabular">
                          {v.fecha_salida ? new Date(v.fecha_salida).toLocaleDateString('es-MX') : '—'}
                        </span>
                      </div>
                      <p className="mt-1 font-semibold text-sm text-ink-900 truncate">
                        {v.nombre_tecnico}
                      </p>
                      <p className="text-[11px] text-ink-500 truncate">
                        {v.motivo || 'Salida de material'}
                      </p>
                    </div>

                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold shrink-0 ${
                        v.estado === 'pendiente'
                          ? 'bg-amber-100 text-amber-900 border border-amber-300'
                          : 'bg-emerald-100 text-emerald-900 border border-emerald-300'
                      }`}
                    >
                      {v.estado === 'pendiente' ? 'Pendiente' : 'Liquidado'}
                    </span>
                  </div>

                  <p className="text-[11px] text-ink-700 leading-relaxed">{resumenArticulos}</p>

                  <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-ink-100">
                    <button
                      type="button"
                      onClick={() => onImprimirVale(v.id)}
                      className="btn btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Printer className="w-3.5 h-3.5" />
                      <span>Imprimir</span>
                    </button>
                    {v.estado === 'pendiente' && (
                      <button
                        type="button"
                        onClick={() => onLiquidarVale(v)}
                        className="btn btn-success py-1.5 px-3 text-xs font-semibold cursor-pointer"
                      >
                        <span>Liquidar</span>
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Vista escritorio */}
          <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-ink-200 bg-ink-50 text-[11px] font-medium text-ink-500">
              <tr>
                <th className="px-3 py-2.5">Folio</th>
                <th className="px-3 py-2.5">Fecha</th>
                <th className="px-3 py-2.5">Técnico</th>
                <th className="px-3 py-2.5">Motivo / Destino</th>
                <th className="px-3 py-2.5">Artículos Asignados</th>
                <th className="px-3 py-2.5 text-center">Estado</th>
                <th className="px-3 py-2.5 text-right w-36">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 bg-white">
              {valesFiltrados.map((v) => (
                <tr key={v.id} className="hover:bg-ink-50/50">
                  <td className="px-3 py-3 font-mono font-bold text-ink-900">{v.folio}</td>
                  <td className="px-3 py-3 text-ink-600">
                    {v.fecha_salida ? new Date(v.fecha_salida).toLocaleDateString('es-MX') : '—'}
                  </td>
                  <td className="px-3 py-3 font-semibold text-ink-900">{v.nombre_tecnico}</td>
                  <td className="px-3 py-3 text-ink-600 truncate max-w-xs">
                    {v.motivo || 'Salida de material'}
                  </td>
                  <td className="px-3 py-3 text-ink-700">
                    <div className="max-w-xs truncate text-[11px]">
                      {(v.detalles || [])
                        .map((d) => {
                          const ent = parseFloat(d.cantidad_entregada) || 0;
                          const usa = parseFloat(d.cantidad_utilizada) || 0;
                          const dev = parseFloat(d.cantidad_devuelta) || 0;
                          if (v.estado === 'pendiente') {
                            return `${d.nombre_producto} (${usa}/${ent} usados)`;
                          }
                          return `${d.nombre_producto} (${usa} inst · ${dev} dev)`;
                        })
                        .join(', ') || '—'}
                    </div>
                  </td>
                  <td className="px-3 py-3 text-center">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        v.estado === 'pendiente'
                          ? 'bg-amber-100 text-amber-900 border border-amber-300'
                          : 'bg-emerald-100 text-emerald-900 border border-emerald-300'
                      }`}
                    >
                      {v.estado === 'pendiente' ? 'Pendiente' : 'Liquidado'}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => onImprimirVale(v.id)}
                        className="p-1.5 text-ink-500 hover:text-ink-900 hover:bg-ink-100 rounded cursor-pointer"
                        title="Imprimir Vale para Firma del Técnico"
                      >
                        <Printer className="w-3.5 h-3.5" />
                      </button>
                      {v.estado === 'pendiente' && (
                        <button
                          type="button"
                          onClick={() => onLiquidarVale(v)}
                          className="btn btn-success py-1 px-2.5 text-[11px] font-semibold cursor-pointer"
                        >
                          <span>Liquidar</span>
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </>
      )}
    </div>
  );
}
