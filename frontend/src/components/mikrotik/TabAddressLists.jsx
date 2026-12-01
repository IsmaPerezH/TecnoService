// Tabla y filtros de listas de firewall y cortes activos en MikroTik.
import React from 'react';
import { Search, X, Plus, CheckCircle2, Copy, Check } from 'lucide-react';
import { EmptyState } from '../ui';

// Tabla filtrable de direcciones IP en las listas de firewall del router con opción para retirar o reactivar.
export default function TabAddressLists({
  busquedaMorosos,
  onBusquedaChange,
  filtroListaFirewall,
  onFiltroListaChange,
  listas = [],
  entradasFirewall = [],
  entradasFiltradas = [],
  actionLoading,
  copiadoIp,
  onCopiarIp,
  onAbrirModalAgregar,
  onEliminarEntrada,
}) {
  return (
    <div className="space-y-4 animate-fade-in">
      <div className="card p-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-col sm:flex-row sm:items-center gap-2.5 flex-1">
            <div className="relative flex-1 max-w-md">
              <input
                type="text"
                value={busquedaMorosos}
                onChange={(e) => onBusquedaChange(e.target.value)}
                placeholder="Buscar IP, nombre de lista o comentario..."
                className="input pl-9 text-xs"
              />
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-500" />
              {busquedaMorosos && (
                <button
                  type="button"
                  onClick={() => onBusquedaChange('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-500 hover:text-ink-600"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            <select
              value={filtroListaFirewall}
              onChange={(e) => onFiltroListaChange(e.target.value)}
              className="select text-xs py-2 sm:w-56"
            >
              <option value="todas">Todas las Address Lists</option>
              {listas.map((l) => (
                <option key={l.nombre} value={l.nombre}>
                  Lista: {l.nombre}
                </option>
              ))}
              {!listas.some((l) => l.nombre === 'morosos') && (
                <option value="morosos">Lista: morosos</option>
              )}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <button type="button" onClick={onAbrirModalAgregar} className="btn btn-primary text-xs">
              <Plus className="h-3.5 w-3.5" />
              <span>Agregar IP a Address List</span>
            </button>
          </div>
        </div>
      </div>

      <div className="card overflow-hidden">
        {entradasFiltradas.length === 0 ? (
          <EmptyState
            icon={CheckCircle2}
            title={
              entradasFirewall.length === 0
                ? 'Sin registros en Address Lists'
                : 'Sin resultados para este filtro'
            }
            description={
              entradasFirewall.length === 0
                ? 'No hay direcciones IP registradas en /ip/firewall/address-list en este router.'
                : 'No se encontraron direcciones que coincidan con la lista o búsqueda seleccionada.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-4 py-3">
                    Address List
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Dirección IPv4 / Subred
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Motivo / Comentario
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Creación
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    Acción
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {entradasFiltradas.map((entry) => {
                  const esCorte =
                    entry.list?.toLowerCase().includes('moroso') ||
                    entry.list?.toLowerCase().includes('corte') ||
                    entry.list?.toLowerCase().includes('suspend');
                  return (
                    <tr
                      key={entry.id || `${entry.list}-${entry.address}`}
                      className="hover:bg-ink-50/70 transition-colors"
                    >
                      <td className="px-4 py-3 font-mono font-semibold">
                        <span className={esCorte ? 'text-red-700' : 'text-ink-900'}>
                          {entry.list}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span
                            className={`font-mono font-semibold tabular-nums ${
                              esCorte ? 'text-red-700' : 'text-ink-900'
                            }`}
                          >
                            {entry.address}
                          </span>
                          <button
                            type="button"
                            onClick={() => onCopiarIp(entry.address)}
                            className="text-ink-500 hover:text-ink-600 p-0.5 cursor-pointer"
                            title="Copiar IP"
                          >
                            {copiadoIp === entry.address ? (
                              <Check className="h-3 w-3 text-emerald-600" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                          </button>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-ink-600">{entry.comment || '—'}</td>
                      <td className="px-4 py-3 font-mono text-[11px] text-ink-500 tabular-nums">
                        {entry.creado || '—'}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => onEliminarEntrada(entry)}
                          disabled={actionLoading}
                          className="btn btn-secondary text-xs text-emerald-700 hover:bg-emerald-50 hover:border-emerald-200"
                          title={`Retirar ${entry.address} de la lista ${entry.list}`}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          <span>{esCorte ? 'Reactivar' : 'Retirar'}</span>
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
  );
}
