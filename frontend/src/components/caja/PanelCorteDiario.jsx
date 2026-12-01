// Corte de caja por dia, mes o rango con impresion limpia y exportacion a Excel.
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Calendar, RefreshCw, Printer, AlertCircle, FileSpreadsheet, Loader2 } from 'lucide-react';
import api from '../../services/api';
import { Skeleton, SkeletonTableRows } from '../ui';
import { escapeHtml } from '../../utils/html';

// Fechas en hora local (toISOString usa UTC y adelanta el día por la noche en México)
const pad = (n) => String(n).padStart(2, '0');
const hoyLocal = () => {
  const d = new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};
const mesActualLocal = () => hoyLocal().slice(0, 7);

// Calcula el primer y último día del mes indicado en formato YYYY-MM.
const rangoDeMes = (mes) => {
  const [y, m] = mes.split('-').map(Number);
  const ultimo = new Date(y, m, 0).getDate();
  return { desde: `${mes}-01`, hasta: `${mes}-${pad(ultimo)}` };
};

const MESES = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];

const ANIO_ACTUAL = new Date().getFullYear();
const ANIOS = Array.from({ length: 5 }, (_, i) => ANIO_ACTUAL - i);

const OPCIONES_PERIODO = [
  { id: 'hoy', label: 'Hoy' },
  { id: 'este_mes', label: 'Este mes' },
  { id: 'mes', label: 'Por mes...' },
  { id: 'anio', label: 'Por año...' },
  { id: 'rango', label: 'Rango de fechas...' },
];

// Devuelve un texto legible para mostrar el periodo seleccionado en pantalla e impresión.
const etiquetaPeriodo = (modo, { fecha, mes, anio, desde, hasta }) => {
  if (modo === 'hoy') return fecha;
  if (modo === 'este_mes') {
    const [y, m] = mesActualLocal().split('-').map(Number);
    return `${MESES[m - 1]} ${y}`;
  }
  if (modo === 'mes' && mes) {
    const [y, m] = mes.split('-').map(Number);
    return `${MESES[m - 1]} ${y}`;
  }
  if (modo === 'anio') return `Año ${anio}`;
  if (modo === 'rango') return `${desde} al ${hasta}`;
  return fecha;
};

const fmt = (n) => Number(n || 0).toFixed(2);

