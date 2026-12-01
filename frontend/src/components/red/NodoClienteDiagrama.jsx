// Tarjeta individual de cada cliente dentro del diagrama de topologia.
import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { X } from 'lucide-react';

// Muestra un cliente como rama del diagrama con su estado de señal y tarjeta flotante de resumen.
export default function NodoClienteDiagrama({
  cliente,
  resaltado = false,
  nodoRef,
  onQuitarEnfoque = null,
}) {
  const [tooltipPos, setTooltipPos] = useState(null);

  const mostrarTooltip = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    setTooltipPos({
      top: Math.max(12, rect.top - 8),
      left: Math.max(16, Math.min(window.innerWidth - 240, rect.left + rect.width / 2 - 112)),
    });
  };

  const ocultarTooltip = () => setTooltipPos(null);

  return (
    <div
      ref={nodoRef}
      onMouseEnter={mostrarTooltip}
      onMouseLeave={ocultarTooltip}
      className="relative flex items-center gap-1"
    >
      <Link
        to={`/clientes/${cliente.id}`}
        onClick={ocultarTooltip}
        onFocus={mostrarTooltip}
        onBlur={ocultarTooltip}
        className={`flex items-center justify-between gap-2 transition-all py-1.5 px-2.5 -mx-1 rounded-lg border flex-1 min-w-0 ${
          resaltado
            ? 'border-brand-500 bg-brand-50/75 ring-1 ring-brand-500/20'
            : 'border-transparent hover:border-ink-200 hover:bg-ink-50/90'
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          {cliente.en_linea ? (
            <span
              className={`h-2.5 w-2.5 rounded-full shrink-0 ${
                cliente.estadoSenal === 'buena' ? 'bg-emerald-600' : 'bg-amber-500'
              }`}
              aria-hidden="true"
            />
          ) : (
            <span
              className="h-2.5 w-2.5 rounded-full border-2 border-ink-400 bg-transparent shrink-0"
              aria-hidden="true"
            />
          )}
          <span
            className={`text-xs truncate transition-colors ${
              cliente.en_linea || resaltado
                ? 'font-semibold text-ink-900 hover:text-brand-600'
                : 'font-normal text-ink-500 hover:text-ink-800'
            }`}
          >
            {cliente.nombre}
          </span>
        </div>

        <span className="font-mono text-[10px] text-ink-400 tabular shrink-0">
          {cliente.en_linea && cliente.senalDbm
            ? `${cliente.senalDbm}dBm`
            : cliente.en_linea && cliente.latencia_ms != null
            ? `${cliente.latencia_ms}ms`
            : cliente.ip
            ? `.${String(cliente.ip).split('.').pop()}`
            : ''}
        </span>
      </Link>

      {onQuitarEnfoque && (
        <button
          type="button"
          onClick={onQuitarEnfoque}
          className="grid h-6 w-6 place-items-center rounded-md text-ink-400 hover:text-ink-700 hover:bg-ink-100 cursor-pointer shrink-0"
          title="Quitar enfoque"
          aria-label="Quitar enfoque del cliente"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      )}

      {tooltipPos &&
        createPortal(
          <div
            role="tooltip"
            style={{ top: `${tooltipPos.top}px`, left: `${tooltipPos.left}px` }}
            className="fixed -translate-y-full w-56 rounded-xl bg-white border border-ink-200 shadow-[var(--shadow-float)] p-3 z-[80] pointer-events-none text-left hidden sm:block animate-fade-in"
          >
            <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-ink-100">
              <span className="text-xs font-semibold text-ink-900 truncate">{cliente.nombre}</span>
              <span
                className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border shrink-0 ${
                  cliente.en_linea
                    ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                    : 'bg-ink-50 text-ink-600 border-ink-200'
                }`}
              >
                {cliente.en_linea ? 'En línea' : 'Sin conexión'}
              </span>
            </div>
            <div className="mt-2 space-y-1 text-[11px]">
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-500">IP:</span>
                <span className="font-mono text-ink-900 tabular">{cliente.ip || 'Sin IP'}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-500">Plan:</span>
                <span className="text-ink-800 truncate">{cliente.plan || 'Sin plan'}</span>
              </div>
              {cliente.en_linea && (
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ink-500">Telemetría:</span>
                  <span className="font-mono text-ink-900 tabular">
                    {cliente.latencia_ms != null ? `${cliente.latencia_ms} ms` : 'ARP'}
                    {cliente.senalDbm ? ` · ${cliente.senalDbm} dBm` : ''}
                  </span>
                </div>
              )}
            </div>
            <p className="mt-2 pt-1.5 border-t border-ink-100 text-[10px] text-brand-600 font-medium">
              Clic para abrir ficha del cliente
            </p>
          </div>,
          document.body
        )}
    </div>
  );
}
