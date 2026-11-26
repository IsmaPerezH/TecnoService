import api from '../services/api';
import { formatearFechaHora } from './fechas';
import { escapeHtml } from './html';

/**
 * Inyecta un documento HTML en un iframe oculto y dispara la ventana de impresión.
 */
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

/**
 * Obtiene el HTML del recibo de pago desde la API y lo imprime directamente.
 */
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

/**
 * Imprime directamente un vale de salida de material a campo.
 */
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

/**
 * Genera e imprime la hoja de entrega y orden de servicio de instalación.
 */
export function imprimirHojaServicio(orden) {
  if (!orden) return;

  const fechaStr = orden.fecha_orden
    ? new Date(orden.fecha_orden).toLocaleDateString('es-MX', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      })
    : new Date().toLocaleDateString('es-MX');

  const renglonesMateriales = (orden.detalles || [])
    .map(
      (d) => `
      <tr>
        <td style="padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-weight: 600;">${escapeHtml(d.descripcion)}</td>
        <td style="padding: 5px 8px; border-bottom: 1px solid #e2e8f0; text-align: center; font-variant-numeric: tabular-nums;">${parseFloat(d.cantidad || 0)}</td>
        <td style="padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-family: 'JetBrains Mono', monospace; font-size: 10px;">${escapeHtml(d.numero_serie || '—')}</td>
        <td style="padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-family: 'JetBrains Mono', monospace; font-size: 10px;">${escapeHtml(d.notas || '—')}</td>
      </tr>
    `
    )
    .join('');

  const html = `<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Hoja de Servicio - ${escapeHtml(orden.folio)}</title>
  <style>
    @page { size: letter portrait; margin: 10mm 14mm; }
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }
    body { background: #ffffff; color: #0f172a; font-size: 11px; line-height: 1.4; }
    .sheet { width: 100%; max-width: 190mm; margin: 0 auto; border: 1.5px solid #0f172a; border-radius: 4px; padding: 7mm 8mm; }
    .header { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #0f172a; padding-bottom: 6px; margin-bottom: 8px; }
    .company-title { font-size: 14px; font-weight: 800; color: #0f172a; letter-spacing: -0.2px; }
    .company-sub { font-size: 9px; color: #475569; line-height: 1.3; }
    .folio-box { text-align: right; }
    .folio-number { font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 800; color: #0f172a; }
    .folio-date { font-size: 9.5px; color: #475569; }
    .section-title { font-size: 10px; font-weight: 800; text-transform: uppercase; background: #f1f5f9; color: #0f172a; padding: 3px 6px; border-left: 3px solid #0f172a; margin: 8px 0 5px 0; letter-spacing: 0.3px; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 10.5px; }
    .info-row { display: flex; gap: 4px; margin-bottom: 2.5px; }
    .info-label { font-weight: 700; color: #334155; min-width: 95px; }
    .table-equipos { width: 100%; border-collapse: collapse; margin-top: 4px; font-size: 10px; }
    .table-equipos th { background: #f8fafc; border-top: 1px solid #0f172a; border-bottom: 1.5px solid #0f172a; padding: 4px 8px; text-align: left; font-weight: 700; color: #0f172a; }
    .terms-box { border: 1px solid #cbd5e1; border-radius: 3px; background: #f8fafc; padding: 5px 8px; margin-top: 8px; font-size: 8.5px; color: #475569; line-height: 1.3; }
    .signatures { display: grid; grid-template-columns: 1fr 1fr; gap: 30px; margin-top: 28px; text-align: center; }
    .sign-line { border-top: 1.5px solid #0f172a; padding-top: 4px; font-size: 10px; font-weight: 700; color: #0f172a; }
    .sign-sub { font-size: 8.5px; color: #64748b; }
  </style>
</head>
<body>
  <div class="sheet">
    <div class="header">
      <div>
        <div class="company-title">TECNO SERVICE EBEN-EZER</div>
        <div class="company-sub">Comprobante y Hoja de Entrega de Servicio de Internet</div>
        <div class="company-sub">Av. Insurgentes s/n &middot; Tel: 953 128 1949 &middot; San Pedro y San Pablo Teposcolula, Oaxaca</div>
      </div>
      <div class="folio-box">
        <div class="folio-number">${escapeHtml(orden.folio)}</div>
        <div class="folio-date">Fecha: ${escapeHtml(fechaStr)}</div>
      </div>
    </div>

    <div class="section-title">Datos del Cliente</div>
    <div class="grid-2">
      <div>
        <div class="info-row"><span class="info-label">Cliente:</span> <span><strong>${escapeHtml(orden.nombre_cliente || 'Cliente')}</strong></span></div>
        <div class="info-row"><span class="info-label">Teléfono:</span> <span>${escapeHtml(orden.telefono_cliente || '—')}</span></div>
      </div>
      <div>
        <div class="info-row"><span class="info-label">Dirección:</span> <span>${escapeHtml(orden.direccion_cliente || '—')}</span></div>
        <div class="info-row"><span class="info-label">Plan IFT:</span> <span>${escapeHtml(orden.nombre_plan || 'Servicio de Internet')}</span></div>
      </div>
    </div>

    <div class="section-title">Parámetros de Red y Conectividad</div>
    <div class="grid-2">
      <div>
        <div class="info-row"><span class="info-label">IP Asignada:</span> <span style="font-family: 'JetBrains Mono', monospace; font-weight: 700;">${escapeHtml(orden.ip_cliente || 'Asignación Dinámica')}</span></div>
        <div class="info-row"><span class="info-label">Tipo Conexión:</span> <span>Control por Simple Queue / MikroTik</span></div>
      </div>
      <div>
        <div class="info-row"><span class="info-label">Técnico:</span> <span>${escapeHtml(orden.nombre_tecnico || 'Técnico de Campo')}</span></div>
        <div class="info-row"><span class="info-label">Mano de Obra:</span> <span>$${parseFloat(orden.costo_mano_obra || 0).toFixed(2)} MXN</span></div>
      </div>
    </div>

    <div class="section-title">Equipos y Materiales Instalados</div>
    <table class="table-equipos">
      <thead>
        <tr>
          <th>EQUIPO / MATERIAL</th>
          <th style="width: 50px; text-align: center;">CANT.</th>
          <th style="width: 140px;">NÚMERO DE SERIE</th>
          <th style="width: 140px;">DIRECCIÓN MAC / NOTAS</th>
        </tr>
      </thead>
      <tbody>
        ${renglonesMateriales || '<tr><td colspan="4" style="padding: 6px; text-align: center; color: #64748b;">No se especificaron detalles de material.</td></tr>'}
      </tbody>
    </table>

    <div class="terms-box">
      <strong>TÉRMINOS Y ENTREGA:</strong> Los equipos activos detallados en esta orden han sido instalados y probados en óptimas condiciones operativas. El cliente reconoce recibir el servicio funcionando a entera conformidad y se compromete a la custodia y cuidado de los equipos asignados en comodato.
    </div>

    <div class="signatures">
      <div>
        <div class="sign-line">${escapeHtml(orden.nombre_tecnico || 'Técnico Instalador')}</div>
        <div class="sign-sub">Técnico Responsable TSEE</div>
      </div>
      <div>
        <div class="sign-line">${escapeHtml(orden.nombre_cliente || 'Firma del Cliente')}</div>
        <div class="sign-sub">Firma de Conformidad del Cliente</div>
      </div>
    </div>
  </div>
</body>
</html>`;

  imprimirHtmlEnIframe(html, 'iframe-hoja-servicio', 150);
}