// Genera el documento HTML del corte de caja y abre la impresión mediante un iframe oculto.
const imprimirCorteCaja = (
  corte,
  { tituloDocumento, encabezadoImpresion, columnaPersona = 'Cliente', periodoTexto }
) => {
  if (!corte) return;
  const multiDia = (corte.dias || 1) > 1;
  const periodo = periodoTexto || corte.fecha;

  const filasMovs = (corte.movimientos || [])
    .map(
      (m) => `
      <tr>
        <td class="mono">${multiDia ? `${escapeHtml(m.fecha)} ` : ''}${escapeHtml(m.hora)}</td>
        <td class="mono b">${escapeHtml(m.folio)}</td>
        <td>${escapeHtml(m.cliente)}</td>
        <td class="muted">${escapeHtml(m.concepto)}</td>
        <td class="cap">${escapeHtml(m.metodo)}</td>
        <td class="mono b r">$${fmt(m.monto)}</td>
      </tr>`
    )
    .join('');

  const filasDias = multiDia
    ? (corte.totales_por_dia || [])
        .map(
          (d) => `
      <tr>
        <td class="mono">${escapeHtml(d.fecha)}</td>
        <td class="mono r">${Number(d.operaciones || 0)}</td>
        <td class="mono b r">$${fmt(d.total)}</td>
      </tr>`
        )
        .join('')
    : '';

  const logoUrl = `${window.location.origin}/logo-tsee.png`;

  const html = `<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>${escapeHtml(tituloDocumento)} - ${escapeHtml(periodo)}</title>
  <style>
    @page { size: letter portrait; margin: 0; }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 10.5px; }
    body { padding: 14mm 14mm; color: #111827; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .header { border-bottom: 1px solid #cbd5e1; padding-bottom: 10px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .logo-wrap { width: 96px; height: 42px; display: flex; align-items: center; flex-shrink: 0; }
    .logo-wrap img { max-width: 100%; max-height: 100%; object-fit: contain; }
    .empresa-info { flex: 1; text-align: center; }
    .empresa-nombre { font-size: 13.5px; font-weight: 800; letter-spacing: 0.2px; }
    .empresa-dir { font-size: 9px; color: #475569; margin-top: 1px; }
    .tel-rojo { color: #b91c1c; font-weight: 700; }
    .doc-meta { text-align: right; font-size: 9.5px; color: #475569; flex-shrink: 0; }
    .doc-badge { font-size: 11px; font-weight: 700; color: #111827; text-transform: uppercase; letter-spacing: 0.3px; margin-bottom: 3px; }
    .sub-bar { display: flex; justify-content: space-between; align-items: center; padding: 4px 0 8px; margin-bottom: 10px; font-size: 10px; color: #334155; }
    .grid-totales { display: grid; grid-template-columns: repeat(4, 1fr); border-top: 1px solid #e2e8f0; border-bottom: 1px solid #cbd5e1; margin-bottom: 14px; }
    .box { padding: 8px 10px; border-right: 1px solid #e2e8f0; }
    .box:last-child { border-right: 0; }
    .box-total { background: #f8fafc; }
    .box-title { font-size: 9px; color: #64748b; }
    .box-val { font-size: 13.5px; font-weight: 700; font-family: Consolas, monospace; margin-top: 2px; font-variant-numeric: tabular-nums; color: #0f172a; }
    h3 { font-size: 11px; margin: 12px 0 4px; font-weight: 700; }
    table { width: 100%; border-collapse: collapse; margin-top: 4px; font-size: 10px; }
    th { background: #f8fafc; padding: 6px 8px; text-align: left; border-top: 1px solid #e2e8f0; border-bottom: 1px solid #94a3b8; font-weight: 600; color: #334155; }
    td { padding: 5px 8px; border-bottom: 1px solid #f1f5f9; }
    .mono { font-family: Consolas, monospace; font-variant-numeric: tabular-nums; }
    .b { font-weight: 700; } .r { text-align: right; } .muted { color: #475569; } .cap { text-transform: capitalize; }
    .dias { width: 52%; }
  </style>
</head>
<body>
  <div class="header">
    <div class="logo-wrap">
      <img src="${logoUrl}" alt="Tecno Service Eben-Ezer" />
    </div>
    <div class="empresa-info">
      <div class="empresa-nombre">TECNO SERVICE EBEN-EZER</div>
      <div class="empresa-dir">Insurgentes 2 Prim sección · Villa Tejúpam de la Unión</div>
      <div class="empresa-dir">
        RFC: CUPL901126IF7 · Tel: <span class="tel-rojo">9531281949</span> y <span class="tel-rojo">9512871670</span>
      </div>
    </div>
    <div class="doc-meta">
      <div class="doc-badge">${escapeHtml(tituloDocumento)}</div>
      <div class="mono">Emitido: ${escapeHtml(new Date().toLocaleString('es-MX'))}</div>
    </div>
  </div>

  <div class="sub-bar">
    <div><strong>${escapeHtml(encabezadoImpresion)}</strong></div>
    <div>Periodo: <strong>${escapeHtml(periodo)}</strong> · Operaciones: <strong class="mono">${Number(corte.total_operaciones || 0)}</strong></div>
  </div>

  <div class="grid-totales">
    <div class="box"><div class="box-title">Efectivo</div><div class="box-val">MX$${fmt(corte.totales_por_metodo.efectivo_total)}</div></div>
    <div class="box"><div class="box-title">Transferencias SPEI</div><div class="box-val">MX$${fmt(corte.totales_por_metodo.spei_total)}</div></div>
    <div class="box"><div class="box-title">Tarjetas</div><div class="box-val">MX$${fmt(corte.totales_por_metodo.tarjeta_total)}</div></div>
    <div class="box box-total"><div class="box-title">${multiDia ? 'Total del periodo' : 'Total del día'}</div><div class="box-val">MX$${fmt(corte.gran_total)}</div></div>
  </div>

  ${
    multiDia
      ? `<h3>Totales por día</h3>
  <table class="dias">
    <thead><tr><th>Fecha</th><th class="r">Operaciones</th><th class="r">Total</th></tr></thead>
    <tbody>${filasDias}</tbody>
  </table>
  <h3>Movimientos</h3>`
      : ''
  }

  <table style="table-layout: fixed;">
    <thead>
      <tr>
        <th style="width: ${multiDia ? '16%' : '9%'};">${multiDia ? 'Fecha y hora' : 'Hora'}</th>
        <th style="width: 12%;">Folio</th>
        <th style="width: ${multiDia ? '24%' : '27%'};">${escapeHtml(columnaPersona)}</th>
        <th style="width: ${multiDia ? '23%' : '27%'};">Concepto</th>
        <th style="width: 12%;">Método</th>
        <th style="width: 13%;" class="r">Monto</th>
      </tr>
    </thead>
    <tbody>${filasMovs}</tbody>
  </table>
</body>
</html>`;

  const iframeId = 'iframe-corte-directo';
  let iframe = document.getElementById(iframeId);
  if (iframe) iframe.remove();
  iframe = document.createElement('iframe');
  iframe.id = iframeId;
  Object.assign(iframe.style, {
    position: 'fixed',
    top: '-9999px',
    left: '-9999px',
    width: '1px',
    height: '1px',
    border: 'none',
  });
  document.body.appendChild(iframe);
  const doc = iframe.contentWindow.document;
  doc.open();
  doc.write(html);
  doc.close();
  setTimeout(() => {
    iframe.contentWindow.focus();
    iframe.contentWindow.print();
  }, 150);
};

