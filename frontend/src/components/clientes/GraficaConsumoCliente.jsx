// Gráfica de historial de consumo del cliente (En vivo, 24h, 7d y 30d) con descarga y subida.
import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Activity, RefreshCw, ArrowDown, ArrowUp } from 'lucide-react';
import api from '../../services/api';
import { FilterPills, Skeleton } from '../ui';

const OPCIONES_PERIODO = [
  { id: 'vivo', label: 'En vivo' },
  { id: '24h', label: '24 h' },
  { id: '7d', label: '7 días' },
  { id: '30d', label: '30 días' },
];

const MAX_PUNTOS_VIVO = 30;

function formatearVolumen(gb) {
  const num = Number(gb || 0);
  if (num < 1) {
    return `${Math.round(num * 1024)} MB`;
  }
  return `${num.toFixed(2)} GB`;
}

export default function GraficaConsumoCliente({ clienteId, traficoEnVivo }) {
  const [periodo, setPeriodo] = useState('vivo');
  const [cargando, setCargando] = useState(false);
  const [muestreando, setMuestreando] = useState(false);
  const [datos, setDatos] = useState(null);
  const [serieVivo, setSerieVivo] = useState([]);
  const [puntoActivo, setPuntoActivo] = useState(null);

  // Acumula las lecturas en tiempo real mientras se observa la ficha del cliente
  useEffect(() => {
    if (!traficoEnVivo) return;
    let activo = true;
    const hora = new Date().toLocaleTimeString('es-MX', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
    const punto = {
      etiqueta: hora,
      bajada_mbps: Number(traficoEnVivo.bajada_mbps || 0),
      subida_mbps: Number(traficoEnVivo.subida_mbps || 0),
      bajada_mb: null,
      subida_mb: null,
    };
    queueMicrotask(() => {
      if (!activo) return;
      setSerieVivo((prev) => [...prev.slice(-(MAX_PUNTOS_VIVO - 1)), punto]);
    });
    return () => {
      activo = false;
    };
  }, [traficoEnVivo]);

  const cargarHistorial = useCallback(
    async (rango = periodo) => {
      if (!clienteId || rango === 'vivo') return;
      setCargando(true);
      try {
        const res = await api.get(`/mikrotik/clientes/${clienteId}/consumo`, {
          params: { periodo: rango },
        });
        setDatos(res.data || null);
      } catch {
        setDatos(null);
      } finally {
        setCargando(false);
      }
    },
    [clienteId, periodo]
  );

  useEffect(() => {
    if (periodo === 'vivo') return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) {
        setPuntoActivo(null);
        cargarHistorial(periodo);
      }
    });
    return () => {
      activo = false;
    };
  }, [periodo, cargarHistorial]);

  const tomarMuestra = async () => {
    if (!clienteId || muestreando) return;
    setMuestreando(true);
    try {
      await api.post(`/mikrotik/clientes/${clienteId}/consumo/muestrear`);
      if (periodo !== 'vivo') {
        await cargarHistorial(periodo);
      }
    } catch {
      // Silencioso si el router no responde en ese instante
    } finally {
      setMuestreando(false);
    }
  };

  const serie = useMemo(
    () => (periodo === 'vivo' ? serieVivo : datos?.serie || []),
    [periodo, serieVivo, datos]
  );

  const resumen = datos?.resumen;

  // Cálculo de geometría SVG (viewBox 760 x 210)
  const W = 760;
  const H = 210;
  const padL = 42;
  const padR = 14;
  const padT = 16;
  const padB = 28;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const maxMbps = useMemo(() => {
    let m = 1;
    for (const p of serie) {
      if (p.bajada_mbps > m) m = p.bajada_mbps;
      if (p.subida_mbps > m) m = p.subida_mbps;
    }
    return Math.ceil(m * 1.15);
  }, [serie]);

  const puntos = useMemo(() => {
    if (!serie.length) return [];
    const n = serie.length;
    return serie.map((p, idx) => {
      const x = n === 1 ? padL + plotW / 2 : padL + (idx / (n - 1)) * plotW;
      const yBaj = padT + plotH - (p.bajada_mbps / maxMbps) * plotH;
      const ySub = padT + plotH - (p.subida_mbps / maxMbps) * plotH;
      return { ...p, x, yBaj, ySub, idx };
    });
  }, [serie, maxMbps, plotW, plotH]);

  const pathBaj = useMemo(() => {
    if (puntos.length === 0) return '';
    return puntos.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.yBaj.toFixed(1)}`).join(' ');
  }, [puntos]);

  const areaBaj = useMemo(() => {
    if (puntos.length < 2) return '';
    const base = (padT + plotH).toFixed(1);
    return `${pathBaj} L${puntos[puntos.length - 1].x.toFixed(1)},${base} L${puntos[0].x.toFixed(1)},${base} Z`;
  }, [pathBaj, puntos, plotH]);

  const pathSub = useMemo(() => {
    if (puntos.length === 0) return '';
    return puntos.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.ySub.toFixed(1)}`).join(' ');
  }, [puntos]);

  const seleccionado =
    puntoActivo != null && puntos[puntoActivo]
      ? puntos[puntoActivo]
      : puntos.length > 0
      ? puntos[puntos.length - 1]
      : null;

  const ticksY = [0, 0.5, 1].map((frac) => ({
    y: padT + plotH - frac * plotH,
    label: `${Math.round(maxMbps * frac)}M`,
  }));

  const indicesX = useMemo(() => {
    if (puntos.length <= 1) return puntos.length === 1 ? [0] : [];
    const paso = Math.max(1, Math.floor((puntos.length - 1) / 5));
    const res = [];
    for (let i = 0; i < puntos.length; i += paso) res.push(i);
    if (res[res.length - 1] !== puntos.length - 1) res.push(puntos.length - 1);
    return res;
  }, [puntos]);

  return (
    <div className="card p-5 bg-white border border-ink-200 space-y-4">
      {/* Encabezado y selector de rango */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-ink-100 pb-3">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-ink-400" />
          <h3 className="text-sm font-semibold text-ink-900">Historial de consumo</h3>
          {periodo === 'vivo' && (
            <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Tiempo real
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <FilterPills value={periodo} onChange={setPeriodo} options={OPCIONES_PERIODO} />
          {periodo !== 'vivo' && (
            <button
              type="button"
              onClick={tomarMuestra}
              disabled={muestreando}
              className="btn btn-secondary py-1 px-2.5 text-xs inline-flex items-center gap-1.5 cursor-pointer"
              title="Guardar una lectura actual del router ahora"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${muestreando ? 'animate-spin' : ''}`} />
              <span>Muestrear</span>
            </button>
          )}
        </div>
      </div>

      {/* Métricas de resumen */}
      {periodo === 'vivo' ? (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Descarga actual</span>
            <span className="font-mono text-sm font-bold text-brand-700 tabular">
              {Number(traficoEnVivo?.bajada_mbps || 0).toFixed(2)} Mbps
            </span>
          </div>
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Subida actual</span>
            <span className="font-mono text-sm font-bold text-emerald-700 tabular">
              {Number(traficoEnVivo?.subida_mbps || 0).toFixed(2)} Mbps
            </span>
          </div>
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Pico en sesión</span>
            <span className="font-mono text-sm font-bold text-ink-900 tabular">
              {Math.max(0, ...serieVivo.map((p) => p.bajada_mbps)).toFixed(2)} Mbps
            </span>
          </div>
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Límite del plan</span>
            <span className="font-mono text-sm font-bold text-ink-800 tabular">
              {traficoEnVivo?.limite_max || '—'}
            </span>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Consumo total</span>
            <span className="font-mono text-sm font-bold text-ink-900 tabular">
              {formatearVolumen(resumen?.total_gb)}
            </span>
          </div>
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Descarga</span>
            <span className="font-mono text-sm font-bold text-brand-700 tabular">
              {formatearVolumen(resumen?.bajada_gb)}
            </span>
          </div>
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Subida</span>
            <span className="font-mono text-sm font-bold text-emerald-700 tabular">
              {formatearVolumen(resumen?.subida_gb)}
            </span>
          </div>
          <div className="rounded-lg border border-ink-200 bg-ink-50/50 px-3 py-2.5">
            <span className="text-[11px] text-ink-500 block">Pico descarga</span>
            <span className="font-mono text-sm font-bold text-ink-900 tabular">
              {Number(resumen?.pico_bajada_mbps || 0).toFixed(2)} Mbps
            </span>
          </div>
        </div>
      )}

      {/* Leyenda y lectura del punto seleccionado */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-500">
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5 font-medium text-ink-700">
            <span className="h-2 w-2 rounded-full bg-brand-600" />
            Descarga (Mbps)
          </span>
          <span className="inline-flex items-center gap-1.5 font-medium text-ink-700">
            <span className="h-2 w-2 rounded-full bg-emerald-600" />
            Subida (Mbps)
          </span>
        </div>

        {seleccionado && (
          <div className="flex flex-wrap items-center gap-3 font-mono tabular text-ink-700">
            <span className="text-ink-500">{seleccionado.etiqueta}</span>
            <span className="inline-flex items-center gap-0.5 font-semibold text-brand-700">
              <ArrowDown className="h-3 w-3" />
              {seleccionado.bajada_mbps.toFixed(2)} Mbps
            </span>
            <span className="inline-flex items-center gap-0.5 font-semibold text-emerald-700">
              <ArrowUp className="h-3 w-3" />
              {seleccionado.subida_mbps.toFixed(2)} Mbps
            </span>
            {seleccionado.bajada_mb != null && (
              <span className="text-ink-500">
                ({(seleccionado.bajada_mb + seleccionado.subida_mb).toFixed(1)} MB)
              </span>
            )}
          </div>
        )}
      </div>

      {/* Área de gráfica */}
      {cargando ? (
        <Skeleton className="h-[210px] w-full rounded-lg" />
      ) : puntos.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-ink-200 bg-ink-50/40 py-10 px-4 text-center text-xs text-ink-500 space-y-2">
          <p>
            {periodo === 'vivo'
              ? 'Esperando lecturas en vivo del router MikroTik...'
              : 'Aún no hay muestras guardadas en este periodo. El sistema registra automáticamente cada 5 minutos.'}
          </p>
          {periodo !== 'vivo' && (
            <button
              type="button"
              onClick={tomarMuestra}
              disabled={muestreando}
              className="btn btn-secondary py-1 px-3 text-xs cursor-pointer"
            >
              {muestreando ? 'Leyendo router...' : 'Tomar primera muestra ahora'}
            </button>
          )}
        </div>
      ) : (
        <div className="w-full overflow-hidden">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="w-full h-[200px] sm:h-[220px] select-none"
            role="img"
            aria-label="Gráfica de consumo de internet"
            onMouseLeave={() => setPuntoActivo(null)}
          >
            {/* Líneas guía horizontales */}
            {ticksY.map((t, i) => (
              <g key={i}>
                <line
                  x1={padL}
                  y1={t.y}
                  x2={W - padR}
                  y2={t.y}
                  stroke="#e5e7eb"
                  strokeDasharray={i === 0 ? undefined : '3 3'}
                />
                <text
                  x={padL - 6}
                  y={t.y + 3}
                  textAnchor="end"
                  className="fill-ink-400 font-mono text-[10px]"
                >
                  {t.label}
                </text>
              </g>
            ))}

            {/* Relleno y trazo de descarga */}
            {areaBaj && <path d={areaBaj} fill="rgba(47, 79, 158, 0.10)" />}
            {pathBaj && (
              <path
                d={pathBaj}
                fill="none"
                stroke="#2f4f9e"
                strokeWidth="2"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            )}

            {/* Trazo de subida */}
            {pathSub && (
              <path
                d={pathSub}
                fill="none"
                stroke="#2a7349"
                strokeWidth="1.75"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            )}

            {/* Punto resaltado */}
            {seleccionado && (
              <g>
                <line
                  x1={seleccionado.x}
                  y1={padT}
                  x2={seleccionado.x}
                  y2={padT + plotH}
                  stroke="#cbd5e1"
                  strokeDasharray="2 2"
                />
                <circle cx={seleccionado.x} cy={seleccionado.yBaj} r="3.5" fill="#2f4f9e" stroke="#fff" strokeWidth="1.5" />
                <circle cx={seleccionado.x} cy={seleccionado.ySub} r="3" fill="#2a7349" stroke="#fff" strokeWidth="1.5" />
              </g>
            )}

            {/* Zonas interactivas por punto */}
            {puntos.map((p) => (
              <rect
                key={p.idx}
                x={Math.max(padL, p.x - plotW / Math.max(2, puntos.length * 2))}
                y={padT}
                width={plotW / Math.max(1, puntos.length)}
                height={plotH}
                fill="transparent"
                onMouseEnter={() => setPuntoActivo(p.idx)}
                onClick={() => setPuntoActivo(p.idx)}
              />
            ))}

            {/* Etiquetas eje X */}
            {indicesX.map((idx) => {
              const p = puntos[idx];
              return (
                <text
                  key={idx}
                  x={p.x}
                  y={H - 8}
                  textAnchor="middle"
                  className="fill-ink-400 font-mono text-[10px]"
                >
                  {p.etiqueta}
                </text>
              );
            })}
          </svg>
        </div>
      )}
    </div>
  );
}
