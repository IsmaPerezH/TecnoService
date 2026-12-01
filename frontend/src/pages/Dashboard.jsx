// Panel principal con ingresos, clientes en gracia, pagos recientes y tickets.
import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  LayoutDashboard,
  RefreshCw,
  CreditCard,
  Radio,
  Users,
  Wrench,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  FileText,
  ChevronRight,
  TrendingUp,
  ShoppingBag,
  Clock,
  Package,
} from 'lucide-react';
import {
  PageHeader,
  EmptyState,
  PanelHeader,
  TrendBadge,
  ToastNotification,
  Skeleton,
  SkeletonCard,
  SkeletonTableRows,
} from '../components/ui';
import { SerieIngresos, AnilloDisponibilidad } from '../components/charts';
import { formatearFecha } from '../utils/fechas';

// Formatea un número como moneda mexicana con separador de miles.
const mxn = (val, decimales = 2) =>
  (Number(val) || 0).toLocaleString('es-MX', {
    minimumFractionDigits: decimales,
    maximumFractionDigits: decimales,
  });

// Devuelve la hora en formato corto hh:mm.
const horaCorta = (fecha) =>
  fecha
    ? fecha.toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' })
    : '—';

// Convierte una fecha AAAA-MM-DD a día y mes abreviado.
const fechaCorta = (iso) => {
  if (!iso) return '';
  return new Date(`${iso}T00:00:00`).toLocaleDateString('es-MX', {
    day: '2-digit',
    month: 'short',
  });
};

const ETIQUETA_PRIORIDAD = {
  critica: 'Crítica',
  alta: 'Alta',
  media: 'Media',
  baja: 'Baja',
};

const ETIQUETA_ESTADO_TICKET = {
  abierto: 'Abierto',
  en_proceso: 'En proceso',
  esperando_cliente: 'Esperando respuesta',
  resuelto: 'Resuelto',
  cerrado: 'Cerrado',
};

