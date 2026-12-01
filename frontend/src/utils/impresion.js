// Generación e impresión directa de órdenes de servicio, notas de venta y recibos.
import api from '../services/api';
import { formatearFechaHora } from './fechas';
import { escapeHtml } from './html';

// Carga un documento HTML en un marco oculto y abre la ventana de impresión.
export function imprimirHtmlEnIframe(html, iframeId = 'iframe-impresion-directa', delayMs = 150) {
  let iframe = document.getElementById(iframeId);
  if (iframe) iframe.remove();

  iframe = document.createElement('iframe');
  iframe.id = iframeId;
  iframe.style.position = 'fixed';
  iframe.style.top = '-9999px';
  iframe.style.left = '-9999px';
  iframe.style.width = '1px';
  iframe.style.height = '1px';
  iframe.style.border = 'none';

  document.body.appendChild(iframe);
  const doc = iframe.contentWindow.document;
  doc.open();
  doc.write(html);
  doc.close();

  setTimeout(() => {
    iframe.contentWindow.focus();
    iframe.contentWindow.print();
  }, delayMs);
}

// Obtiene el recibo de pago desde el servidor y lo manda a imprimir.
export async function imprimirReciboPago(pagoId, copias = 1) {
  try {
    const res = await api.get(
      `/pagos/${pagoId}/imprimir?copias=${copias}&barra=false&autoprint=false`,
      { responseType: 'text' }
    );
    imprimirHtmlEnIframe(res.data, 'iframe-recibo-directo', 200);
    return true;
  } catch (err) {
    console.error('Error al generar impresión de recibo:', err);
    const base = api.defaults.baseURL || '';
    if (base) {
      window.open(
        `${base}/pagos/${pagoId}/imprimir?copias=${copias}&barra=true&autoprint=false`,
        '_blank'
      );
    }
    return false;
  }
}

// Imprime un vale de salida de material para técnicos en campo.
export async function imprimirValeMaterial(valeId) {
  try {
    const res = await api.get(`/inventario/vales/${valeId}/imprimir`, {
      responseType: 'text',
    });
    imprimirHtmlEnIframe(res.data, 'iframe-vale-directo', 150);
    return true;
  } catch (err) {
    console.error('Error al imprimir vale:', err);
    return false;
  }
}

const MESES_ES = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];

// Identifica si la orden corresponde a fibra, inalámbrico o servicio general.
function detectarVarianteOrden(orden) {
  if (!orden) return 'general';
  const tec = String(orden.tecnologia_plan || '').toLowerCase();
  const textos = [
    orden.concepto || '',
    orden.observaciones || '',
    ...(orden.detalles || []).map((d) => `${d.descripcion || ''} ${d.notas || ''}`),
  ]
    .join(' ')
    .toLowerCase();

  if (
    tec.includes('fibra') ||
    /fibra|modem|módem|ont|onu|drop|tensor|conector verde|conector azul/.test(textos)
  ) {
    return 'fibra';
  }
  if (
    orden.tipo === 'instalacion' ||
    tec.includes('inalambric') ||
    /antena|lite\s?beam|router|utp/.test(textos)
  ) {
    return 'inalambrico';
  }
  return 'general';
}

