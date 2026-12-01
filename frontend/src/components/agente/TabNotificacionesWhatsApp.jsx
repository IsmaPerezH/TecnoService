// Historial, despacho manual y envio de avisos por WhatsApp.
import React from 'react';
import {
  MessageSquare,
  RefreshCw,
  Plus,
  ExternalLink,
  Send,
} from 'lucide-react';
import {
  ActionButton,
  SearchInput,
  FilterPills,
  Badge,
  EmptyState,
  Modal,
  SelectorClienteAsync,
  SkeletonTableRows,
} from '../ui';

const ETIQUETAS_TIPO_NOTIF = {
  recordatorio_7d: 'Recordatorio 7 días',
  recordatorio_3d: 'Recordatorio 3 días',
  recordatorio_1d: 'Aviso 48h antes de corte',
  vencimiento: 'Día de vencimiento',
  suspension: 'Aviso de suspensión',
  pago: 'Confirmación de pago',
  reactivacion: 'Aviso de reactivación',
};

// Construye el enlace wa.me con lada de México y el texto prellenado.
function normalizarWaLink(telefono, texto = '') {
  const limpio = String(telefono || '').replace(/\D/g, '');
  if (!limpio) return null;
  const num = limpio.length === 10 ? `52${limpio}` : limpio;
  return `https://wa.me/${num}${texto ? `?text=${encodeURIComponent(texto)}` : ''}`;
}