/**
 * Genera e imprime un ticket térmico / carta de venta en mostrador.
 */
export function imprimirTicketVenta(venta) {
  if (!venta) return;

  const fechaStr = formatearFechaHora(venta.creado_en || venta.fecha_venta || new Date());

  const renglonesHtml = (venta.detalles || [])
    .map(
      (d) => `
      <tr>
        <td style="padding: 4px 6px; border-bottom: 1px solid #cbd5e1; font-family: 'JetBrains Mono', monospace; text-align: center;">${parseFloat(d.cantidad).toFixed(2)}</td>
        <td style="padding: 4px 6px; border-bottom: 1px solid #cbd5e1; font-weight: 600;">${escapeHtml(d.nombre_producto)}</td>
        <td style="padding: 4px 6px; border-bottom: 1px solid #cbd5e1; text-align: right; font-family: 'JetBrains Mono', monospace;">$${parseFloat(d.precio_unitario).toFixed(2)}</td>
        <td style="padding: 4px 6px; border-bottom: 1px solid #cbd5e1; text-align: right; font-family: 'JetBrains Mono', monospace; font-weight: bold;">$${parseFloat(d.subtotal).toFixed(2)}</td>
      </tr>
    `
    )
    .join('');

  const descuentoNum = parseFloat(venta.descuento) || 0;
  const descuentoHtml =
    descuentoNum > 0
      ? `
      <div style="display: flex; justify-content: space-between; font-size: 10px; color: #475569; margin-bottom: 2px;">
        <span>Descuento:</span>
        <span style="font-family: 'JetBrains Mono', monospace;">-$${descuentoNum.toFixed(2)} MXN</span>
      </div>
    `
      : '';

  const html = `<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Ticket de Venta #${escapeHtml(venta.id)}</title>
  <style>
    @page {
      size: letter portrait;
      margin: 8mm 12mm 0 12mm;
    }
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }
    html, body {
      background: #ffffff !important;
      color: #0f172a !important;
      font-size: 11px;
      line-height: 1.35;
      margin: 0 !important;
      padding: 0 !important;
    }
    .ticket-container {
      width: 100%;
      max-width: 580px;
      margin: 0 auto;
    }
    .ticket-card {
      border: 1.5px solid #0f172a;
      border-radius: 4px;
      padding: 12px 14px;
      background: #ffffff;
    }
    .table-articulos {
      width: 100%;
      border-collapse: collapse;
      margin-bottom: 6px;
      font-size: 9.5px;
    }
    .table-articulos th {
      background: #ffffff;
      color: #0f172a;
      font-weight: bold;
      padding: 4px 6px;
      border-top: 1px solid #0f172a;
      border-bottom: 1.5px solid #0f172a;
      text-align: left;
    }
    .totals-box {
      border: 1.5px solid #0f172a;
      border-radius: 3px;
      padding: 6px 10px;
      margin-bottom: 6px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: #ffffff;
    }
    .total-amount {
      font-family: 'JetBrains Mono', Consolas, monospace;
      font-size: 14px;
      font-weight: 800;
      color: #0f172a;
      margin-left: 4px;
    }
  </style>
</head>
<body>
  <div class="ticket-container">
    <div class="ticket-card">
      <div style="text-align: center; margin-bottom: 8px;">
        <h2 style="font-size: 14px; font-weight: 800; text-transform: uppercase;">Tecno Service Eben-Ezer</h2>
        <p style="font-size: 9px; color: #475569;">Venta de Equipos y Accesorios de Red</p>
        <p style="font-size: 9px; color: #475569;">RFC: CUPL901126IF7 · Tel: 953 109 2314</p>
      </div>
      <div style="border-top: 1px dashed #0f172a; border-bottom: 1px dashed #0f172a; padding: 6px 0; margin-bottom: 8px; font-size: 10px;">
        <div><strong>Ticket:</strong> #${escapeHtml(venta.id)} · <strong>Fecha:</strong> ${escapeHtml(fechaStr)}</div>
        <div><strong>Cliente:</strong> ${escapeHtml(venta.nombre_comprador_snapshot || 'Público en General')}</div>
        <div><strong>Pago:</strong> ${escapeHtml((venta.metodo_pago || 'efectivo').toUpperCase())}</div>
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
        <span style="font-size: 11px; font-weight: bold;">TOTAL COBRADO</span>
        <span class="total-amount">$${parseFloat(venta.total).toFixed(2)} MXN</span>
      </div>
      <div style="text-align: center; font-size: 8px; color: #64748b; margin-top: 6px;">
        ¡Gracias por su compra!
      </div>
    </div>
  </div>
</body>
</html>`;

  imprimirHtmlEnIframe(html, 'iframe-ticket-directo', 150);
}