// Separa los equipos y materiales principales de los conceptos extra de una orden.
function extraerEquiposOrden(orden) {
  const detalles = orden?.detalles || [];
  const buscar = (regex) =>
    detalles.find((d) => regex.test(`${d.descripcion || ''} ${d.notas || ''}`.toLowerCase()));

  const antena = buscar(/antena|lite\s?beam|ubiquiti|mimosa|mikrotik|cpe|powerbeam|nanobeam/);
  const router = buscar(/router|tp[\s_-]?link|mercusys|tenda|wifi/);
  const cableUtp = buscar(/utp|cable(?!.*drop)/);
  const conectoresUtp = buscar(/rj45|conector(?!.*fibra)(?!.*verde)(?!.*azul)/);

  const modemFibra = buscar(/modem|módem|ont|onu|fibra.*equipo|huawei|zte|vsold/);
  const conectorVerde = buscar(/conector.*verde|apc|sc\/apc/);
  const conectorAzul = buscar(/conector.*azul|upc|sc\/upc/);
  const tensores = buscar(/tensor/);
  const cableDrop = buscar(/drop/);

  const usados = new Set(
    [
      antena,
      router,
      cableUtp,
      conectoresUtp,
      modemFibra,
      conectorVerde,
      conectorAzul,
      tensores,
      cableDrop,
    ].filter(Boolean)
  );
  const extras = detalles
    .filter((d) => !usados.has(d))
    .map((d) => {
      const cant = parseFloat(d.cantidad || 1);
      return `${Number.isInteger(cant) ? cant : cant.toFixed(1)} ${d.descripcion}`;
    });

  return {
    antena,
    router,
    cableUtp,
    conectoresUtp,
    modemFibra,
    conectorVerde,
    conectorAzul,
    tensores,
    cableDrop,
    extras,
  };
}

