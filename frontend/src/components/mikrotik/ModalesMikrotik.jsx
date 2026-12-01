// Modales para crear colas simples y agregar IPs a Address Lists en MikroTik.
import React from 'react';
import { Sliders, Download, Upload, AlertOctagon } from 'lucide-react';
import { Modal } from '../ui';

// Modal para crear o editar una cola simple con límites de bajada y subida en el router.
export function ModalColaSimple({
  open,
  onClose,
  queueForm,
  setQueueForm,
  onSubmit,
  actionLoading,
}) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Configurar Cola Simple"
      icon={Sliders}
      footer={
        <div className="flex items-center justify-end gap-2.5 w-full">
          <button
            type="button"
            onClick={onClose}
            className="btn btn-secondary text-xs"
            disabled={actionLoading}
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onSubmit}
            disabled={actionLoading || !queueForm.nombre || !queueForm.ip}
            className="btn btn-primary text-xs"
          >
            {actionLoading ? 'Aplicando…' : 'Guardar en Router'}
          </button>
        </div>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4 text-xs">
        <div>
          <label className="label">Nombre / Cliente</label>
          <input
            type="text"
            required
            value={queueForm.nombre}
            onChange={(e) => setQueueForm({ ...queueForm, nombre: e.target.value })}
            placeholder="Ej. Juan_Perez / Antena_CPE_01"
            className="input text-xs"
          />
        </div>

        <div>
          <label className="label">Dirección IPv4 Target (/32)</label>
          <input
            type="text"
            required
            value={queueForm.ip}
            onChange={(e) => setQueueForm({ ...queueForm, ip: e.target.value })}
            placeholder="192.168.88.50"
            className="input font-mono text-xs font-semibold text-brand-700"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="label flex items-center gap-1">
              <Download className="h-3.5 w-3.5 text-emerald-600" />
              Bajada (Mbps)
            </label>
            <input
              type="number"
              min="1"
              required
              value={queueForm.bajada}
              onChange={(e) => setQueueForm({ ...queueForm, bajada: e.target.value })}
              className="input font-mono text-xs tabular-nums"
            />
          </div>

          <div>
            <label className="label flex items-center gap-1">
              <Upload className="h-3.5 w-3.5 text-brand-600" />
              Subida (Mbps)
            </label>
            <input
              type="number"
              min="1"
              required
              value={queueForm.subida}
              onChange={(e) => setQueueForm({ ...queueForm, subida: e.target.value })}
              className="input font-mono text-xs tabular-nums"
            />
          </div>
        </div>
      </form>
    </Modal>
  );
}

// Modal para agregar una dirección IP a una lista del firewall en RouterOS.
export function ModalAddressList({
  open,
  onClose,
  suspenderForm,
  setSuspenderForm,
  listas = [],
  onSubmit,
  actionLoading,
}) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Registrar IP en Address List"
      icon={AlertOctagon}
      footer={
        <div className="flex items-center justify-end gap-2.5 w-full">
          <button
            type="button"
            onClick={onClose}
            className="btn btn-secondary text-xs"
            disabled={actionLoading}
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onSubmit}
            disabled={actionLoading || !suspenderForm.ip || !suspenderForm.lista}
            className="btn btn-primary text-xs"
          >
            {actionLoading ? 'Guardando…' : 'Guardar en Address List'}
          </button>
        </div>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4 text-xs">
        <div>
          <label className="label">Nombre de la Address List en RouterOS</label>
          <input
            type="text"
            required
            list="router-address-lists"
            value={suspenderForm.lista}
            onChange={(e) => setSuspenderForm({ ...suspenderForm, lista: e.target.value })}
            placeholder="Ej. morosos, Plan_20M, Clientes_Activos..."
            className="input font-mono text-xs font-semibold text-ink-900"
          />
          <datalist id="router-address-lists">
            <option value="morosos" />
            {listas.map((l) => (
              <option key={l.nombre} value={l.nombre} />
            ))}
          </datalist>
        </div>

        <div>
          <label className="label">Dirección IPv4 del Cliente</label>
          <input
            type="text"
            required
            value={suspenderForm.ip}
            onChange={(e) => setSuspenderForm({ ...suspenderForm, ip: e.target.value })}
            placeholder="192.168.88.50"
            className="input font-mono text-xs font-semibold text-ink-900"
          />
        </div>

        <div>
          <label className="label">Comentario / Referencia</label>
          <input
            type="text"
            required
            value={suspenderForm.motivo}
            onChange={(e) => setSuspenderForm({ ...suspenderForm, motivo: e.target.value })}
            placeholder="Ej. Corte por mora o nombre del cliente"
            className="input text-xs"
          />
        </div>
      </form>
    </Modal>
  );
}
