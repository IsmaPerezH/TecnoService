// Historial y creacion de tickets dentro de la ficha de un cliente.
import React, { useState, useEffect, useCallback } from 'react';
import { RefreshCw, Plus, MessageSquare, Send } from 'lucide-react';
import api from '../../services/api';
import { Modal, AlertBanner, EmptyState, SkeletonTableRows } from '../ui';

// Pestaña de soporte del cliente para consultar, crear, actualizar estado y comentar tickets.
export default function TabTicketsCliente({ clienteId }) {
  const [ticketsCliente, setTicketsCliente] = useState([]);
  const [cargandoTickets, setCargandoTickets] = useState(false);
  const [modalNuevoTicket, setModalNuevoTicket] = useState(false);
  const [guardandoTicket, setGuardandoTicket] = useState(false);
  const [ticketSeleccionado, setTicketSeleccionado] = useState(null);
  const [comentariosTicket, setComentariosTicket] = useState([]);
  const [nuevoComentario, setNuevoComentario] = useState('');
  const [enviandoComentario, setEnviandoComentario] = useState(false);
  const [errorTicketModal, setErrorTicketModal] = useState('');
  const [nuevoTicketForm, setNuevoTicketForm] = useState({
    tipo: 'sin_internet',
    asunto: '',
    descripcion: '',
    prioridad: 'media',
  });

  const cargarTicketsCliente = useCallback(async () => {
    if (!clienteId) return;
    setCargandoTickets(true);
    try {
      const res = await api.get('/tickets', { params: { cliente_id: clienteId } });
      setTicketsCliente(res.data || []);
    } catch (err) {
      console.error('Error al cargar tickets:', err);
    } finally {
      setCargandoTickets(false);
    }
  }, [clienteId]);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarTicketsCliente();
    });
    return () => {
      activo = false;
    };
  }, [cargarTicketsCliente]);

  // Registra un nuevo ticket de soporte asociado al cliente actual.
  const crearTicketCliente = async (e) => {
    e.preventDefault();
    setGuardandoTicket(true);
    setErrorTicketModal('');
    try {
      await api.post('/tickets', {
        cliente_id: parseInt(clienteId, 10),
        tipo: nuevoTicketForm.tipo,
        asunto: nuevoTicketForm.asunto.trim(),
        descripcion: nuevoTicketForm.descripcion.trim(),
        prioridad: nuevoTicketForm.prioridad,
      });
      setModalNuevoTicket(false);
      setNuevoTicketForm({
        tipo: 'sin_internet',
        asunto: '',
        descripcion: '',
        prioridad: 'media',
      });
      cargarTicketsCliente();
    } catch (err) {
      setErrorTicketModal(err.response?.data?.detail || 'Error al registrar el ticket.');
    } finally {
      setGuardandoTicket(false);
    }
  };

  // Actualiza el estado de un ticket directamente desde la tabla.
  const cambiarEstadoTicket = async (ticketId, nuevoEstado) => {
    try {
      await api.patch(`/tickets/${ticketId}`, { estado: nuevoEstado });
      cargarTicketsCliente();
      if (ticketSeleccionado && ticketSeleccionado.id === ticketId) {
        setTicketSeleccionado((prev) => ({ ...prev, estado: nuevoEstado }));
      }
    } catch (err) {
      console.error('Error al actualizar estado:', err);
    }
  };

  // Abre el modal del ticket seleccionado y carga sus notas de seguimiento.
  const abrirDetalleTicket = async (t) => {
    setTicketSeleccionado(t);
    try {
      const res = await api.get(`/tickets/${t.id}`);
      setComentariosTicket(res.data.comentarios || []);
    } catch {
      setComentariosTicket(t.comentarios || []);
    }
  };

  // Guarda una nueva nota técnica interna en el ticket abierto.
  const enviarComentario = async (e) => {
    e.preventDefault();
    if (!nuevoComentario.trim() || !ticketSeleccionado) return;
    setEnviandoComentario(true);
    try {
      const res = await api.post(`/tickets/${ticketSeleccionado.id}/comentarios`, {
        contenido: nuevoComentario.trim(),
        es_interno: true,
      });
      setComentariosTicket((prev) => [...prev, res.data]);
      setNuevoComentario('');
      cargarTicketsCliente();
    } catch (err) {
      console.error('Error al enviar comentario:', err);
    } finally {
      setEnviandoComentario(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="card p-5 bg-white border border-ink-200 rounded-lg space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-100 pb-3">
          <h3 className="text-sm font-bold text-ink-900">Tickets y Reportes</h3>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={cargarTicketsCliente}
              disabled={cargandoTickets}
              className="btn btn-secondary py-1.5 px-3 text-xs flex items-center gap-1.5 cursor-pointer"
              title="Actualizar lista de tickets"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${cargandoTickets ? 'animate-spin' : ''}`} />
              <span>Actualizar</span>
            </button>
            <button
              type="button"
              onClick={() => setModalNuevoTicket(true)}
              className="btn btn-primary py-1.5 px-3 text-xs flex items-center gap-1.5 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Nuevo Ticket</span>
            </button>
          </div>
        </div>

        {cargandoTickets ? (
          <div role="status" aria-label="Cargando tickets del cliente" className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th className="px-3 py-2.5">Folio</th>
                  <th className="px-3 py-2.5">Fecha</th>
                  <th className="px-3 py-2.5">Tipo</th>
                  <th className="px-3 py-2.5">Asunto / Falla</th>
                  <th className="px-3 py-2.5">Prioridad</th>
                  <th className="px-3 py-2.5">Estado</th>
                  <th className="px-3 py-2.5 text-right">Seguimiento</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                <SkeletonTableRows
                  rows={4}
                  columns={[
                    { type: 'mono-sm', tdClass: 'px-3 py-2.5' },
                    { type: 'mono', tdClass: 'px-3 py-2.5' },
                    { type: 'text', width: 'w-20', tdClass: 'px-3 py-2.5' },
                    { type: 'title-sub', tdClass: 'px-3 py-2.5' },
                    { type: 'badge', tdClass: 'px-3 py-2.5' },
                    { type: 'badge', tdClass: 'px-3 py-2.5' },
                    { type: 'price-right', align: 'right', tdClass: 'px-3 py-2.5' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        ) : ticketsCliente.length === 0 ? (
          <div className="py-12 text-center">
            <EmptyState
              icon={MessageSquare}
              title="Sin tickets registrados"
              description="Este cliente no tiene reportes o incidencias registradas."
              action={
                <button
                  type="button"
                  onClick={() => setModalNuevoTicket(true)}
                  className="btn btn-primary py-1.5 px-3 text-xs flex items-center gap-1.5 mx-auto cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Levantar Ticket</span>
                </button>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th className="px-3 py-2.5">Folio</th>
                  <th className="px-3 py-2.5">Fecha</th>
                  <th className="px-3 py-2.5">Tipo</th>
                  <th className="px-3 py-2.5">Asunto / Falla</th>
                  <th className="px-3 py-2.5">Prioridad</th>
                  <th className="px-3 py-2.5">Estado</th>
                  <th className="px-3 py-2.5 text-right">Seguimiento</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {ticketsCliente.map((t) => {
                  const fechaStr = t.creado_en
                    ? new Date(t.creado_en).toLocaleString('es-MX', {
                        dateStyle: 'short',
                        timeStyle: 'short',
                      })
                    : '—';

                  return (
                    <tr key={t.id} className="hover:bg-ink-50/60 transition-colors">
                      <td className="px-3 py-2.5 font-mono font-bold text-ink-900">#{t.id}</td>
                      <td className="px-3 py-2.5 text-ink-600 whitespace-nowrap">{fechaStr}</td>
                      <td className="px-3 py-2.5 capitalize text-ink-700">
                        {t.tipo?.replace('_', ' ') || 'General'}
                      </td>
                      <td className="px-3 py-2.5">
                        <p className="font-semibold text-ink-900">{t.asunto}</p>
                        <p className="text-[11px] text-ink-500 truncate max-w-xs">
                          {t.descripcion}
                        </p>
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${
                            t.prioridad === 'critica'
                              ? 'bg-red-50 text-red-700 border border-red-200'
                              : t.prioridad === 'alta'
                                ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                : t.prioridad === 'media'
                                  ? 'bg-brand-50 text-brand-700 border border-brand-200'
                                  : 'bg-ink-50 text-ink-600 border border-ink-200'
                          }`}
                        >
                          {t.prioridad || 'media'}
                        </span>
                      </td>
                      <td className="px-3 py-2.5">
                        <select
                          value={t.estado}
                          onChange={(e) => cambiarEstadoTicket(t.id, e.target.value)}
                          className="text-xs py-1 px-2 rounded border border-ink-200 bg-white font-medium text-ink-800 cursor-pointer"
                        >
                          <option value="abierto">Abierto</option>
                          <option value="en_proceso">En Proceso</option>
                          <option value="esperando_cliente">Esperando Cliente</option>
                          <option value="resuelto">Resuelto</option>
                          <option value="cerrado">Cerrado</option>
                        </select>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => abrirDetalleTicket(t)}
                          className="btn btn-ghost py-1 px-2.5 text-xs inline-flex items-center gap-1.5 border border-ink-200 hover:bg-ink-50 cursor-pointer"
                          title="Ver notas y seguimiento"
                        >
                          <MessageSquare className="w-3.5 h-3.5 text-ink-500" />
                          <span>Notas</span>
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

      {modalNuevoTicket && (
        <Modal
          open={true}
          onClose={() => setModalNuevoTicket(false)}
          title="Levantar Ticket de Soporte"
          size="md"
          icon={MessageSquare}
          footer={
            <div className="flex items-center justify-between w-full">
              <button
                type="button"
                onClick={() => setModalNuevoTicket(false)}
                disabled={guardandoTicket}
                className="btn btn-secondary text-xs"
              >
                Cancelar
              </button>
              <button
                type="submit"
                form="form-nuevo-ticket"
                disabled={guardandoTicket}
                className="btn btn-primary text-xs"
              >
                {guardandoTicket ? 'Guardando...' : 'Crear Ticket'}
              </button>
            </div>
          }
        >
          <form id="form-nuevo-ticket" onSubmit={crearTicketCliente} className="space-y-4 text-xs">
            {errorTicketModal && <AlertBanner type="error" message={errorTicketModal} />}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">Tipo de Falla / Asunto</label>
                <select
                  value={nuevoTicketForm.tipo}
                  onChange={(e) => setNuevoTicketForm({ ...nuevoTicketForm, tipo: e.target.value })}
                  className="input bg-white text-xs"
                >
                  <option value="sin_internet">Sin Internet / Desconectado</option>
                  <option value="lentitud">Lentitud de Navegación</option>
                  <option value="equipo">Falla de Equipo (Antena/Router)</option>
                  <option value="instalacion">Instalación / Visita Técnica</option>
                  <option value="administrativo">Administrativo / Facturación</option>
                  <option value="otro">Otro</option>
                </select>
              </div>

              <div>
                <label className="label">Prioridad</label>
                <select
                  value={nuevoTicketForm.prioridad}
                  onChange={(e) =>
                    setNuevoTicketForm({ ...nuevoTicketForm, prioridad: e.target.value })
                  }
                  className="input bg-white text-xs"
                >
                  <option value="baja">Baja</option>
                  <option value="media">Media</option>
                  <option value="alta">Alta</option>
                  <option value="critica">Crítica</option>
                </select>
              </div>
            </div>

            <div>
              <label className="label">Título / Asunto Breve *</label>
              <input
                type="text"
                required
                minLength={4}
                value={nuevoTicketForm.asunto}
                onChange={(e) => setNuevoTicketForm({ ...nuevoTicketForm, asunto: e.target.value })}
                placeholder="Ej. Antena sin encender tras tormenta"
                className="input text-xs"
              />
            </div>

            <div>
              <label className="label">Descripción Detallada *</label>
              <textarea
                required
                rows={3}
                minLength={5}
                value={nuevoTicketForm.descripcion}
                onChange={(e) =>
                  setNuevoTicketForm({ ...nuevoTicketForm, descripcion: e.target.value })
                }
                placeholder="Indica detalles de la falla, pruebas realizadas o notas del cliente..."
                className="input text-xs resize-none"
              />
            </div>
          </form>
        </Modal>
      )}

      {ticketSeleccionado && (
        <Modal
          open={true}
          onClose={() => setTicketSeleccionado(null)}
          title={`Ticket #${ticketSeleccionado.id}: ${ticketSeleccionado.asunto}`}
          size="lg"
          icon={MessageSquare}
          footer={
            <div className="flex items-center justify-end w-full">
              <button
                type="button"
                onClick={() => setTicketSeleccionado(null)}
                className="btn btn-secondary text-xs"
              >
                Cerrar
              </button>
            </div>
          }
        >
          <div className="space-y-4 text-xs">
            <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-ink-800">Descripción del Reporte:</span>
                <span className="font-mono text-[11px] text-ink-500">
                  {ticketSeleccionado.creado_en
                    ? new Date(ticketSeleccionado.creado_en).toLocaleString('es-MX')
                    : ''}
                </span>
              </div>
              <p className="text-ink-700 leading-relaxed">{ticketSeleccionado.descripcion}</p>
            </div>

            <div className="space-y-2">
              <h4 className="font-semibold text-ink-900">Seguimiento y Notas Técnicas</h4>
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {comentariosTicket.length === 0 ? (
                  <p className="text-ink-400 text-xs py-4 text-center">
                    No hay notas de seguimiento aún.
                  </p>
                ) : (
                  comentariosTicket.map((c) => (
                    <div key={c.id} className="p-3 bg-white rounded-lg border border-ink-200 space-y-1">
                      <div className="flex items-center justify-between text-[11px] text-ink-500">
                        <span className="font-semibold text-ink-800">
                          {c.nombre_usuario || 'Técnico / Operador'}
                        </span>
                        <span className="font-mono">
                          {c.creado_en
                            ? new Date(c.creado_en).toLocaleString('es-MX', {
                                dateStyle: 'short',
                                timeStyle: 'short',
                              })
                            : ''}
                        </span>
                      </div>
                      <p className="text-ink-800 leading-relaxed">{c.contenido || c.mensaje}</p>
                    </div>
                  ))
                )}
              </div>
            </div>

            <form onSubmit={enviarComentario} className="pt-2 border-t border-ink-100 flex gap-2">
              <input
                type="text"
                value={nuevoComentario}
                onChange={(e) => setNuevoComentario(e.target.value)}
                placeholder="Escribir nota técnica o actualización..."
                className="input flex-1 text-xs"
              />
              <button
                type="submit"
                disabled={enviandoComentario || !nuevoComentario.trim()}
                className="btn btn-primary text-xs flex items-center gap-1.5 shrink-0"
              >
                <Send className="w-3.5 h-3.5" />
                <span>{enviandoComentario ? 'Enviando...' : 'Agregar'}</span>
              </button>
            </form>
          </div>
        </Modal>
      )}
    </div>
  );
}