// Formatea una cantidad numérica sin decimales innecesarios.
function formatearNumeroCantidad(val) {
  if (val === null || val === undefined || val === '') return '';
  const n = parseFloat(val);
  if (Number.isNaN(n) || n <= 0) return '';
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

// Arma la sección de observaciones y lista de materiales según la variante de la orden.
function construirBloqueObservaciones(variante, orden) {
  const esBlanco = !orden;
  const eq = extraerEquiposOrden(orden);
  const mesesTxt = orden?.meses_incluidos ? String(orden.meses_incluidos).trim() : '';
  const extraParts = [...eq.extras];
  if (orden?.observaciones) extraParts.push(orden.observaciones);
  const extraTxt = extraParts.join(' · ');

  if (variante === 'inalambrico') {
    const serieAntena = eq.antena?.numero_serie || '';
    const modeloAntena = eq.antena ? eq.antena.descripcion : '';
    const modeloRouter = eq.router ? eq.router.descripcion : '';
    const cantUtp = formatearNumeroCantidad(eq.cableUtp?.cantidad);
    const cantConectores = formatearNumeroCantidad(eq.conectoresUtp?.cantidad);
    const instalado = !esBlanco;

    return `
      <div class="obs-lines">
        <div class="obs-row">
          <span><strong>1</strong> ANTENA LITE BEAM <span class="fill-line fill-md">${escapeHtml(modeloAntena)}</span></span>
          <span>SERIE: <span class="fill-line fill-md mono">${escapeHtml(serieAntena)}</span></span>
        </div>
        <div class="obs-row">
          <span><strong>1</strong> ROUTER TP_LINK <span class="fill-line fill-lg">${escapeHtml(modeloRouter)}</span></span>
        </div>
        <div class="obs-row obs-row-tight">
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantUtp)}</span> METROS DE CABLE UTP</span>
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantConectores)}</span> CONECTORES</span>
          <span><span class="fill-line fill-xs mono">${escapeHtml(mesesTxt)}</span> MES DE INTERNET <span class="obs-note">(comienza a partir de su fecha de instalación al próximo mes)</span></span>
        </div>
        <div class="obs-row">
          <span class="check-row"><span class="check-box">${instalado ? '✓' : ''}</span> INSTALACIÓN Y CONFIGURACIÓN</span>
        </div>
        <div class="obs-row">
          <span>EXTRA: <span class="fill-line fill-xl">${escapeHtml(extraTxt)}</span></span>
        </div>
      </div>
    `;
  }

  if (variante === 'fibra') {
    const modeloModem = eq.modemFibra ? eq.modemFibra.descripcion : '';
    const cantModem = formatearNumeroCantidad(eq.modemFibra?.cantidad);
    const macModem = eq.modemFibra?.numero_serie || eq.modemFibra?.notas || '';
    const cantVerde = formatearNumeroCantidad(eq.conectorVerde?.cantidad);
    const cantAzul = formatearNumeroCantidad(eq.conectorAzul?.cantidad);
    const cantTensores = formatearNumeroCantidad(eq.tensores?.cantidad);
    const cantDrop = formatearNumeroCantidad(eq.cableDrop?.cantidad);
    const instalado = !esBlanco;

    return `
      <div class="obs-lines">
        <div class="obs-row obs-grid-2">
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantModem)}</span> MODEM PARA FIBRA <span class="fill-line fill-sm">${escapeHtml(modeloModem)}</span></span>
          <span>MAC: <span class="fill-line fill-md mono">${escapeHtml(macModem)}</span></span>
        </div>
        <div class="obs-row obs-grid-2">
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantVerde)}</span> CONECTOR VERDE PARA FIBRA</span>
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantAzul)}</span> CONECTOR AZUL PARA FIBRA</span>
        </div>
        <div class="obs-row obs-grid-2">
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantTensores)}</span> TENSORES</span>
          <span><span class="fill-line fill-xs mono">${escapeHtml(cantDrop)}</span> METROS DE CABLE DROP</span>
        </div>
        <div class="obs-row">
          <span><span class="fill-line fill-xs mono">${escapeHtml(mesesTxt)}</span> MES DE INTERNET <span class="obs-note">(comienza a partir de su fecha de instalación al próximo mes)</span></span>
        </div>
        <div class="obs-row obs-grid-2">
          <span class="check-row"><span class="check-box">${instalado ? '✓' : ''}</span> INSTALACIÓN Y CONFIGURACIÓN</span>
          <span>EXTRA: <span class="fill-line fill-md">${escapeHtml(extraTxt)}</span></span>
        </div>
      </div>
    `;
  }

  // Variante General (Foto 1: orden abierta de servicio / mantenimiento)
  const lineasGeneral = [];
  if (orden?.observaciones) lineasGeneral.push(orden.observaciones);
  if ((orden?.detalles || []).length > 0) {
    lineasGeneral.push(
      (orden.detalles || [])
        .map((d) => {
          const cant = formatearNumeroCantidad(d.cantidad);
          const serie = d.numero_serie ? ` (Serie: ${d.numero_serie})` : '';
          return `${cant ? `${cant} × ` : ''}${d.descripcion}${serie}`;
        })
        .join(' · ')
    );
  }
  return `
    <div class="obs-general">
      ${lineasGeneral.length > 0 ? escapeHtml(lineasGeneral.join('\n')) : ''}
    </div>
  `;
}

// Arma el HTML de una copia media carta de la orden de servicio.
function construirCopiaOrdenHtml(orden, variante, logoUrl) {
  const folio = orden?.folio || '';
  const nombreCliente = orden?.nombre_cliente || '';
  const domicilio = orden?.direccion_cliente || '';
  const concepto = orden?.concepto || '';
  const telefono = orden?.telefono_cliente || '';
  const planPrecio =
    orden?.precio_plan !== null && orden?.precio_plan !== undefined
      ? parseFloat(orden.precio_plan).toFixed(2)
      : '';
  const planTexto = orden?.nombre_plan
    ? planPrecio
      ? `${planPrecio} (${orden.nombre_plan})`
      : orden.nombre_plan
    : planPrecio;

  const diaPago = orden?.dia_pago ? String(orden.dia_pago) : '';

  let proxDia = '';
  let proxMes = '';
  let proxAnio = '';
  const fechaBaseStr = orden?.fecha_vencimiento || null;
  if (fechaBaseStr) {
    const d = new Date(`${String(fechaBaseStr).slice(0, 10)}T00:00:00`);
    if (!Number.isNaN(d.getTime())) {
      proxDia = String(d.getDate()).padStart(2, '0');
      proxMes = MESES_ES[d.getMonth()] || '';
      proxAnio = String(d.getFullYear());
    }
  }

  const costoNum = orden ? parseFloat(orden.costo_total || orden.costo_mano_obra || 0) : 0;
  const costoStr = orden && costoNum > 0 ? costoNum.toFixed(2) : '';

  const fechaEntrega = orden?.fecha_entrega || orden?.fecha_programada || orden?.fecha_orden || '';
  const fechaEntregaStr = fechaEntrega
    ? new Date(`${String(fechaEntrega).slice(0, 10)}T00:00:00`).toLocaleDateString('es-MX', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      })
    : '';

  const bloqueObs = construirBloqueObservaciones(variante, orden);

  return `
    <section class="orden-copy">
      <div class="orden-header">
        <div class="logo-wrap">
          <img src="${logoUrl}" alt="TSEE" />
        </div>
        <div class="empresa-info">
          <div class="empresa-nombre">TECNO SERVICE EBEN-EZER</div>
          <div class="empresa-dir">Insurgentes 2 Prim sección</div>
          <div class="empresa-dir">
            Villa Tejúpam de la Unión. Tel:
            <span class="tel-rojo">9531281949</span> y <span class="tel-rojo">9512871670</span>
          </div>
        </div>
        <div class="titulo-box">ORDEN DE SERVICIO</div>
      </div>

      <div class="box box-datos">
        <div class="datos-izq">
          <div class="campo-linea">
            <span class="campo-label">Nombre del cliente:</span>
            <span class="campo-val">${escapeHtml(nombreCliente)}</span>
          </div>
          <div class="campo-linea">
            <span class="campo-label">Domicilio:</span>
            <span class="campo-val">${escapeHtml(domicilio)}</span>
          </div>
          <div class="campo-linea">
            <span class="campo-label">Concepto y Observaciones:</span>
            <span class="campo-val">${escapeHtml(concepto)}</span>
          </div>
        </div>
        <div class="datos-der">
          <div class="campo-linea">
            <span class="campo-label">Folio:</span>
            <span class="campo-val mono bold">${escapeHtml(folio)}</span>
          </div>
          <div class="campo-linea">
            <span class="campo-label">Tel:</span>
            <span class="campo-val mono">${escapeHtml(telefono)}</span>
          </div>
          <div class="campo-linea">
            <span class="campo-label">Plan $</span>
            <span class="campo-val mono">${escapeHtml(planTexto)}</span>
          </div>
          <div class="campo-linea">
            <span class="campo-label">Fecha de pago:</span>
            <span class="fill-line fill-xs mono">${escapeHtml(diaPago)}</span>
            <span class="campo-suffix">de cada mes</span>
          </div>
          <div class="campo-linea">
            <span class="campo-label">Próximo pago:</span>
            <span>El</span>
            <span class="fill-line fill-xxs mono">${escapeHtml(proxDia)}</span>
            <span>de</span>
            <span class="fill-line fill-sm">${escapeHtml(proxMes)}</span>
            <span>del</span>
            <span class="fill-line fill-xs mono">${escapeHtml(proxAnio || '202')}</span>
          </div>
        </div>
      </div>

      <div class="box box-obs">
        <div class="obs-izq">
          <div class="campo-label">Observaciones de servicio:</div>
          <div class="costo-linea">
            <span class="campo-label">Costo: $</span>
            <span class="campo-val mono bold">${escapeHtml(costoStr)}</span>
          </div>
        </div>
        <div class="obs-der">
          ${bloqueObs}
        </div>
      </div>

      <div class="firmas-row firmas-top">
        <div class="firma-col">
          <div class="firma-linea">${escapeHtml(nombreCliente)}</div>
          <div class="firma-label">Nombre y firma del cliente</div>
        </div>
        <div class="firma-col">
          <div class="firma-linea">${escapeHtml(orden?.nombre_tecnico || '')}</div>
          <div class="firma-label">Nombre y firma de recibido</div>
        </div>
      </div>

      <p class="clausula">
        El cliente queda enterado en las condiciones que entrega el equipo, aceptando los términos y condiciones de la empresa, la cual no se hace responsable después de los 30 días por cualquier aclaración o reclamo de su equipo.
      </p>

      <div class="firmas-row firmas-bottom">
        <div class="firma-col">
          <div class="firma-linea"></div>
          <div class="firma-label">Nombre y firma del cliente</div>
          <div class="firma-sub">Entrega del equipo</div>
        </div>
        <div class="firma-col">
          <div class="firma-linea mono">${escapeHtml(fechaEntregaStr)}</div>
          <div class="firma-label">Fecha de entrega</div>
        </div>
      </div>
    </section>
  `;
}