// Panel que consulta totales y movimientos de caja por día, mes, año o rango de fechas.
export default function PanelCorteDiario({
  modulo,
  tituloDocumento,
  encabezadoImpresion,
  columnaPersona = 'Cliente',
  mensajeVacio,
}) {
  const [modo, setModo] = useState('hoy');
  const [fecha] = useState(hoyLocal);
  const [mes, setMes] = useState(mesActualLocal);
  const [anio, setAnio] = useState(ANIO_ACTUAL);
  const [desde, setDesde] = useState(() => `${mesActualLocal()}-01`);
  const [hasta, setHasta] = useState(hoyLocal);

  const [corte, setCorte] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [exportandoExcel, setExportandoExcel] = useState(false);
  const [error, setError] = useState('');

  const rangoInvalido = modo === 'rango' && (!desde || !hasta || desde > hasta);

  const params = useMemo(() => {
    const base = { modulo };
    if (modo === 'hoy') {
      return { ...base, fecha };
    }
    if (modo === 'este_mes') {
      const r = rangoDeMes(mesActualLocal());
      return { ...base, fecha_desde: r.desde, fecha_hasta: r.hasta };
    }
    if (modo === 'mes' && mes) {
      const r = rangoDeMes(mes);
      return { ...base, fecha_desde: r.desde, fecha_hasta: r.hasta };
    }
    if (modo === 'anio') {
      return { ...base, fecha_desde: `${anio}-01-01`, fecha_hasta: `${anio}-12-31` };
    }
    if (modo === 'rango') {
      return { ...base, fecha_desde: desde, fecha_hasta: hasta };
    }
    return { ...base, fecha };
  }, [modulo, modo, fecha, mes, anio, desde, hasta]);

  const consultar = useCallback(async () => {
    if (rangoInvalido) return;
    setCargando(true);
    setError('');
    try {
      const res = await api.get('/pagos/corte-diario', { params });
      setCorte(res.data);
    } catch (err) {
      const detalle = err.response?.data?.detail;
      setError(typeof detalle === 'string' ? detalle : 'No se pudo cargar el corte de caja.');
      setCorte(null);
    } finally {
      setCargando(false);
    }
  }, [params, rangoInvalido]);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) consultar();
    });
    return () => {
      activo = false;
    };
  }, [consultar]);

  const periodoTexto = etiquetaPeriodo(modo, { fecha, mes, anio, desde, hasta });
  const multiDia = (corte?.dias || 1) > 1;

  // Descarga el corte de caja actual en un archivo Excel (.xlsx).
  const exportarExcel = async () => {
    if (exportandoExcel || rangoInvalido) return;
    setExportandoExcel(true);
    setError('');
    try {
      const res = await api.get('/pagos/corte-diario/excel', {
        params: {
          ...params,
          titulo: tituloDocumento,
          columna_persona: columnaPersona,
          periodo_texto: periodoTexto,
        },
        responseType: 'blob',
      });
      const blob = new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      const sufijoMod = (modulo || 'general').toLowerCase();
      const rangoArchivo = params.fecha || `${params.fecha_desde}_al_${params.fecha_hasta}`;
      a.href = url;
      a.download = `corte_${sufijoMod}_${rangoArchivo}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError('No se pudo generar el archivo Excel del corte de caja.');
    } finally {
      setExportandoExcel(false);
    }
  };

  return (
    <div className="card p-5 space-y-5">
      {/* Selector de periodo */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-ink-100 pb-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-ink-400 shrink-0" />
            <select
              value={modo}
              onChange={(e) => setModo(e.target.value)}
              className="input text-xs py-1.5 px-3 font-medium bg-white border border-ink-200 rounded-lg cursor-pointer"
              aria-label="Periodo del corte"
            >
              {OPCIONES_PERIODO.map((op) => (
                <option key={op.id} value={op.id}>
                  {op.label}
                </option>
              ))}
            </select>
          </div>

          {modo === 'mes' && (
            <input
              type="month"
              value={mes}
              max={mesActualLocal()}
              onChange={(e) => e.target.value && setMes(e.target.value)}
              className="input text-xs py-1.5 px-2.5 font-mono cursor-pointer w-auto"
              aria-label="Seleccionar mes"
            />
          )}

          {modo === 'anio' && (
            <select
              value={anio}
              onChange={(e) => setAnio(Number(e.target.value))}
              className="input text-xs py-1.5 px-2.5 font-mono cursor-pointer w-auto"
              aria-label="Seleccionar año"
            >
              {ANIOS.map((y) => (
                <option key={y} value={y}>
                  Año {y}
                </option>
              ))}
            </select>
          )}

          {modo === 'rango' && (
            <div className="flex flex-wrap items-center gap-1.5">
              <input
                type="date"
                value={desde}
                max={hasta || hoyLocal()}
                onChange={(e) => setDesde(e.target.value)}
                className="input text-xs py-1.5 px-2.5 font-mono cursor-pointer w-full sm:w-auto"
                aria-label="Fecha inicial"
              />
              <span className="text-xs text-ink-400">a</span>
              <input
                type="date"
                value={hasta}
                min={desde}
                max={hoyLocal()}
                onChange={(e) => setHasta(e.target.value)}
                className="input text-xs py-1.5 px-2.5 font-mono cursor-pointer w-full sm:w-auto"
                aria-label="Fecha final"
              />
            </div>
          )}

          <button
            type="button"
            onClick={consultar}
            disabled={cargando || rangoInvalido}
            className="btn btn-secondary text-xs flex items-center justify-center p-2 cursor-pointer text-ink-500 hover:text-ink-800"
            title="Actualizar datos"
            aria-label="Actualizar datos"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${cargando ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {corte && !cargando && (
          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
            <button
              type="button"
              onClick={exportarExcel}
              disabled={exportandoExcel}
              className="btn btn-secondary text-xs flex items-center gap-1.5 cursor-pointer py-1.5 px-3"
              title="Descargar corte en Excel (.xlsx)"
            >
              {exportandoExcel ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-ink-500" />
              ) : (
                <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-700" />
              )}
              <span>{exportandoExcel ? 'Generando...' : 'Exportar Excel'}</span>
            </button>

            <button
              type="button"
              onClick={() =>
                imprimirCorteCaja(corte, {
                  tituloDocumento,
                  encabezadoImpresion,
                  columnaPersona,
                  periodoTexto,
                })
              }
              className="btn btn-primary text-xs flex items-center gap-1.5 cursor-pointer py-1.5 px-3.5"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>Imprimir corte</span>
            </button>
          </div>
        )}
      </div>

      {rangoInvalido && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>La fecha inicial debe ser anterior o igual a la fecha final.</span>
        </div>
      )}

      {error && !rangoInvalido && (
        <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {cargando ? (
        <div role="status" aria-label="Cargando corte de caja" className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {['Efectivo', 'Transferencias SPEI', 'Tarjetas', 'Total'].map((label) => (
              <div key={label} className="p-4 rounded-xl border border-ink-200 bg-white flex flex-col justify-between gap-2">
                <span className="text-[12px] font-medium text-ink-500">{label}</span>
                <Skeleton className="h-6 w-28" />
              </div>
            ))}
          </div>

          <div className="space-y-3">
            <h4 className="text-xs font-semibold text-ink-900">Movimientos</h4>
            <div className="space-y-2.5 md:hidden">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div key={idx} className="rounded-xl border border-ink-200 bg-white p-3.5 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1.5">
                      <Skeleton className="h-3.5 w-36" />
                      <Skeleton className="h-2.5 w-44" />
                    </div>
                    <Skeleton className="h-4 w-16" />
                  </div>
                  <div className="flex items-center justify-between pt-2 border-t border-ink-100">
                    <Skeleton className="h-3 w-32" />
                    <Skeleton className="h-5 w-20 rounded-md" />
                  </div>
                </div>
              ))}
            </div>

            <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
              <table className="w-full table-fixed text-left text-xs tabular">
                <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <tr>
                    <th className="w-[14%] px-4 py-3 font-medium">Hora</th>
                    <th className="w-[12%] px-4 py-3 font-medium">Folio</th>
                    <th className="w-[24%] px-4 py-3 font-medium">{columnaPersona}</th>
                    <th className="w-[24%] px-4 py-3 font-medium">Concepto</th>
                    <th className="w-[13%] px-4 py-3 font-medium">Método</th>
                    <th className="w-[13%] px-4 py-3 font-medium text-right">Monto</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 bg-white">
                  <SkeletonTableRows
                    rows={5}
                    columns={[
                      { type: 'mono-sm', tdClass: 'px-4 py-3' },
                      { type: 'mono-sm', tdClass: 'px-4 py-3' },
                      { type: 'text', width: 'w-36', tdClass: 'px-4 py-3' },
                      { type: 'text', width: 'w-40', tdClass: 'px-4 py-3' },
                      { type: 'text', width: 'w-20', tdClass: 'px-4 py-3' },
                      { type: 'price-right', align: 'right', tdClass: 'px-4 py-3' },
                    ]}
                  />
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : corte ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: 'Efectivo', valor: corte.totales_por_metodo.efectivo_total },
              { label: 'Transferencias SPEI', valor: corte.totales_por_metodo.spei_total },
              { label: 'Tarjetas', valor: corte.totales_por_metodo.tarjeta_total },
            ].map((k) => (
              <div key={k.label} className="p-4 rounded-xl border border-ink-200 bg-white flex flex-col justify-between gap-2">
                <span className="text-[12px] font-medium text-ink-500">{k.label}</span>
                <p className="text-xl font-bold font-mono text-ink-900 tabular">${fmt(k.valor)}</p>
              </div>
            ))}
            <div className="p-4 rounded-xl border border-ink-200 bg-white flex flex-col justify-between gap-2">
              <span className="text-[12px] font-medium text-ink-500">
                {multiDia ? 'Total del periodo' : 'Total del día'}
              </span>
              <p className="text-xl font-bold font-mono text-emerald-700 tabular">${fmt(corte.gran_total)}</p>
            </div>
          </div>

          {multiDia && corte.totales_por_dia?.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold text-ink-900">Totales por día</h4>
              </div>
              <div className="overflow-x-auto rounded-xl border border-ink-200 max-h-64 overflow-y-auto">
                <table className="w-full text-left text-xs tabular">
                  <thead className="sticky top-0 border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Fecha</th>
                      <th className="px-4 py-2.5 font-medium text-right">Operaciones</th>
                      <th className="px-4 py-2.5 font-medium text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100 bg-white">
                    {corte.totales_por_dia.map((d) => (
                      <tr key={d.fecha} className="hover:bg-ink-50/50">
                        <td className="px-4 py-2.5 font-mono text-ink-700">{d.fecha}</td>
                        <td className="px-4 py-2.5 font-mono text-right text-ink-600">{d.operaciones}</td>
                        <td className="px-4 py-2.5 font-mono font-semibold text-right text-ink-900">
                          ${fmt(d.total)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-semibold text-ink-900">Movimientos</h4>
            </div>

            {corte.movimientos.length === 0 ? (
              <div className="py-12 text-center text-xs text-ink-400">{mensajeVacio}</div>
            ) : (
              <>
                <div className="space-y-2.5 md:hidden">
                  {corte.movimientos.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-xl border border-ink-200 bg-white p-3.5 space-y-2 text-xs tabular"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="font-semibold text-ink-900 truncate">{m.cliente}</p>
                          <p className="text-[11px] text-ink-500 mt-0.5 line-clamp-2">{m.concepto}</p>
                        </div>
                        <span className="font-mono font-bold text-ink-900 shrink-0">
                          ${fmt(m.monto)}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-ink-100 text-[11px] text-ink-500">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-semibold text-ink-800">{m.folio}</span>
                          <span>·</span>
                          <span className="font-mono">
                            {multiDia ? `${m.fecha} ${m.hora}` : m.hora}
                          </span>
                        </div>
                        <span className="capitalize rounded-md bg-ink-100 px-2 py-0.5 font-medium text-ink-700">
                          {m.metodo}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200 max-h-[32rem] overflow-y-auto">
                  <table className="w-full table-fixed text-left text-xs tabular">
                    <thead className="sticky top-0 border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                      <tr>
                        <th className={`${multiDia ? 'w-[16%]' : 'w-[10%]'} px-4 py-3 font-medium`}>
                          {multiDia ? 'Fecha y hora' : 'Hora'}
                        </th>
                        <th className="w-[12%] px-4 py-3 font-medium">Folio</th>
                        <th className={`${multiDia ? 'w-[23%]' : 'w-[26%]'} px-4 py-3 font-medium`}>{columnaPersona}</th>
                        <th className={`${multiDia ? 'w-[23%]' : 'w-[26%]'} px-4 py-3 font-medium`}>Concepto</th>
                        <th className="w-[13%] px-4 py-3 font-medium">Método</th>
                        <th className="w-[13%] px-4 py-3 font-medium text-right">Monto</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-ink-100 bg-white">
                      {corte.movimientos.map((m) => (
                        <tr key={m.id} className="hover:bg-ink-50/50 transition-colors">
                          <td className="px-4 py-3 font-mono text-ink-500">
                            {multiDia ? `${m.fecha} ${m.hora}` : m.hora}
                          </td>
                          <td className="px-4 py-3 font-mono font-bold text-ink-900">{m.folio}</td>
                          <td className="px-4 py-3 font-medium text-ink-900 truncate">{m.cliente}</td>
                          <td className="px-4 py-3 text-ink-600 truncate">{m.concepto}</td>
                          <td className="px-4 py-3 capitalize text-ink-700">{m.metodo}</td>
                          <td className="px-4 py-3 text-right font-mono font-bold text-ink-900">${fmt(m.monto)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
