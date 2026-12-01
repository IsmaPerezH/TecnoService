// Graficas ligeras de ingresos y distribucion de clientes para el Dashboard.
import React from 'react';

const numero = (n) =>
  (Number(n) || 0).toLocaleString('es-MX', { maximumFractionDigits: 0 });

// Gráfica de áreas apiladas que compara ingresos diarios de internet y tienda.
export function SerieIngresos({ datos = [] }) {
  const ancho = 720;
  const alto = 200;
  const padX = 10;
  const padTop = 14;
  const padBottom = 8;

  const n = datos.length;
  const max = Math.max(
    1,
    ...datos.map((d) => (Number(d.internet) || 0) + (Number(d.tienda) || 0))
  );

  const x = (i) => padX + (i * (ancho - padX * 2)) / Math.max(n - 1, 1);
  const y = (v) => alto - padBottom - (v / max) * (alto - padTop - padBottom);
  const base = alto - padBottom;

  const puntosInternet = datos.map((d, i) => [x(i), y(Number(d.internet) || 0)]);
  const puntosTotal = datos.map((d, i) => [
    x(i),
    y((Number(d.internet) || 0) + (Number(d.tienda) || 0)),
  ]);

  const trazo = (puntos) =>
    puntos
      .map(([px, py], i) => `${i === 0 ? 'M' : 'L'}${px.toFixed(1)} ${py.toFixed(1)}`)
      .join(' ');

  const areaInternet = n
    ? `${trazo(puntosInternet)} L${x(n - 1).toFixed(1)} ${base} L${x(0).toFixed(1)} ${base} Z`
    : '';
  const areaTienda = n
    ? `${trazo(puntosTotal)} ${[...puntosInternet]
        .reverse()
        .map(([px, py]) => `L${px.toFixed(1)} ${py.toFixed(1)}`)
        .join(' ')} Z`
    : '';

  const total = datos.reduce(
    (acc, d) => acc + (Number(d.internet) || 0) + (Number(d.tienda) || 0),
    0
  );

  const etiqueta = n
    ? `Ingresos de los últimos ${n} días: ${numero(total)} pesos en total, máximo diario ${numero(max)} pesos.`
    : 'Sin movimientos en los últimos días.';

  const ultimoTotal = datos.length
    ? (Number(datos[n - 1].internet) || 0) + (Number(datos[n - 1].tienda) || 0)
    : 0;

  return (
    <svg
      viewBox={`0 0 ${ancho} ${alto}`}
      className="h-[186px] w-full"
      preserveAspectRatio="none"
      role="img"
      aria-label={etiqueta}
    >
      {[0, 0.25, 0.5, 0.75, 1].map((fraccion) => (
        <line
          key={fraccion}
          x1={0}
          x2={ancho}
          y1={y(max * fraccion)}
          y2={y(max * fraccion)}
          stroke="var(--color-ink-200)"
          strokeWidth={fraccion === 0 ? 1 : 0.5}
          vectorEffect="non-scaling-stroke"
        />
      ))}

      {areaInternet && (
        <path d={areaInternet} fill="var(--color-brand-600)" fillOpacity={0.14} />
      )}
      {areaTienda && (
        <path d={areaTienda} fill="var(--color-ink-500)" fillOpacity={0.14} />
      )}

      {areaInternet && (
        <path
          d={trazo(puntosInternet)}
          fill="none"
          stroke="var(--color-brand-600)"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
      )}
      {areaTienda && (
        <path
          d={trazo(puntosTotal)}
          fill="none"
          stroke="var(--color-ink-500)"
          strokeWidth={1.5}
          strokeLinecap="round"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
      )}

      {n > 0 && (
        <line
          x1={x(n - 1)}
          x2={x(n - 1)}
          y1={base}
          y2={y(ultimoTotal)}
          stroke="var(--color-ink-500)"
          strokeWidth={1}
          strokeDasharray="2 3"
          vectorEffect="non-scaling-stroke"
        />
      )}
    </svg>
  );
}

// Anillo circular SVG que muestra el porcentaje de disponibilidad de la red.
export function AnilloDisponibilidad({ porcentaje = 100, tono = 'ok', etiqueta }) {
  const pct = Math.min(Math.max(Number(porcentaje) || 0, 0), 100);
  const radio = 46;
  const circunferencia = 2 * Math.PI * radio;
  const colores = {
    ok: 'var(--color-emerald-500)',
    warn: 'var(--color-amber-500)',
    bad: 'var(--color-red-500)',
    ink: 'var(--color-ink-300)',
  };
  const color = colores[tono] || colores.ink;
  const valor = Number.isInteger(pct) ? pct : pct.toFixed(1);

  return (
    <div className="relative inline-grid place-items-center">
      <svg
        width="112"
        height="112"
        viewBox="0 0 112 112"
        role="img"
        aria-label={etiqueta || `Disponibilidad de red ${valor} por ciento`}
      >
        <circle
          cx="56"
          cy="56"
          r={radio}
          fill="none"
          stroke="var(--color-ink-100)"
          strokeWidth="9"
        />
        <circle
          cx="56"
          cy="56"
          r={radio}
          fill="none"
          stroke={color}
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={`${(pct / 100) * circunferencia} ${circunferencia}`}
          transform="rotate(-90 56 56)"
        />
      </svg>
      <div className="absolute text-center">
        <div className="tabular font-mono text-[20px] font-semibold leading-none text-ink-900">
          {valor}%
        </div>
        <div className="mt-1 text-[9px] font-semibold uppercase tracking-[0.12em] text-ink-500">
          uptime
        </div>
      </div>
    </div>
  );
}