// Genera e imprime la orden de servicio en 2 copias media carta por hoja.
export function imprimirHojaServicio(orden, opciones = {}) {
  const variante = opciones.variante || detectarVarianteOrden(orden);
  const logoUrl = `${window.location.origin}/logo-tsee.png`;
  const titulo = orden?.folio
    ? `Orden de Servicio - ${orden.folio}`
    : `Orden de Servicio (${variante})`;

  const copia = construirCopiaOrdenHtml(orden, variante, logoUrl);

  const html = `<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>${escapeHtml(titulo)}</title>
  <style>
    @page {
      size: letter portrait;
      margin: 0;
    }
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: Arial, Helvetica, sans-serif;
    }
    html, body {
      background: #ffffff;
      color: #111827;
      font-size: 9.5px;
      line-height: 1.3;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }
    body {
      padding: 9mm 10mm;
    }
    .page-sheet {
      width: 100%;
      max-width: 196mm;
      margin: 0 auto;
    }
    .orden-copy {
      height: 127mm;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding: 2mm 0;
      page-break-inside: avoid;
      break-inside: avoid;
    }
    .cut-divider {
      border: 0;
      border-top: 1px dashed #cbd5e1;
      margin: 3.5mm 0;
    }
    .orden-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 4px;
    }
    .logo-wrap {
      width: 105px;
      height: 46px;
      display: flex;
      align-items: center;
      justify-content: flex-start;
      flex-shrink: 0;
    }
    .logo-wrap img {
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
    }
    .empresa-info {
      flex: 1;
      text-align: center;
    }
    .empresa-nombre {
      font-size: 13px;
      font-weight: 800;
      letter-spacing: 0.3px;
      color: #111827;
    }
    .empresa-dir {
      font-size: 9px;
      color: #1f2937;
      margin-top: 1px;
    }
    .tel-rojo {
      color: #b91c1c;
      font-weight: 700;
    }
    .titulo-box {
      border: 1px solid #111827;
      padding: 6px 10px;
      font-size: 10.5px;
      font-weight: 700;
      letter-spacing: 0.3px;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .box {
      border: 1px solid #111827;
      padding: 5px 8px;
    }
    .box-datos {
      display: grid;
      grid-template-columns: 1.45fr 1fr;
      gap: 10px;
      min-height: 25mm;
    }
    .datos-izq, .datos-der {
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 3px;
    }
    .campo-linea {
      display: flex;
      align-items: baseline;
      gap: 4px;
      font-size: 9px;
    }
    .campo-label {
      font-weight: 600;
      color: #111827;
      white-space: nowrap;
    }
    .campo-val {
      color: #111827;
      word-break: break-word;
    }
    .campo-suffix {
      white-space: nowrap;
    }
    .mono {
      font-family: Consolas, "Courier New", monospace;
    }
    .bold {
      font-weight: 700;
    }
    .fill-line {
      display: inline-block;
      border-bottom: 1px solid #374151;
      text-align: center;
      min-height: 11px;
      padding: 0 3px;
      line-height: 1.1;
    }
    .fill-xxs { min-width: 18px; }
    .fill-xs { min-width: 26px; }
    .fill-sm { min-width: 56px; }
    .fill-md { min-width: 82px; }
    .fill-lg { min-width: 140px; }
    .fill-xl { min-width: 220px; }
    .box-obs {
      display: grid;
      grid-template-columns: 36mm 1fr;
      gap: 8px;
      min-height: 29mm;
      margin-top: 4px;
    }
    .obs-izq {
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding-right: 4px;
    }
    .costo-linea {
      font-size: 10.5px;
      padding-bottom: 4px;
    }
    .obs-der {
      font-size: 8.3px;
      line-height: 1.45;
    }
    .obs-lines {
      display: flex;
      flex-direction: column;
      gap: 3px;
    }
    .obs-row {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 8px;
    }
    .obs-row-tight {
      gap: 6px;
    }
    .obs-grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
    }
    .obs-note {
      font-size: 7.5px;
      color: #374151;
    }
    .obs-general {
      white-space: pre-line;
      font-size: 9px;
      color: #111827;
      min-height: 24mm;
    }
    .check-row {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-weight: 600;
    }
    .check-box {
      display: inline-grid;
      place-items: center;
      width: 12px;
      height: 12px;
      border: 1px solid #b91c1c;
      font-size: 9px;
      font-weight: 700;
      color: #111827;
      line-height: 1;
    }
    .firmas-row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 36px;
      padding: 0 18px;
      text-align: center;
    }
    .firmas-top {
      margin-top: 10px;
    }
    .firmas-bottom {
      margin-top: 8px;
    }
    .firma-col {
      display: flex;
      flex-direction: column;
      align-items: center;
    }
    .firma-linea {
      width: 100%;
      min-height: 13px;
      border-bottom: 1px solid #111827;
      font-size: 8.5px;
      color: #1f2937;
      padding-bottom: 1px;
    }
    .firma-label {
      font-size: 8.5px;
      color: #111827;
      margin-top: 2px;
    }
    .firma-sub {
      font-size: 8px;
      color: #374151;
    }
    .clausula {
      font-size: 8px;
      color: #1f2937;
      line-height: 1.3;
      margin: 4px 0 2px 0;
    }
  </style>
</head>
<body>
  <div class="page-sheet">
    ${copia}
    <hr class="cut-divider" />
    ${copia}
  </div>
</body>
</html>`;

  imprimirHtmlEnIframe(html, 'iframe-hoja-servicio', 220);
}

