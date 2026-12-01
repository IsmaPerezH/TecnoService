// Modal rapido para dar de alta un comprador de mostrador.
import React from 'react';
import { UserPlus, Loader2 } from 'lucide-react';
import { Modal } from '../ui';

// Formulario modal para registrar un comprador de mostrador y seleccionarlo al instante.
export default function ModalNuevoComprador({
  open,
  onClose,
  form,
  setForm,
  guardando,
  onSubmit,
}) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Nuevo Comprador Mostrador"
      size="sm"
      icon={UserPlus}
      footer={
        <div className="flex items-center justify-end gap-2 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={guardando}
            className="btn btn-secondary text-xs"
          >
            Cancelar
          </button>
          <button
            type="submit"
            form="form-comprador-rapido"
            disabled={guardando}
            className="btn btn-primary text-xs bg-brand-600 hover:bg-brand-700"
          >
            {guardando ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Guardar y Seleccionar'}
          </button>
        </div>
      }
    >
      <form id="form-comprador-rapido" onSubmit={onSubmit} className="space-y-3 text-xs">
        <div>
          <label className="label">Nombre Completo *</label>
          <input
            type="text"
            required
            value={form.nombre_completo}
            onChange={(e) => setForm({ ...form, nombre_completo: e.target.value })}
            className="input font-medium"
            placeholder="Ej. Juan Pérez López"
            autoFocus
          />
        </div>
        <div>
          <label className="label">Teléfono (WhatsApp)</label>
          <input
            type="tel"
            value={form.telefono}
            onChange={(e) => setForm({ ...form, telefono: e.target.value })}
            className="input font-mono"
            placeholder="Ej. 9531234567"
          />
        </div>
        <div>
          <label className="label">Dirección / Población</label>
          <input
            type="text"
            value={form.direccion}
            onChange={(e) => setForm({ ...form, direccion: e.target.value })}
            className="input"
          />
        </div>
      </form>
    </Modal>
  );
}