// Muestra resumen financiero, estado de red, clientes en gracia y actividad reciente.
export default function Dashboard() {
  const { user } = useAuth();
  const verFinanzas = user?.rol_id !== 2;
  const [resumen, setResumen] = useState(null);
  const [operativo, setOperativo] = useState(null);
  const [analitica, setAnalitica] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [actualizado, setActualizado] = useState(null);
  const [tabOperativa, setTabOperativa] = useState('gracia');

  // Carga resumen, operación y analítica del panel principal.
  const cargarDatos = useCallback(async ({ silencioso = false } = {}) => {
    if (!silencioso) setCargando(true);
    try {
      const [rResumen, rOperativo, rAnalitica] = await Promise.all([
        api.get('/dashboard/resumen'),
        api.get('/dashboard/operativo'),
        api.get('/dashboard/analitica').catch(() => ({ data: null })),
      ]);
      setResumen(rResumen.data);
      setOperativo(rOperativo.data);
      setAnalitica(rAnalitica.data);
      setActualizado(new Date());
      setError('');
    } catch (err) {
      console.error('Error al cargar datos del dashboard:', err);
      setError('No se pudo cargar la información del dashboard.');
    } finally {
      if (!silencioso) setCargando(false);
    }
  }, []);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarDatos();
    });
    const id = setInterval(() => {
      if (!document.hidden) cargarDatos({ silencioso: true });
    }, 60_000);
    return () => {
      activo = false;
      clearInterval(id);
    };
  }, [cargarDatos]);

  const serie = operativo?.ingresos_serie ?? [];
  const hoyTotal = resumen?.ingresos_hoy_total ?? 0;
  const ayerTotal = serie.length > 1 ? serie[serie.length - 2].total : null;
  const deltaAyer =
    ayerTotal && ayerTotal > 0 ? ((hoyTotal - ayerTotal) / ayerTotal) * 100 : null;

  const totalClientes = resumen?.total_clientes ?? 0;
  const alCorriente = resumen?.clientes_al_corriente ?? 0;
  const enGracia = resumen?.clientes_en_gracia ?? 0;
  const suspendidos = resumen?.clientes_suspendidos ?? 0;
  const proporcion = (valor) => (totalClientes > 0 ? (valor / totalClientes) * 100 : 0);

  const totalSectores = resumen?.total_sectores ?? 0;
  const caidos = resumen?.sectores_caidos ?? 0;
  const disponibilidad = resumen?.disponibilidad_red ?? 100;
  const incidentesAbiertos = operativo?.incidentes_abiertos ?? 0;
  const mttr = operativo?.mttr_minutos_30d;
  const detalleCaidos = operativo?.sectores_caidos_detalle ?? [];

  const tickets = operativo?.tickets_abiertos_por_prioridad ?? [];
  const ticketsTotal = operativo?.tickets_abiertos_total ?? 0;

  const ultimosPagos = operativo?.ultimos_pagos ?? [];
  const ultimosTickets = operativo?.ultimos_tickets ?? [];

  const tonoRed = totalSectores === 0 ? 'ink' : caidos > 0 ? 'bad' : 'ok';
  const textoRed =
    totalSectores === 0
      ? 'Sin sectores registrados'
      : caidos > 0
        ? `${caidos} ${caidos === 1 ? 'sector' : 'sectores'} con incidente abierto`
        : 'Sin incidentes abiertos';

  const listaGracia = resumen?.clientes_en_gracia_lista ?? [];
  const listaTruncada = listaGracia.length < enGracia;
  const cargaInicial = cargando && !resumen;

  return (
    <div className="space-y-5">
      {/* Encabezado */}
      <PageHeader
        title="Dashboard"
        icon={LayoutDashboard}
        actions={
          <div className="flex items-center gap-2">
            <span className="hidden text-[11px] text-ink-500 sm:inline" aria-live="polite">
              Actualizado {horaCorta(actualizado)}
            </span>
            <button
              onClick={() => cargarDatos()}
              disabled={cargando}
              className="btn btn-secondary text-xs cursor-pointer"
              aria-label="Actualizar métricas"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${cargando ? 'animate-spin' : ''}`} />
              <span className="hidden sm:inline">Actualizar</span>
            </button>
          </div>
        }
      />

      {error && (
        <ToastNotification
          type="error"
          message={error}
          onClose={() => setError('')}
        />
      )}

      {/* 1. 4 Tarjetas de Métricas Principales (KPI Cards estilo MikroWISP) */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cargaInicial ? (
          <>
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </>
        ) : (
          <>
            {/* Clientes Activos */}
            <Link
              to="/clientes"
              className="card p-5 hover:border-ink-300 transition-colors group cursor-pointer block"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium text-ink-500">Clientes Activos</span>
                <Users className="w-4 h-4 text-ink-400 group-hover:text-ink-600 transition-colors" strokeWidth={1.75} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-900 tracking-tight tabular">
                {alCorriente}
              </p>
              <div className="mt-1 flex items-center justify-between text-xs text-ink-500">
                <span>{proporcion(alCorriente).toFixed(0)}% al corriente</span>
                <span className="tabular">{totalClientes} totales</span>
              </div>
            </Link>

            {/* Clientes Suspendidos */}
            <Link
              to="/clientes"
              className="card p-5 hover:border-ink-300 transition-colors group cursor-pointer block"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium text-ink-500">Clientes Suspendidos</span>
                <XCircle className="w-4 h-4 text-ink-400 group-hover:text-ink-600 transition-colors" strokeWidth={1.75} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-900 tracking-tight tabular">
                {suspendidos}
              </p>
              <div className="mt-1 flex items-center justify-between text-xs text-ink-500">
                <span>{enGracia} en gracia</span>
                <span className="text-red-700 font-medium">Corte aplicado</span>
              </div>
            </Link>

            {/* Cobranza del Mes */}
            <Link
              to="/cobranza"
              className="card p-5 hover:border-ink-300 transition-colors group cursor-pointer block"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium text-ink-500">Cobranza del Mes</span>
                <CreditCard className="w-4 h-4 text-ink-400 group-hover:text-ink-600 transition-colors" strokeWidth={1.75} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-900 tracking-tight tabular">
                ${mxn(resumen?.ingresos_mes_total)}
              </p>
              <div className="mt-1 flex items-center justify-between text-xs text-ink-500">
                <span className="tabular">{resumen?.total_pagos_mes ?? 0} recibos</span>
                <span className="tabular font-medium text-ink-700">${mxn(hoyTotal)} hoy</span>
              </div>
            </Link>

            {/* Tickets Abiertos */}
            <Link
              to="/tickets"
              className="card p-5 hover:border-ink-300 transition-colors group cursor-pointer block"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium text-ink-500">Tickets Abiertos</span>
                <Wrench className="w-4 h-4 text-ink-400 group-hover:text-ink-600 transition-colors" strokeWidth={1.75} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink-900 tracking-tight tabular">
                {ticketsTotal}
              </p>
              <div className="mt-1 flex items-center justify-between text-xs text-ink-500">
                <span>{tickets.find((t) => t.prioridad === 'critica')?.abiertos || 0} críticos</span>
                <span className="text-brand-600 font-medium">Soporte técnico</span>
              </div>
            </Link>
          </>
        )}
      </section>

      {/* 2. Recaudación Diaria + Estado de Red MikroTik */}
      <section className="grid gap-4 lg:grid-cols-3">
        {/* Recaudado hoy y gráfica de serie */}
        <div className="card flex flex-col p-6 lg:col-span-2">
          {cargaInicial ? (
            <div role="status" aria-label="Cargando ingresos" className="flex flex-1 flex-col justify-between space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-3">
                  <Skeleton className="h-3 w-28" />
                  <Skeleton className="h-11 w-48" />
                  <div className="flex items-center gap-4">
                    <Skeleton className="h-3.5 w-28" />
                    <Skeleton className="h-3.5 w-24" />
                  </div>
                </div>
                <div className="space-y-2 text-right">
                  <Skeleton className="ml-auto h-3 w-24" />
                  <Skeleton className="ml-auto h-6 w-32" />
                  <Skeleton className="ml-auto h-3 w-28" />
                </div>
              </div>
              <div className="space-y-2 pt-2">
                <div className="flex items-center justify-between">
                  <Skeleton className="h-3 w-36" />
                  <Skeleton className="h-3 w-28" />
                </div>
                <Skeleton className="h-[186px] w-full rounded-lg" />
              </div>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-500">
                    Recaudado hoy
                  </p>
                  <p className="tabular mt-2 text-[clamp(2.2rem,4vw,3.25rem)] font-semibold leading-none tracking-tight text-ink-900">
                    ${mxn(hoyTotal)}
                  </p>

                  <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[12px] text-ink-500">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-1.5 w-1.5 rounded-full bg-brand-600" aria-hidden="true" />
                      Internet
                      <span className="font-mono font-semibold text-ink-800 tabular">
                        ${mxn(resumen?.ingresos_hoy_internet)}
                      </span>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-1.5 w-1.5 rounded-full bg-ink-500" aria-hidden="true" />
                      Tienda
                      <span className="font-mono font-semibold text-ink-800 tabular">
                        ${mxn(resumen?.ingresos_hoy_ventas)}
                      </span>
                    </span>
                    {deltaAyer !== null ? (
                      <TrendBadge value={deltaAyer} label="vs ayer" />
                    ) : (
                      <span className="text-ink-500">Sin cobros registrados ayer</span>
                    )}
                  </div>
                </div>

                <div className="text-right">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-500">
                    Mes en curso
                  </p>
                  <p className="tabular mt-1 font-mono text-lg font-semibold text-ink-900">
                    ${mxn(resumen?.ingresos_mes_total)}
                  </p>
                  <p className="mt-0.5 text-[11px] text-ink-500">
                    {resumen?.total_pagos_mes ?? 0} recibos · {resumen?.total_ventas_mes ?? 0} ventas
                  </p>
                </div>
              </div>

              <div className="mt-auto pt-4">
                <div className="flex items-end justify-between gap-3 text-[11px] text-ink-500">
                  <span>
                    {serie.length ? `Últimos ${serie.length} días` : 'Sin serie'}
                    <span className="hidden sm:inline">
                      {' '}
                      · recaudación diaria
                    </span>
                  </span>
                  <span className="font-mono tabular">
                    {serie.length
                      ? `${fechaCorta(serie[0].fecha)} → ${fechaCorta(serie[serie.length - 1].fecha)}`
                      : ''}
                  </span>
                </div>
                <div className="mt-1">
                  {serie.length ? (
                    <SerieIngresos datos={serie} />
                  ) : (
                    <p className="py-12 text-center text-xs text-ink-500">
                      Sin movimientos en los últimos días.
                    </p>
                  )}
                </div>
              </div>
            </>
          )}
        </div>

        {/* Estado de Red */}
        <div className="card flex flex-col p-5">
          <PanelHeader title="Estado de Red" icon={Radio} to="/mikrotik" linkLabel="MikroTik" />

          {cargaInicial ? (
            <div role="status" aria-label="Cargando estado de red" className="mt-4 flex flex-1 flex-col justify-between">
              <div className="flex items-center gap-4">
                <Skeleton className="h-[112px] w-[112px] shrink-0 rounded-full" />
                <div className="min-w-0 flex-1 space-y-3">
                  <div className="space-y-1">
                    <Skeleton className="h-3 w-24" />
                    <Skeleton className="h-5 w-16" />
                  </div>
                  <div className="space-y-1">
                    <Skeleton className="h-3 w-28" />
                    <Skeleton className="h-5 w-12" />
                  </div>
                  <div className="space-y-1">
                    <Skeleton className="h-3 w-20" />
                    <Skeleton className="h-5 w-16" />
                  </div>
                </div>
              </div>
              <div className="mt-4 border-t border-ink-100 pt-3 space-y-1.5">
                <Skeleton className="h-3.5 w-36" />
                <Skeleton className="h-3 w-48" />
              </div>
            </div>
          ) : (
            <>
              <div className="mt-4 flex items-center gap-4">
                {totalSectores > 0 ? (
                  <AnilloDisponibilidad porcentaje={disponibilidad} tono={tonoRed} />
                ) : (
                  <div className="grid h-[112px] w-[112px] shrink-0 place-items-center rounded-full bg-ink-50 text-[11px] text-ink-500">
                    Sin datos
                  </div>
                )}

                <div className="min-w-0 flex-1 space-y-2.5 text-[12px]">
                  <div>
                    <p className="text-ink-500">Sectores activos</p>
                    <p className="tabular font-mono text-base font-semibold text-ink-900">
                      {resumen?.sectores_operativos ?? 0}
                      <span className="text-[12px] font-normal text-ink-500"> / {totalSectores}</span>
                    </p>
                  </div>
                  <div>
                    <p className="text-ink-500">Incidentes abiertos</p>
                    <p
                      className={`tabular font-mono text-base font-semibold ${
                        incidentesAbiertos > 0 ? 'text-red-700' : 'text-ink-900'
                      }`}
                    >
                      {incidentesAbiertos}
                    </p>
                  </div>
                  <div>
                    <p className="text-ink-500">MTTR · 30 días</p>
                    <p className="tabular font-mono text-base font-semibold text-ink-900">
                      {mttr !== null && mttr !== undefined ? `${Math.round(mttr)} min` : '—'}
                    </p>
                  </div>
                </div>
              </div>

              <div className="mt-4 border-t border-ink-100 pt-3">
                <p
                  className={`text-[12px] font-medium ${
                    tonoRed === 'bad'
                      ? 'text-red-700'
                      : tonoRed === 'ok'
                        ? 'text-emerald-700'
                        : 'text-ink-500'
                  }`}
                >
                  {textoRed}
                </p>

                {detalleCaidos.length > 0 ? (
                  <ul className="mt-2 space-y-1.5">
                    {detalleCaidos.slice(0, 3).map((d) => (
                      <li
                        key={d.sector_id}
                        className="flex items-center justify-between gap-2 text-[11px]"
                      >
                        <span className="truncate text-ink-700">{d.sector}</span>
                        <span className="shrink-0 font-mono text-ink-500 tabular">
                          {d.clientes_afectados} cli · {d.minutos} min
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-[11px] text-ink-500">
                    {operativo
                      ? `${operativo.incidentes_30d} incidentes en los últimos 30 días`
                      : 'Cargando…'}
                  </p>
                )}
              </div>
            </>
          )}
        </div>
      </section>

      {/* 2.5 Rentabilidad, Retorno de Instalación y Salud de Inventario */}
      {verFinanzas && analitica && (
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="card p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] font-medium text-ink-500">Ingreso Recurrente (MRR)</span>
              <TrendingUp className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
            </div>
            <p className="mt-2 text-xl font-semibold text-ink-900 tracking-tight tabular">
              ${mxn(analitica.recurrencia_isp?.mrr_contratado)}
            </p>
            <div className="mt-1.5 flex items-center justify-between text-[11px] text-ink-500 tabular">
              <span>ARPU ${mxn(analitica.recurrencia_isp?.arpu)}</span>
              <span>Adelantado ${mxn(analitica.recurrencia_isp?.ingreso_diferido_adelantado)}</span>
            </div>
          </div>

          <div className="card p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] font-medium text-ink-500">Utilidad en Tienda (Mes)</span>
              <ShoppingBag className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
            </div>
            <p className="mt-2 text-xl font-semibold text-ink-900 tracking-tight tabular">
              ${mxn(analitica.tienda_pos_mes?.utilidad_bruta)}
            </p>
            <div className="mt-1.5 flex items-center justify-between text-[11px] text-ink-500 tabular">
              <span>Margen {analitica.tienda_pos_mes?.margen_bruto_pct ?? 0}%</span>
              <span>Costo ${mxn(analitica.tienda_pos_mes?.costo_mercancia_vendida)}</span>
            </div>
          </div>

          <div className="card p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] font-medium text-ink-500">Retorno por Instalación</span>
              <Clock className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
            </div>
            <p className="mt-2 text-xl font-semibold text-ink-900 tracking-tight tabular">
              {analitica.economia_instalaciones?.payback_promedio_meses > 0
                ? `${analitica.economia_instalaciones.payback_promedio_meses} meses`
                : '—'}
            </p>
            <div className="mt-1.5 flex items-center justify-between text-[11px] text-ink-500 tabular">
              <span>Subsidio ${mxn(analitica.economia_instalaciones?.subsidio_promedio_por_cliente)}</span>
              <span>{analitica.economia_instalaciones?.total_instalaciones ?? 0} instalaciones</span>
            </div>
          </div>

          <Link
            to="/inventario"
            className="card p-4 hover:border-ink-300 transition-colors block cursor-pointer"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12px] font-medium text-ink-500">Valor de Inventario</span>
              <Package className="w-4 h-4 text-ink-400" strokeWidth={1.75} />
            </div>
            <p className="mt-2 text-xl font-semibold text-ink-900 tracking-tight tabular">
              ${mxn(
                (Number(analitica.inventario_salud?.valor_bodega_costo) || 0) +
                  (Number(analitica.inventario_salud?.valor_camionetas_costo) || 0)
              )}
            </p>
            <div className="mt-1.5 flex items-center justify-between text-[11px] tabular">
              <span className="text-ink-500">
                Camionetas ${mxn(analitica.inventario_salud?.valor_camionetas_costo)}
              </span>
              <span
                className={`font-medium ${
                  analitica.inventario_salud?.kardex_bodega_cuadrado
                    ? 'text-emerald-700'
                    : 'text-amber-700'
                }`}
              >
                {analitica.inventario_salud?.kardex_bodega_cuadrado
                  ? 'Kardex cuadrado'
                  : 'Revisar Kardex'}
              </span>
            </div>
          </Link>
        </section>
      )}

      {/* 3. Tablas Operativas Unificadas con Pestañas (Gracia, Pagos, Tickets, Sectores) */}
      <section className="card overflow-hidden">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-ink-200 px-5">
          <div className="flex items-center gap-1 overflow-x-auto">
            <button
              type="button"
              onClick={() => setTabOperativa('gracia')}
              className={`px-3 py-3 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer flex items-center gap-2 ${
                tabOperativa === 'gracia'
                  ? 'border-brand-500 text-brand-600 font-semibold'
                  : 'border-transparent text-ink-500 hover:text-ink-800'
              }`}
            >
              <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
              <span>Clientes en gracia</span>
              <span className="font-mono text-[11px] bg-ink-100 text-ink-700 px-1.5 py-0.2 rounded tabular">
                {enGracia}
              </span>
            </button>

            <button
              type="button"
              onClick={() => setTabOperativa('pagos')}
              className={`px-3 py-3 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer flex items-center gap-2 ${
                tabOperativa === 'pagos'
                  ? 'border-brand-500 text-brand-600 font-semibold'
                  : 'border-transparent text-ink-500 hover:text-ink-800'
              }`}
            >
              <CreditCard className="w-3.5 h-3.5 text-ink-400 shrink-0" />
              <span>Últimos pagos</span>
              <span className="font-mono text-[11px] bg-ink-100 text-ink-700 px-1.5 py-0.2 rounded tabular">
                {ultimosPagos.length}
              </span>
            </button>

            <button
              type="button"
              onClick={() => setTabOperativa('tickets')}
              className={`px-3 py-3 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer flex items-center gap-2 ${
                tabOperativa === 'tickets'
                  ? 'border-brand-500 text-brand-600 font-semibold'
                  : 'border-transparent text-ink-500 hover:text-ink-800'
              }`}
            >
              <Wrench className="w-3.5 h-3.5 text-ink-400 shrink-0" />
              <span>Tickets recientes</span>
              <span className="font-mono text-[11px] bg-ink-100 text-ink-700 px-1.5 py-0.2 rounded tabular">
                {ultimosTickets.length}
              </span>
            </button>

            {verFinanzas && analitica?.recurrencia_isp?.por_sector && (
              <button
                type="button"
                onClick={() => setTabOperativa('sectores')}
                className={`px-3 py-3 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer flex items-center gap-2 ${
                  tabOperativa === 'sectores'
                    ? 'border-brand-500 text-brand-600 font-semibold'
                    : 'border-transparent text-ink-500 hover:text-ink-800'
                }`}
              >
                <Radio className="w-3.5 h-3.5 text-ink-400 shrink-0" />
                <span>Ingresos por sector</span>
                <span className="font-mono text-[11px] bg-ink-100 text-ink-700 px-1.5 py-0.2 rounded tabular">
                  {analitica.recurrencia_isp.por_sector.length}
                </span>
              </button>
            )}
          </div>

          <div className="flex items-center gap-3 pb-2.5 sm:pb-0 self-end sm:self-auto">
            {tabOperativa === 'gracia' && listaTruncada && (
              <span className="text-[11px] text-ink-500 tabular">
                Mostrando {listaGracia.length} de {enGracia}
              </span>
            )}
            <Link
              to={
                tabOperativa === 'pagos'
                  ? '/cobranza'
                  : tabOperativa === 'tickets'
                    ? '/tickets'
                    : '/clientes'
              }
              className="text-xs font-medium text-brand-600 hover:text-brand-700 transition-colors inline-flex items-center gap-1"
            >
              <span>
                {tabOperativa === 'gracia' ? 'Ver clientes' : 'Ver todos'}
              </span>
              <ChevronRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        {cargaInicial ? (
          <div role="status" aria-label="Cargando registros operativos" className="overflow-x-auto">
            {tabOperativa === 'gracia' && (
              <table className="w-full text-left text-[12px] tabular">
                <thead>
                  <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <th scope="col" className="px-6 py-3">Cliente</th>
                    <th scope="col" className="px-5 py-3">Teléfono</th>
                    <th scope="col" className="px-5 py-3">IP asignada</th>
                    <th scope="col" className="px-5 py-3">Vencimiento</th>
                    <th scope="col" className="px-5 py-3">Tolerancia restante</th>
                    <th scope="col" className="px-5 py-3">Tarifa</th>
                    <th scope="col" className="px-6 py-3 text-right">Acción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  <SkeletonTableRows
                    rows={5}
                    columns={[
                      { type: 'title-sub', tdClass: 'px-6 py-3' },
                      { type: 'mono', tdClass: 'px-5 py-3' },
                      { type: 'mono', tdClass: 'px-5 py-3' },
                      { type: 'text', width: 'w-16', tdClass: 'px-5 py-3' },
                      { type: 'badge', tdClass: 'px-5 py-3' },
                      { type: 'mono-sm', tdClass: 'px-5 py-3' },
                      { type: 'price-right', align: 'right', tdClass: 'px-6 py-3' },
                    ]}
                  />
                </tbody>
              </table>
            )}

            {tabOperativa === 'pagos' && (
              <table className="w-full text-left text-xs tabular">
                <thead>
                  <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <th className="px-6 py-2.5">Folio</th>
                    <th className="px-5 py-2.5">Cliente</th>
                    <th className="px-5 py-2.5">Método</th>
                    <th className="px-5 py-2.5">Fecha</th>
                    <th className="px-6 py-2.5 text-right">Monto</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  <SkeletonTableRows
                    rows={5}
                    columns={[
                      { type: 'mono-sm', tdClass: 'px-6 py-3' },
                      { type: 'text', width: 'w-40', tdClass: 'px-5 py-3' },
                      { type: 'text', width: 'w-20', tdClass: 'px-5 py-3' },
                      { type: 'text', width: 'w-28', tdClass: 'px-5 py-3' },
                      { type: 'price-right', align: 'right', tdClass: 'px-6 py-3' },
                    ]}
                  />
                </tbody>
              </table>
            )}

            {tabOperativa === 'tickets' && (
              <table className="w-full text-left text-xs tabular">
                <thead>
                  <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <th className="px-6 py-2.5">#</th>
                    <th className="px-5 py-2.5">Asunto</th>
                    <th className="px-5 py-2.5">Cliente</th>
                    <th className="px-5 py-2.5">Prioridad</th>
                    <th className="px-6 py-2.5 text-right">Estado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  <SkeletonTableRows
                    rows={5}
                    columns={[
                      { type: 'mono-sm', tdClass: 'px-6 py-3' },
                      { type: 'text', width: 'w-44', tdClass: 'px-5 py-3' },
                      { type: 'text', width: 'w-32', tdClass: 'px-5 py-3' },
                      { type: 'badge', tdClass: 'px-5 py-3' },
                      { type: 'price-right', align: 'right', tdClass: 'px-6 py-3' },
                    ]}
                  />
                </tbody>
              </table>
            )}
          </div>
        ) : (
          <>
            {tabOperativa === 'gracia' && (
              listaGracia.length === 0 ? (
                <EmptyState
                  icon={CheckCircle2}
                  title="Sin clientes en período de gracia"
                  description="Todos los clientes se encuentran al corriente o con corte aplicado."
                />
              ) : (
                <>
                  {/* Vista móvil */}
                  <div className="md:hidden divide-y divide-ink-100">
                    {listaGracia.map((c) => {
                      const vencimientoTexto = c.fecha_vencimiento
                        ? new Date(`${c.fecha_vencimiento}T00:00:00`).toLocaleDateString('es-MX', {
                            day: '2-digit',
                            month: 'short',
                          })
                        : c.dia_pago
                          ? `Día ${c.dia_pago}`
                          : '—';
                      return (
                        <div key={c.id} className="p-4 space-y-2.5">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="font-semibold text-[13px] text-ink-900 truncate">
                                {c.nombre_completo}
                              </div>
                              <div className="text-[11px] text-ink-500 truncate">
                                {c.direccion || 'Sin dirección registrada'}
                              </div>
                            </div>
                            <span className="font-mono text-[13px] font-bold text-ink-900 tabular shrink-0">
                              ${mxn(c.precio_contratado)}
                            </span>
                          </div>

                          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink-600 tabular">
                            <span>Tel: {c.telefono || '—'}</span>
                            <span className="font-mono text-ink-800">{c.ip_asignada || '—'}</span>
                            <span>Vence: {vencimientoTexto}</span>
                          </div>

                          <div className="flex items-center justify-between gap-3 pt-1">
                            <div className="flex-1 max-w-[180px] space-y-1">
                              <span
                                className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] ${
                                  c.dias_restantes_gracia <= 1
                                    ? 'border border-red-200 bg-red-50 font-bold text-red-700'
                                    : 'border border-amber-200 bg-amber-50 font-semibold text-amber-800'
                                }`}
                              >
                                {c.dias_restantes_gracia <= 1
                                  ? 'Último día de gracia'
                                  : `Le quedan ${c.dias_restantes_gracia} días`}
                              </span>
                              <div className="h-1 w-full overflow-hidden rounded-full bg-ink-200" aria-hidden="true">
                                <div
                                  className={`h-full rounded-full ${
                                    c.dias_restantes_gracia <= 1 ? 'bg-red-500' : 'bg-amber-500'
                                  }`}
                                  style={{
                                    width: `${Math.min(
                                      100,
                                      Math.max(15, ((Number(c.dias_restantes_gracia) || 1) / 5) * 100)
                                    )}%`,
                                  }}
                                />
                              </div>
                            </div>

                            <Link
                              to="/cobranza"
                              state={{ clienteId: c.id }}
                              className="btn btn-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs shrink-0"
                            >
                              <CreditCard className="h-3.5 w-3.5" />
                              <span>Cobrar</span>
                            </Link>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {/* Vista escritorio */}
                  <div className="hidden md:block overflow-x-auto">
                    <table className="w-full text-left text-[12px] tabular">
                      <thead>
                        <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                          <th scope="col" className="px-6 py-3">Cliente</th>
                          <th scope="col" className="px-5 py-3">Teléfono</th>
                          <th scope="col" className="px-5 py-3">IP asignada</th>
                          <th scope="col" className="px-5 py-3">Vencimiento</th>
                          <th scope="col" className="px-5 py-3">Tolerancia restante</th>
                          <th scope="col" className="px-5 py-3">Tarifa</th>
                          <th scope="col" className="px-6 py-3 text-right">Acción</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-ink-100">
                        {listaGracia.map((c) => (
                          <tr key={c.id} className="transition-colors hover:bg-ink-50/80">
                            <td className="px-6 py-3">
                              <div className="font-semibold text-ink-900">{c.nombre_completo}</div>
                              <div className="max-w-xs truncate text-[11px] text-ink-500">
                                {c.direccion || 'Sin dirección registrada'}
                              </div>
                            </td>

                            <td className="px-5 py-3 font-medium text-ink-700">
                              {c.telefono || '—'}
                            </td>

                            <td className="px-5 py-3">
                              <span className="font-mono text-[12px] text-ink-800 tabular">
                                {c.ip_asignada || '—'}
                              </span>
                            </td>

                            <td className="px-5 py-3 font-medium text-ink-600">
                              {c.fecha_vencimiento
                                ? new Date(`${c.fecha_vencimiento}T00:00:00`).toLocaleDateString('es-MX', {
                                    day: '2-digit',
                                    month: 'short',
                                  })
                                : c.dia_pago
                                  ? `Día ${c.dia_pago}`
                                  : '—'}
                            </td>

                            <td className="px-5 py-3">
                              <div className="inline-flex flex-col gap-1">
                                <span
                                  className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${
                                    c.dias_restantes_gracia <= 1
                                      ? 'border border-red-200 bg-red-50 font-bold text-red-700'
                                      : 'border border-amber-200 bg-amber-50 font-semibold text-amber-800'
                                  }`}
                                >
                                  {c.dias_restantes_gracia <= 1
                                    ? 'Último día de gracia'
                                    : `Le quedan ${c.dias_restantes_gracia} días`}
                                </span>
                                <div className="h-1 w-full overflow-hidden rounded-full bg-ink-200" aria-hidden="true">
                                  <div
                                    className={`h-full rounded-full ${
                                      c.dias_restantes_gracia <= 1 ? 'bg-red-500' : 'bg-amber-500'
                                    }`}
                                    style={{
                                      width: `${Math.min(
                                        100,
                                        Math.max(15, ((Number(c.dias_restantes_gracia) || 1) / 5) * 100)
                                      )}%`,
                                    }}
                                  />
                                </div>
                              </div>
                            </td>

                            <td className="px-5 py-3 font-mono font-bold text-ink-900 tabular">
                              ${mxn(c.precio_contratado)}
                            </td>

                            <td className="px-6 py-3 text-right">
                              <Link
                                to="/cobranza"
                                state={{ clienteId: c.id }}
                                className="btn btn-primary inline-flex items-center gap-1.5 px-3 py-1 text-xs cursor-pointer"
                              >
                                <CreditCard className="h-3 w-3" />
                                <span>Cobrar</span>
                              </Link>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )
            )}

            {tabOperativa === 'pagos' && (
              ultimosPagos.length > 0 ? (
                <>
                  {/* Vista móvil */}
                  <div className="md:hidden divide-y divide-ink-100">
                    {ultimosPagos.map((p) => (
                      <div key={p.id} className="p-4 flex items-start justify-between gap-3">
                        <div className="min-w-0 space-y-1">
                          <Link
                            to={`/clientes/${p.cliente_id}`}
                            className="font-semibold text-[13px] text-ink-900 hover:text-brand-600 transition-colors block truncate"
                          >
                            {p.cliente_nombre}
                          </Link>
                          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] text-ink-500">
                            <span className="font-mono font-semibold text-ink-700">
                              {p.folio || `#${p.id}`}
                            </span>
                            <span className="capitalize">{p.metodo_pago}</span>
                            <span>{formatearFecha(p.fecha_pago)}</span>
                          </div>
                        </div>
                        <span className="font-mono text-[13px] font-bold text-ink-900 tabular shrink-0">
                          ${mxn(p.monto)}
                        </span>
                      </div>
                    ))}
                  </div>

                  {/* Vista escritorio */}
                  <div className="hidden md:block overflow-x-auto">
                    <table className="w-full text-left text-xs tabular">
                      <thead>
                        <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                          <th className="px-6 py-2.5">Folio</th>
                          <th className="px-5 py-2.5">Cliente</th>
                          <th className="px-5 py-2.5">Método</th>
                          <th className="px-5 py-2.5">Fecha</th>
                          <th className="px-6 py-2.5 text-right">Monto</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-ink-100">
                        {ultimosPagos.map((p) => (
                          <tr key={p.id} className="hover:bg-ink-50/70 transition-colors">
                            <td className="px-6 py-3 font-mono font-semibold text-ink-900">
                              {p.folio || `#${p.id}`}
                            </td>
                            <td className="px-5 py-3">
                              <Link
                                to={`/clientes/${p.cliente_id}`}
                                className="font-medium text-ink-900 hover:text-brand-600 transition-colors truncate max-w-[200px] block"
                                title={p.cliente_nombre}
                              >
                                {p.cliente_nombre}
                              </Link>
                            </td>
                            <td className="px-5 py-3 capitalize text-ink-600">
                              {p.metodo_pago}
                            </td>
                            <td className="px-5 py-3 text-ink-500">
                              {formatearFecha(p.fecha_pago)}
                            </td>
                            <td className="px-6 py-3 text-right font-semibold text-ink-900 tabular">
                              ${mxn(p.monto)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <div className="p-10 text-center text-xs text-ink-500 flex flex-col items-center justify-center">
                  <FileText className="w-6 h-6 text-ink-300 mb-1.5" />
                  <p>Sin pagos registrados recientemente.</p>
                </div>
              )
            )}

            {tabOperativa === 'tickets' && (
              ultimosTickets.length > 0 ? (
                <>
                  {/* Vista móvil */}
                  <div className="md:hidden divide-y divide-ink-100">
                    {ultimosTickets.map((t) => (
                      <div key={t.id} className="p-4 space-y-2">
                        <div className="flex items-start justify-between gap-2">
                          <Link
                            to="/tickets"
                            className="font-semibold text-[13px] text-ink-900 hover:text-brand-600 transition-colors line-clamp-2"
                          >
                            <span className="font-mono text-ink-500 mr-1.5">#{t.id}</span>
                            {t.asunto}
                          </Link>
                          <span
                            className={`inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-medium shrink-0 ${
                              t.prioridad === 'critica'
                                ? 'bg-red-50 text-red-700 border border-red-200'
                                : t.prioridad === 'alta'
                                ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                : 'bg-ink-50 text-ink-700 border border-ink-200'
                            }`}
                          >
                            {ETIQUETA_PRIORIDAD[t.prioridad] || t.prioridad}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2 text-[11px]">
                          <span className="text-ink-600 truncate">{t.cliente_nombre}</span>
                          <span
                            className={`inline-flex items-center gap-1 font-medium shrink-0 ${
                              t.estado === 'resuelto' || t.estado === 'cerrado'
                                ? 'text-emerald-700'
                                : t.estado === 'en_proceso'
                                ? 'text-brand-700'
                                : 'text-amber-700'
                            }`}
                          >
                            <span
                              className={`h-1.5 w-1.5 rounded-full ${
                                t.estado === 'resuelto' || t.estado === 'cerrado'
                                  ? 'bg-emerald-600'
                                  : t.estado === 'en_proceso'
                                  ? 'bg-brand-600'
                                  : 'bg-amber-500'
                              }`}
                            />
                            {ETIQUETA_ESTADO_TICKET[t.estado] || t.estado}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Vista escritorio */}
                  <div className="hidden md:block overflow-x-auto">
                    <table className="w-full text-left text-xs tabular">
                      <thead>
                        <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                          <th className="px-6 py-2.5">#</th>
                          <th className="px-5 py-2.5">Asunto</th>
                          <th className="px-5 py-2.5">Cliente</th>
                          <th className="px-5 py-2.5">Prioridad</th>
                          <th className="px-6 py-2.5 text-right">Estado</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-ink-100">
                        {ultimosTickets.map((t) => (
                          <tr key={t.id} className="hover:bg-ink-50/70 transition-colors">
                            <td className="px-6 py-3 font-mono font-semibold text-ink-600">
                              #{t.id}
                            </td>
                            <td className="px-5 py-3">
                              <Link
                                to="/tickets"
                                className="font-medium text-ink-900 hover:text-brand-600 transition-colors truncate max-w-[220px] block"
                                title={t.asunto}
                              >
                                {t.asunto}
                              </Link>
                            </td>
                            <td className="px-5 py-3 text-ink-600 truncate max-w-[160px]" title={t.cliente_nombre}>
                              {t.cliente_nombre}
                            </td>
                            <td className="px-5 py-3">
                              <span
                                className={`inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-medium ${
                                  t.prioridad === 'critica'
                                    ? 'bg-red-50 text-red-700 border border-red-200'
                                    : t.prioridad === 'alta'
                                    ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                    : 'bg-ink-50 text-ink-700 border border-ink-200'
                                }`}
                              >
                                {ETIQUETA_PRIORIDAD[t.prioridad] || t.prioridad}
                              </span>
                            </td>
                            <td className="px-6 py-3 text-right">
                              <span
                                className={`inline-flex items-center gap-1 text-[11px] font-medium ${
                                  t.estado === 'resuelto' || t.estado === 'cerrado'
                                    ? 'text-emerald-700'
                                    : t.estado === 'en_proceso'
                                    ? 'text-brand-700'
                                    : 'text-amber-700'
                                }`}
                              >
                                <span
                                  className={`h-1.5 w-1.5 rounded-full ${
                                    t.estado === 'resuelto' || t.estado === 'cerrado'
                                      ? 'bg-emerald-600'
                                      : t.estado === 'en_proceso'
                                      ? 'bg-brand-600'
                                      : 'bg-amber-500'
                                  }`}
                                />
                                {ETIQUETA_ESTADO_TICKET[t.estado] || t.estado}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <div className="p-10 text-center text-xs text-ink-500 flex flex-col items-center justify-center">
                  <CheckCircle2 className="w-6 h-6 text-emerald-500 mb-1.5" />
                  <p>Sin tickets pendientes de atención.</p>
                </div>
              )
            )}

            {tabOperativa === 'sectores' && verFinanzas && (
              (analitica?.recurrencia_isp?.por_sector || []).length > 0 ? (
                <>
                  {/* Vista móvil */}
                  <div className="md:hidden divide-y divide-ink-100">
                    {analitica.recurrencia_isp.por_sector.map((s) => (
                      <div key={s.sector_id} className="p-4 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[13px] text-ink-900 truncate">
                            {s.sector}
                          </span>
                          <span className="font-mono text-[13px] font-bold text-ink-900 tabular shrink-0">
                            ${mxn(s.mrr)}
                          </span>
                        </div>
                        <div className="grid grid-cols-3 gap-2 text-[11px] tabular">
                          <div className="rounded-md bg-ink-50 border border-ink-100 px-2.5 py-1.5">
                            <div className="text-ink-500">Activos</div>
                            <div className="font-mono font-semibold text-emerald-700">{s.clientes_activos}</div>
                          </div>
                          <div className="rounded-md bg-ink-50 border border-ink-100 px-2.5 py-1.5">
                            <div className="text-ink-500">Suspendidos</div>
                            <div className="font-mono font-semibold text-ink-700">{s.clientes_suspendidos}</div>
                          </div>
                          <div className="rounded-md bg-ink-50 border border-ink-100 px-2.5 py-1.5">
                            <div className="text-ink-500">ARPU</div>
                            <div className="font-mono font-semibold text-ink-800">${mxn(s.arpu)}</div>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Vista escritorio */}
                  <div className="hidden md:block overflow-x-auto">
                    <table className="w-full text-left text-xs tabular">
                      <thead>
                        <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                          <th className="px-6 py-2.5">Sector</th>
                          <th className="px-5 py-2.5 text-right">Activos</th>
                          <th className="px-5 py-2.5 text-right">Suspendidos</th>
                          <th className="px-5 py-2.5 text-right">ARPU</th>
                          <th className="px-6 py-2.5 text-right">MRR mensual</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-ink-100">
                        {analitica.recurrencia_isp.por_sector.map((s) => (
                          <tr key={s.sector_id} className="hover:bg-ink-50/70 transition-colors">
                            <td className="px-6 py-3 font-medium text-ink-900">{s.sector}</td>
                            <td className="px-5 py-3 text-right font-mono text-emerald-700 font-semibold">
                              {s.clientes_activos}
                            </td>
                            <td className="px-5 py-3 text-right font-mono text-ink-600">
                              {s.clientes_suspendidos}
                            </td>
                            <td className="px-5 py-3 text-right font-mono text-ink-700">
                              ${mxn(s.arpu)}
                            </td>
                            <td className="px-6 py-3 text-right font-mono font-semibold text-ink-900">
                              ${mxn(s.mrr)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <div className="p-10 text-center text-xs text-ink-500">
                  Sin sectores activos registrados.
                </div>
              )
            )}
          </>
        )}
      </section>
    </div>
  );
}