// Imprime una orden de servicio en blanco para llenado manual en campo.
export function imprimirFormatoOrdenBlanco(variante = 'general') {
  imprimirHojaServicio(null, { variante });
}


// Genera e imprime una nota de venta en mostrador.
export function imprimirTicketVenta(venta) {
  if (!venta) return;

  const fechaStr = formatearFechaHora(venta.creado_en || venta.fecha_venta || new Date());
  const logoUrl = `${window.location.origin}/logo-tsee.png`;

  const renglonesHtml = (venta.detalles || [])
    .map(
      (d) => `
      <tr>
        <td style="padding: 5px 6px; border-bottom: 1px solid #e2e8f0; font-family: Consolas, monospace; text-align: center;">${parseFloat(d.cantidad).toFixed(2)}</td>
        <td style="padding: 5px 6px; border-bottom: 1px solid #e2e8f0; font-weight: 600;">${escapeHtml(d.nombre_producto)}</td>
        <td style="padding: 5px 6px; border-bottom: 1px solid #e2e8f0; text-align: right; font-family: Consolas, monospace;">MX$${parseFloat(d.precio_unitario).toFixed(2)}</td>
        <td style="padding: 5px 6px; border-bottom: 1px solid #e2e8f0; text-align: right; font-family: Consolas, monospace; font-weight: 700;">MX$${parseFloat(d.subtotal).toFixed(2)}</td>
      </tr>
    `
    )
    .join('');

  const descuentoNum = parseFloat(venta.descuento) || 0;
  const descuentoHtml =
    descuentoNum > 0
      ? `
      <div style="display: flex; justify-content: space-between; font-size: 10px; color: #475569; margin-bottom: 4px; padding: 0 2px;">
        <span>Descuento:</span>
        <span style="font-family: Consolas, monospace;">-MX$${descuentoNum.toFixed(2)}</span>
      </div>
    `
      : '';

  const html = `<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Nota de Venta #${escapeHtml(venta.id)}</title>
  <style>
    @page {
      size: letter portrait;
      margin: 0;
    }
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }
    html, body {
      background: #ffffff !important;
      color: #111827 !important;
      font-size: 10.5px;
      line-height: 1.35;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }
    body {
      padding: 12mm 14mm;
    }
    .ticket-container {
      width: 100%;
      max-width: 165mm;
      margin: 0 auto;
    }
    .ticket-card {
      border: 1px solid #111827;
      padding: 12px 14px;
      background: #ffffff;
    }
    .ticket-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      border-bottom: 1px solid #111827;
      padding-bottom: 8px;
      margin-bottom: 8px;
    }
    .logo-wrap {
      width: 92px;
      height: 40px;
      display: flex;
      align-items: center;
      flex-shrink: 0;
    }
    .logo-wrap img {
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
    }
    .empresa-info {
      flex: 1;
      text-align: center;
    }
    .empresa-nombre {
      font-size: 13px;
      font-weight: 800;
      letter-spacing: 0.2px;
    }
    .empresa-sub {
      font-size: 8.8px;
      color: #374151;
      margin-top: 1px;
    }
    .tel-rojo {
      color: #b91c1c;
      font-weight: 700;
    }
    .folio-box {
      border: 1px solid #111827;
      padding: 5px 8px;
      text-align: center;
      flex-shrink: 0;
    }
    .folio-label {
      font-size: 8.5px;
      font-weight: 700;
      letter-spacing: 0.3px;
    }
    .folio-num {
      font-family: Consolas, monospace;
      font-size: 11px;
      font-weight: 800;
    }
    .meta-bar {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4px 12px;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      padding: 6px 8px;
      margin-bottom: 8px;
      font-size: 9.8px;
    }
    .table-articulos {
      width: 100%;
      border-collapse: collapse;
      margin-bottom: 8px;
      font-size: 9.8px;
    }
    .table-articulos th {
      background: #f1f5f9;
      color: #111827;
      font-weight: 700;
      padding: 5px 6px;
      border-top: 1px solid #cbd5e1;
      border-bottom: 1.5px solid #111827;
      text-align: left;
    }
    .totals-box {
      border: 1px solid #111827;
      padding: 6px 10px;
      margin-bottom: 6px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: #f8fafc;
    }
    .total-amount {
      font-family: Consolas, monospace;
      font-size: 13px;
      font-weight: 800;
      color: #111827;
    }
  </style>
</head>
<body>
  <div class="ticket-container">
    <div class="ticket-card">
      <div class="ticket-header">
        <div class="logo-wrap">
          <img src="${logoUrl}" alt="Tecno Service Eben-Ezer" />
        </div>
        <div class="empresa-info">
          <div class="empresa-nombre">TECNO SERVICE EBEN-EZER</div>
          <div class="empresa-sub">Insurgentes 2 Prim sección · Villa Tejúpam de la Unión</div>
          <div class="empresa-sub">
            RFC: CUPL901126IF7 · Tel: <span class="tel-rojo">9531281949</span> y <span class="tel-rojo">9512871670</span>
          </div>
        </div>
        <div class="folio-box">
          <div class="folio-label">NOTA DE VENTA</div>
          <div class="folio-num">#${escapeHtml(venta.id)}</div>
        </div>
      </div>

      <div class="meta-bar">
        <div><strong>Cliente:</strong> ${escapeHtml(venta.nombre_comprador_snapshot || 'Público en General')}</div>
        <div><strong>Fecha:</strong> <span style="font-family: Consolas, monospace;">${escapeHtml(fechaStr)}</span></div>
        <div><strong>Método de pago:</strong> ${escapeHtml((venta.metodo_pago || 'efectivo').toUpperCase())}</div>
        <div><strong>Concepto:</strong> Venta en mostrador</div>
      </div>

      <table class="table-articulos">
        <thead>
          <tr>
            <th style="width: 14%; text-align: center;">Cant.</th>
            <th style="width: 48%;">Artículo</th>
            <th style="width: 18%; text-align: right;">Unitario</th>
            <th style="width: 20%; text-align: right;">Total</th>
          </tr>
        </thead>
        <tbody>
          ${renglonesHtml}
        </tbody>
      </table>
      ${descuentoHtml}
      <div class="totals-box">
        <span style="font-size: 10.5px; font-weight: 700;">TOTAL COBRADO</span>
        <span class="total-amount">MX$${parseFloat(venta.total).toFixed(2)}</span>
      </div>
      <div style="text-align: center; font-size: 8.5px; color: #4b5563; margin-top: 6px;">
        ¡Gracias por su preferencia! · Tecno Service Eben-Ezer
      </div>
    </div>
  </div>
</body>
</html>`;

  imprimirHtmlEnIframe(html, 'iframe-ticket-directo', 200);
}
