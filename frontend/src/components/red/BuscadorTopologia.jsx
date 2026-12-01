// Buscador de clientes dentro del sector activo o en toda la red.
import React, { useState, useEffect, useRef } from 'react';
import { Search, X } from 'lucide-react';
import { Skeleton } from '../ui';

// Buscador desplegable con navegación por teclado para ubicar clientes en el diagrama de red.
export default function BuscadorTopologia({
  refBuscador,
  inputBusquedaRef,
  busquedaCliente,
  onBusquedaChange,
  dropdownAbierto,
  setDropdownAbierto,
  modoBuscador,
  setModoBuscador,
  avisoBuscador,
  setAvisoBuscador,
  sectorActivoBase,
  buscandoRed,
  clientesRed,
  clientesSectorDropdown,
  mapaSectores,
  onSeleccionarCliente,
}) {
  const [indiceActivo, setIndiceActivo] = useState(0);
  const itemsRef = useRef([]);

  const listaActiva = modoBuscador === 'red' ? clientesRed : clientesSectorDropdown;

  useEffect(() => {
    if (indiceActivo >= 0 && itemsRef.current[indiceActivo]) {
      itemsRef.current[indiceActivo].scrollIntoView({ block: 'nearest' });
    }
  }, [indiceActivo]);

  // Permite recorrer los resultados con flechas, elegir con Enter o cerrar con Escape.
  const alTecla = (e) => {
    if (e.key === 'Escape') {
      if (dropdownAbierto) {
        e.preventDefault();
        setDropdownAbierto(false);
      }
      return;
    }

    if (!listaActiva || listaActiva.length === 0) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!dropdownAbierto) setDropdownAbierto(true);
      setIndiceActivo((prev) => (prev < listaActiva.length - 1 ? prev + 1 : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (!dropdownAbierto) setDropdownAbierto(true);
      setIndiceActivo((prev) => (prev > 0 ? prev - 1 : listaActiva.length - 1));
    } else if (e.key === 'Enter' && dropdownAbierto) {
      e.preventDefault();
      const idx = indiceActivo >= 0 && indiceActivo < listaActiva.length ? indiceActivo : 0;
      const item = listaActiva[idx];
      if (item) {
        onSeleccionarCliente(item, modoBuscador === 'red');
      }
    }
  };

  return (
    <div ref={refBuscador} className="relative w-full sm:w-auto">
      <div className="relative flex items-center">
        <Search className="w-3.5 h-3.5 text-ink-400 absolute left-2.5 pointer-events-none" />
        <input
          ref={inputBusquedaRef}
          type="text"
          role="combobox"
          aria-expanded={dropdownAbierto}
          aria-controls="topologia-lista-resultados"
          aria-autocomplete="list"
          aria-label="Buscar cliente o IP en la topología"
          value={busquedaCliente}
          onFocus={() => {
            setAvisoBuscador('');
            setIndiceActivo(0);
            setDropdownAbierto(true);
          }}
          onChange={(e) => {
            onBusquedaChange(e.target.value);
            setAvisoBuscador('');
            setIndiceActivo(0);
            setDropdownAbierto(true);
          }}
          onKeyDown={alTecla}
          placeholder="Buscar cliente o IP..."
          className="input pl-8 pr-7 py-1.5 text-xs w-full sm:w-64 h-9 bg-white"
        />
        {busquedaCliente && (
          <button
            type="button"
            onClick={() => {
              onBusquedaChange('');
              setIndiceActivo(0);
              inputBusquedaRef.current?.focus();
            }}
            className="absolute right-2 text-ink-400 hover:text-ink-700 cursor-pointer"
            title="Limpiar búsqueda"
            aria-label="Limpiar búsqueda"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {dropdownAbierto && (
        <div className="absolute left-0 right-0 sm:left-auto sm:right-0 sm:w-96 top-full mt-1.5 rounded-xl bg-white border border-ink-200 shadow-[var(--shadow-float)] z-50 overflow-hidden animate-scale-in">
          <div className="flex items-center justify-between gap-2 px-3 py-2 bg-ink-50/70 border-b border-ink-100">
            <div className="inline-flex items-center gap-0.5 rounded-lg border border-ink-200 bg-ink-50 p-0.5">
              <button
                type="button"
                onClick={() => {
                  setModoBuscador('red');
                  setIndiceActivo(0);
                  setAvisoBuscador('');
                }}
                className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors cursor-pointer ${
                  modoBuscador === 'red'
                    ? 'bg-white text-ink-900 shadow-2xs font-semibold'
                    : 'text-ink-600 hover:text-ink-900'
                }`}
              >
                Toda la red
              </button>
              {sectorActivoBase && (
                <button
                  type="button"
                  onClick={() => {
                    setModoBuscador('sector');
                    setIndiceActivo(0);
                    setAvisoBuscador('');
                  }}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors cursor-pointer max-w-[160px] truncate ${
                    modoBuscador === 'sector'
                      ? 'bg-white text-ink-900 shadow-2xs font-semibold'
                      : 'text-ink-600 hover:text-ink-900'
                  }`}
                >
                  {sectorActivoBase.nombre}
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={() => setDropdownAbierto(false)}
              className="grid h-6 w-6 place-items-center rounded-md text-ink-400 hover:text-ink-700 hover:bg-ink-100 cursor-pointer"
              title="Cerrar lista"
              aria-label="Cerrar buscador de topología"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>

          {avisoBuscador && (
            <div role="alert" className="px-3 py-2 text-[11px] text-amber-900 bg-amber-50 border-b border-amber-200">
              {avisoBuscador}
            </div>
          )}

          <div
            id="topologia-lista-resultados"
            role="listbox"
            className="max-h-72 overflow-y-auto divide-y divide-ink-100"
          >
            {modoBuscador === 'red' ? (
              buscandoRed ? (
                <div className="p-3 space-y-2.5">
                  {[0, 1, 2, 3].map((i) => (
                    <div key={i} className="flex items-center justify-between gap-3 py-1">
                      <div className="space-y-1.5">
                        <Skeleton className="h-3.5 w-36" />
                        <Skeleton className="h-3 w-48" />
                      </div>
                      <Skeleton className="h-3.5 w-12" />
                    </div>
                  ))}
                </div>
              ) : clientesRed.length === 0 ? (
                <div className="py-6 text-center text-xs text-ink-500">
                  Sin resultados para &quot;{busquedaCliente || 'internet'}&quot;
                </div>
              ) : (
                clientesRed.map((c, idx) => {
                  const infoSec = c.sector_id ? mapaSectores[c.sector_id] : null;
                  const estaActivo = c.estado === 'activo';
                  const esResaltado = indiceActivo === idx;
                  return (
                    <button
                      key={c.id}
                      ref={(el) => {
                        itemsRef.current[idx] = el;
                      }}
                      type="button"
                      role="option"
                      aria-selected={esResaltado}
                      onMouseEnter={() => setIndiceActivo(idx)}
                      onClick={() => onSeleccionarCliente(c, true)}
                      className={`w-full text-left flex items-center justify-between gap-2.5 px-3 py-2 text-xs transition-colors cursor-pointer ${
                        esResaltado ? 'bg-brand-50/70' : 'hover:bg-ink-50'
                      }`}
                    >
                      <div className="flex items-center gap-2 min-w-0 flex-1">
                        <span
                          className={`h-2 w-2 rounded-full shrink-0 ${
                            estaActivo ? 'bg-emerald-600' : 'bg-amber-500'
                          }`}
                        />
                        <div className="min-w-0">
                          <div className="font-medium text-ink-900 truncate">
                            {c.nombre_completo}
                          </div>
                          <div className="text-[11px] text-ink-500 truncate">
                            <span className="font-mono tabular">{c.ip_asignada || 'Sin IP'}</span>
                            {infoSec ? (
                              <span>
                                {' '}
                                · {infoSec.routerNombre} / {infoSec.sector.nombre}
                              </span>
                            ) : (
                              <span className="text-amber-700"> · Sin AP asignado</span>
                            )}
                          </div>
                        </div>
                      </div>
                      <span className="text-[11px] font-medium text-brand-600 shrink-0">
                        {infoSec ? 'Ubicar' : '—'}
                      </span>
                    </button>
                  );
                })
              )
            ) : clientesSectorDropdown.length === 0 ? (
              <div className="py-6 text-center text-xs text-ink-500">
                Sin clientes en este filtro
              </div>
            ) : (
              clientesSectorDropdown.map((c, idx) => {
                const esResaltado = indiceActivo === idx;
                return (
                  <button
                    key={c.id}
                    ref={(el) => {
                      itemsRef.current[idx] = el;
                    }}
                    type="button"
                    role="option"
                    aria-selected={esResaltado}
                    onMouseEnter={() => setIndiceActivo(idx)}
                    onClick={() => onSeleccionarCliente(c, false)}
                    className={`w-full text-left flex items-center justify-between gap-2.5 px-3 py-2 text-xs transition-colors cursor-pointer ${
                      esResaltado ? 'bg-brand-50/70' : 'hover:bg-ink-50'
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      {c.en_linea ? (
                        <span
                          className={`h-2 w-2 rounded-full shrink-0 ${
                            c.estadoSenal === 'buena' ? 'bg-emerald-600' : 'bg-amber-500'
                          }`}
                        />
                      ) : (
                        <span className="h-2 w-2 rounded-full border-2 border-ink-400 bg-transparent shrink-0" />
                      )}
                      <div className="min-w-0">
                        <div className="font-medium text-ink-900 truncate">{c.nombre}</div>
                        <div className="text-[11px] text-ink-500">
                          <span className="font-mono tabular">{c.ip || 'Sin IP'}</span> ·{' '}
                          {c.plan || 'Sin plan'}
                        </div>
                      </div>
                    </div>
                    <div className="text-right shrink-0 font-mono text-[11px] tabular">
                      {c.en_linea ? (
                        <span className="text-emerald-700 font-medium">
                          {c.senalDbm ? `${c.senalDbm} dBm` : 'En línea'}
                        </span>
                      ) : (
                        <span className="text-ink-400">Sin conexión</span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