// Muestra el historial de avisos de WhatsApp, filtros y el modal de envío manual.
export default function TabNotificacionesWhatsApp({
  notificacionesFiltradas,
  cargandoNotif,
  buscarNotif,
  onBuscarChange,
  filtroEstadoNotif,
  onFiltroEstadoChange,
  despachandoCola,
  onDespacharPendientes,
  modalEnviarAbierto,
  onAbrirModalEnviar,
  onCerrarModalEnviar,
  formEnvioManual,
  setFormEnvioManual,
  enviandoManual,
  onEnviarManual,
}) {
  return (
    <>
      <div className="space-y-4">
        <div className="card p-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex flex-1 flex-wrap items-center gap-3">
              <SearchInput
                value={buscarNotif}
                onChange={(e) => onBuscarChange(e.target.value)}
                onClear={() => onBuscarChange('')}
                placeholder="Buscar por cliente, teléfono o mensaje..."
                className="w-full sm:w-72"
              />
              <FilterPills
                options={[
                  { id: 'todas', label: 'Todas' },
                  { id: 'enviada', label: 'Enviadas' },
                  { id: 'pendiente', label: 'Pendientes' },
                  { id: 'fallida', label: 'Fallidas' },
                ]}
                value={filtroEstadoNotif}
                onChange={onFiltroEstadoChange}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <ActionButton
                variant="secondary"
                icon={RefreshCw}
                onClick={onDespacharPendientes}
                disabled={despachandoCola}
              >
                {despachandoCola ? 'Despachando...' : 'Despachar pendientes'}
              </ActionButton>
              <ActionButton
                variant="primary"
                icon={Plus}
                onClick={onAbrirModalEnviar}
              >
                Enviar aviso
              </ActionButton>
            </div>
          </div>
        </div>

        <div className="card p-0 overflow-hidden">
          {cargandoNotif ? (
            <div role="status" aria-label="Cargando bitácora de notificaciones" className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-ink-200 bg-surface-50 text-[12px] font-medium text-ink-500">
                    <th className="py-3 px-4">ID</th>
                    <th className="py-3 px-4">Cliente</th>
                    <th className="py-3 px-4">Teléfono</th>
                    <th className="py-3 px-4">Tipo</th>
                    <th className="py-3 px-4">Mensaje / Detalle</th>
                    <th className="py-3 px-4">Estado</th>
                    <th className="py-3 px-4">Fecha</th>
                    <th className="py-3 px-4 text-right">Acción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 text-[13px]">
                  <SkeletonTableRows
                    rows={5}
                    columns={[
                      { type: 'mono-sm', tdClass: 'py-3 px-4' },
                      { type: 'text', width: 'w-36', tdClass: 'py-3 px-4' },
                      { type: 'mono', tdClass: 'py-3 px-4' },
                      { type: 'text', width: 'w-32', tdClass: 'py-3 px-4' },
                      { type: 'text', width: 'w-56', tdClass: 'py-3 px-4' },
                      { type: 'badge', tdClass: 'py-3 px-4' },
                      { type: 'mono', tdClass: 'py-3 px-4' },
                      { type: 'price-right', align: 'right', tdClass: 'py-3 px-4' },
                    ]}
                  />
                </tbody>
              </table>
            </div>
          ) : notificacionesFiltradas.length === 0 ? (
            <EmptyState
              icon={MessageSquare}
              title="Sin notificaciones registradas"
              description="Los avisos automáticos de vencimiento, recibos de pago y mensajes enviados por WhatsApp aparecerán aquí."
            />
          ) : (
            <>
              {/* Vista móvil */}
              <div className="md:hidden divide-y divide-ink-100">
                {notificacionesFiltradas.map((n) => {
                  const waUrl = normalizarWaLink(n.cliente_telefono, n.mensaje);
                  const fechaTxt = n.enviado_en
                    ? new Date(n.enviado_en).toLocaleString('es-MX', {
                        dateStyle: 'short',
                        timeStyle: 'short',
                      })
                    : n.programado_en
                    ? new Date(n.programado_en).toLocaleString('es-MX', {
                        dateStyle: 'short',
                        timeStyle: 'short',
                      })
                    : '—';

                  return (
                    <div key={n.id} className="p-4 space-y-2 text-xs">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-semibold text-ink-900 truncate">
                            <span className="font-mono text-ink-400 mr-1.5">#{n.id}</span>
                            {n.cliente_nombre}
                          </div>
                          <div className="text-[11px] text-ink-500 mt-0.5 flex flex-wrap items-center gap-x-2">
                            <span className="font-mono">{n.cliente_telefono || '—'}</span>
                            <span>·</span>
                            <span>{ETIQUETAS_TIPO_NOTIF[n.tipo] || n.tipo}</span>
                          </div>
                        </div>
                        <Badge
                          tone={
                            n.estado === 'enviada'
                              ? 'emerald'
                              : n.estado === 'pendiente'
                              ? 'amber'
                              : 'red'
                          }
                        >
                          {n.estado}
                        </Badge>
                      </div>

                      {n.mensaje && (
                        <p className="text-[11px] text-ink-600 line-clamp-2">{n.mensaje}</p>
                      )}
                      {n.error_mensaje && (
                        <p className="text-[11px] text-amber-700 line-clamp-2">{n.error_mensaje}</p>
                      )}

                      <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-100 text-[11px] text-ink-500 tabular">
                        <span>{fechaTxt}</span>
                        {waUrl && (
                          <a
                            href={waUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="btn btn-secondary py-1 px-2.5 text-[11px] inline-flex items-center gap-1"
                            title="Abrir mensaje en WhatsApp"
                          >
                            <ExternalLink className="w-3 h-3" />
                            <span>wa.me</span>
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Vista escritorio */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-ink-200 bg-surface-50 text-[12px] font-medium text-ink-500">
                    <th className="py-3 px-4">ID</th>
                    <th className="py-3 px-4">Cliente</th>
                    <th className="py-3 px-4">Teléfono</th>
                    <th className="py-3 px-4">Tipo</th>
                    <th className="py-3 px-4">Mensaje / Detalle</th>
                    <th className="py-3 px-4">Estado</th>
                    <th className="py-3 px-4">Fecha</th>
                    <th className="py-3 px-4 text-right">Acción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 text-[13px]">
                  {notificacionesFiltradas.map((n) => {
                    const waUrl = normalizarWaLink(n.cliente_telefono, n.mensaje);
                    return (
                      <tr key={n.id} className="hover:bg-surface-50/70">
                        <td className="py-3 px-4 font-mono text-xs text-ink-500">#{n.id}</td>
                        <td className="py-3 px-4 font-medium text-ink-900">{n.cliente_nombre}</td>
                        <td className="py-3 px-4 font-mono text-xs text-ink-600">
                          {n.cliente_telefono}
                        </td>
                        <td className="py-3 px-4 text-xs text-ink-700">
                          {ETIQUETAS_TIPO_NOTIF[n.tipo] || n.tipo}
                        </td>
                        <td className="py-3 px-4 text-xs text-ink-600 max-w-md">
                          <p className="truncate" title={n.mensaje}>
                            {n.mensaje}
                          </p>
                          {n.error_mensaje && (
                            <p
                              className="text-[11px] text-amber-700 truncate mt-0.5"
                              title={n.error_mensaje}
                            >
                              {n.error_mensaje}
                            </p>
                          )}
                        </td>
                        <td className="py-3 px-4">
                          <Badge
                            tone={
                              n.estado === 'enviada'
                                ? 'emerald'
                                : n.estado === 'pendiente'
                                ? 'amber'
                                : 'red'
                            }
                          >
                            {n.estado}
                          </Badge>
                        </td>
                        <td className="py-3 px-4 text-xs text-ink-500 tabular">
                          {n.enviado_en
                            ? new Date(n.enviado_en).toLocaleString('es-MX', {
                                dateStyle: 'short',
                                timeStyle: 'short',
                              })
                            : n.programado_en
                            ? new Date(n.programado_en).toLocaleString('es-MX', {
                                dateStyle: 'short',
                                timeStyle: 'short',
                              })
                            : '—'}
                        </td>
                        <td className="py-3 px-4 text-right">
                          {waUrl && (
                            <a
                              href={waUrl}
                              target="_blank"
                              rel="noreferrer"
                              className="btn btn-secondary text-xs inline-flex items-center gap-1"
                              title="Abrir mensaje en WhatsApp"
                            >
                              <ExternalLink className="w-3 h-3" />
                              wa.me
                            </a>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              </div>
            </>
          )}
        </div>
      </div>

      <Modal
        open={modalEnviarAbierto}
        onClose={onCerrarModalEnviar}
        title="Enviar aviso por WhatsApp"
        subtitle="Selecciona al cliente y el tipo de notificación."
        size="md"
        icon={MessageSquare}
        footer={
          <div className="flex items-center justify-end gap-2 w-full">
            <button
              type="button"
              onClick={onCerrarModalEnviar}
              className="btn btn-secondary text-xs"
            >
              Cancelar
            </button>
            <ActionButton
              type="submit"
              form="form-envio-wa"
              variant="primary"
              icon={Send}
              disabled={enviandoManual}
            >
              {enviandoManual ? 'Enviando...' : 'Enviar aviso'}
            </ActionButton>
          </div>
        }
      >
        <form id="form-envio-wa" onSubmit={onEnviarManual} className="space-y-4">
          <div>
            <label className="label">Cliente *</label>
            <SelectorClienteAsync
              required
              value={formEnvioManual.cliente_id}
              onChange={(id) =>
                setFormEnvioManual((prev) => ({ ...prev, cliente_id: id }))
              }
              placeholder="Buscar cliente por nombre, IP o teléfono…"
            />
          </div>

          <div>
            <label className="label">Tipo de aviso</label>
            <select
              className="input text-xs"
              value={formEnvioManual.tipo}
              onChange={(e) => setFormEnvioManual({ ...formEnvioManual, tipo: e.target.value })}
            >
              <option value="recordatorio_3d">Recordatorio preventivo de pago</option>
              <option value="vencimiento">Aviso de vencimiento (5 días de gracia)</option>
              <option value="suspension">Aviso de servicio suspendido</option>
              <option value="pago">Confirmación de servicio al corriente</option>
            </select>
          </div>

          <div>
            <label className="label">Mensaje personalizado (opcional)</label>
            <textarea
              rows={3}
              className="input text-xs"
              value={formEnvioManual.mensaje}
              onChange={(e) => setFormEnvioManual({ ...formEnvioManual, mensaje: e.target.value })}
              placeholder="Dejar en blanco para generar el texto automáticamente con el monto y fecha del cliente..."
            />
          </div>
        </form>
      </Modal>
    </>
  );
}
