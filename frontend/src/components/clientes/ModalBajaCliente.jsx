// Modal de confirmacion y registro de baja de servicio de un cliente.
import React, { useState } from 'react';
import { AlertTriangle, Loader2, Trash2, UserMinus } from 'lucide-react';
import api from '../../services/api';
import { Modal, AlertBanner } from '../ui';

// Modal que permite elegir entre baja lógica (cancelado) o borrado definitivo de un cliente.
export default function ModalBajaCliente({ cliente, onClose, onProcesado }) {
  const [procesando, setProcesando] = useState(false);
  const [error, setError] = useState('');

  if (!cliente) return null;

  // Envía al servidor la solicitud de baja lógica o eliminación permanente del cliente.
  const ejecutarBaja = async (permanente) => {
    setProcesando(true);
    setError('');
    try {
      await api.delete(`/clientes/${cliente.id}?permanente=${permanente ? 'true' : 'false'}`);
      const mensaje = permanente
        ? `Cliente #${cliente.id} "${cliente.nombre_completo}" eliminado permanentemente del sistema.`
        : `Cliente #${cliente.id} "${cliente.nombre_completo}" dado de baja exitosamente.`;
      onProcesado?.(mensaje);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          (permanente
            ? 'No se pudo eliminar al cliente de la base de datos.'
            : 'Error al dar de baja al cliente.')
      );
    } finally {
      setProcesando(false);
    }
  };

  return (
    <Modal
      open={true}
      onClose={() => !procesando && onClose()}
      title={`Gestión de Baja: ${cliente.nombre_completo}`}
      subtitle={`Cliente ID #${cliente.id} · Tel: ${cliente.telefono}`}
      size="md"
      icon={AlertTriangle}
      footer={
        <div className="flex items-center justify-end gap-2 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={procesando}
            className="btn btn-ghost text-xs cursor-pointer"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={() => ejecutarBaja(false)}
            disabled={procesando}
            className="btn btn-secondary text-amber-800 hover:bg-amber-50 border-amber-300 text-xs flex items-center gap-1.5 cursor-pointer"
          >
            {procesando ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <UserMinus className="w-3.5 h-3.5" />
            )}
            <span>Dar de Baja (Lógica)</span>
          </button>
          <button
            type="button"
            onClick={() => ejecutarBaja(true)}
            disabled={procesando}
            className="btn btn-danger text-xs flex items-center gap-1.5 cursor-pointer"
          >
            {procesando ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Trash2 className="w-3.5 h-3.5" />
            )}
            <span>Eliminar Definitivo</span>
          </button>
        </div>
      }
    >
      {error && (
        <div className="mb-3">
          <AlertBanner type="error" message={error} />
        </div>
      )}

      <div className="space-y-3.5 text-xs text-ink-700">
        <div className="p-3.5 bg-amber-50/70 border border-amber-200/80 rounded-lg space-y-1.5">
          <div className="flex items-center gap-2 font-bold text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>Opciones de Baja y Eliminación</span>
          </div>
          <p className="text-amber-800 leading-relaxed text-[11px]">
            Selecciona la acción requerida para el cliente{' '}
            <strong>{cliente.nombre_completo}</strong>:
          </p>
        </div>

        <div className="grid grid-cols-1 gap-2.5">
          <div className="p-3 bg-white border border-ink-200 rounded-lg space-y-1">
            <div className="font-bold text-ink-900 flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-amber-500" />
              <span>Dar de baja (baja lógica — recomendado)</span>
            </div>
            <p className="text-[11px] text-ink-500 leading-relaxed pl-3.5">
              Cambia el estado del cliente a <strong>Cancelado</strong>. Deja de figurar en el
              listado activo y cobranza mensual, pero{' '}
              <strong>conserva todos sus recibos y cobros pasados</strong> para auditoría y cortes
              de caja.
            </p>
          </div>

          <div className="p-3 bg-white border border-red-200 rounded-lg space-y-1">
            <div className="font-bold text-red-900 flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-red-500" />
              <span>Eliminar definitivamente (borrado físico)</span>
            </div>
            <p className="text-[11px] text-red-700 leading-relaxed pl-3.5">
              Remueve el registro permanentemente de la base de datos.{' '}
              <strong>
                Sólo procederá si el cliente no cuenta con cobros, ventas o tickets vinculados
              </strong>{' '}
              (útil para pruebas o errores de captura).
            </p>
          </div>
        </div>
      </div>
    </Modal>
  );
}
