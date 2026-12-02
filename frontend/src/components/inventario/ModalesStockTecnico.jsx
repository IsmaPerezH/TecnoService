// Modal para consultar y ajustar el material asignado a cada tecnico.
import React, { useState } from 'react';
import { Truck, RotateCcw, Trash2, Loader2, ScanBarcode } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';
import EscanerCodigoBarras from './EscanerCodigoBarras';

// Modal para traspasar artículos desde la bodega hacia la camioneta de un técnico.
export function ModalTraspasoTecnico({
  open,
  onClose,
  formTraspaso,
  setFormTraspaso,
  tecnicos,
  productos,
  guardando,
  errorModal,
  onSubmit,
}) {
  const [escanerAbierto, setEscanerAbierto] = useState(false);
  const [avisoEscaneo, setAvisoEscaneo] = useState('');

  if (!open) return null;

  const productosConStock = productos.filter((p) => parseFloat(p.stock_actual || 0) > 0);

  const handleCodigoTraspaso = (codigo) => {
    const term = codigo.trim().toLowerCase();
    const match = productosConStock.find(
      (p) =>
        (p.codigo_barras && p.codigo_barras.trim().toLowerCase() === term) ||
        (p.modelo && p.modelo.trim().toLowerCase() === term)
    );
    if (!match) {
      setAvisoEscaneo(`Código "${codigo}" no encontrado o sin existencias en bodega.`);
      return;
    }
    setAvisoEscaneo('');
    const pid = String(match.id);
    setFormTraspaso((prev) => {
      const detalles = [...(prev.detalles || [])];
      const idx = detalles.findIndex((d) => String(d.producto_id) === pid);
      if (idx >= 0) {
        detalles[idx] = {
          ...detalles[idx],
          cantidad: (parseFloat(detalles[idx].cantidad) || 0) + 1,
        };
      } else if (detalles.length === 1 && !detalles[0].producto_id) {
        detalles[0] = { producto_id: pid, cantidad: 1 };
      } else {
        detalles.push({ producto_id: pid, cantidad: 1 });
      }
      return { ...prev, detalles };
    });
  };

  return (
    <>
      <Modal
      open={true}
      onClose={onClose}
      title="Cargar material a camioneta"
      subtitle="Traspasa equipos o consumibles desde la bodega al resguardo del técnico"
      size="md"
      icon={Truck}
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
            form="form-traspaso-tecnico"
            disabled={guardando}
            className="btn btn-primary text-xs font-semibold"
          >
            {guardando ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              'Cargar a Camioneta'
            )}
          </button>
        </div>
      }
    >
      <form id="form-traspaso-tecnico" onSubmit={onSubmit} className="space-y-4 text-xs">
        {errorModal && <AlertBanner type="error" message={errorModal} />}
        {avisoEscaneo && <AlertBanner type="warning" message={avisoEscaneo} />}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="label">Técnico *</label>
            <select
              required
              value={formTraspaso.tecnico_id}
              onChange={(e) => setFormTraspaso({ ...formTraspaso, tecnico_id: e.target.value })}
              className="input cursor-pointer font-medium"
            >
              <option value="">Selecciona un técnico...</option>
              {tecnicos.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.nombre_completo || t.nombre_usuario}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="label">Nota o motivo</label>
            <input
              type="text"
              value={formTraspaso.motivo}
              onChange={(e) => setFormTraspaso({ ...formTraspaso, motivo: e.target.value })}
              className="input"
              placeholder="Ej. Recarga semanal de camioneta"
            />
          </div>
        </div>

        <div className="space-y-2 border-t border-ink-100 pt-3">
          <div className="flex items-center justify-between">
            <label className="label mb-0">Artículos a traspasar desde bodega</label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setEscanerAbierto(true)}
                title="Escanear código de barras"
                aria-label="Escanear código de barras"
                className="btn btn-secondary p-1.5"
              >
                <ScanBarcode className="w-4 h-4 text-ink-600" />
              </button>
              <button
                type="button"
                onClick={() =>
                  setFormTraspaso({
                    ...formTraspaso,
                    detalles: [
                      ...formTraspaso.detalles,
                      {
                        producto_id: productosConStock[0]?.id ? String(productosConStock[0].id) : '',
                        cantidad: 1,
                      },
                    ],
                  })
                }
                className="text-xs text-brand-600 hover:text-brand-800 font-semibold cursor-pointer"
              >
                + Agregar artículo
              </button>
            </div>
          </div>

          <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
            {formTraspaso.detalles.map((d, index) => (
              <div key={index} className="flex items-center gap-2">
                <select
                  value={d.producto_id}
                  onChange={(e) => {
                    const copia = [...formTraspaso.detalles];
                    copia[index] = { ...copia[index], producto_id: e.target.value };
                    setFormTraspaso({ ...formTraspaso, detalles: copia });
                  }}
                  className="input flex-1 text-xs py-1"
                >
                  <option value="">Selecciona artículo...</option>
                  {productosConStock.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.nombre} (Bodega: {parseFloat(p.stock_actual)} {p.unidad_medida || 'pz'})
                    </option>
                  ))}
                </select>

                <div className="w-24">
                  <input
                    type="number"
                    min="0.01"
                    step="any"
                    value={d.cantidad}
                    onChange={(e) => {
                      const copia = [...formTraspaso.detalles];
                      copia[index] = { ...copia[index], cantidad: e.target.value };
                      setFormTraspaso({ ...formTraspaso, detalles: copia });
                    }}
                    className="input text-xs py-1 text-center font-mono tabular"
                    placeholder="Cant."
                  />
                </div>

                {formTraspaso.detalles.length > 1 && (
                  <button
                    type="button"
                    onClick={() => {
                      const copia = formTraspaso.detalles.filter((_, i) => i !== index);
                      setFormTraspaso({ ...formTraspaso, detalles: copia });
                    }}
                    className="p-1.5 text-ink-400 hover:text-red-600 rounded cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </form>
      </Modal>

      <EscanerCodigoBarras
        open={escanerAbierto}
        onClose={() => setEscanerAbierto(false)}
        titulo="Escanear artículo para camioneta"
        onDetectado={handleCodigoTraspaso}
      />
    </>
  );
}

// Modal para registrar la devolución de material desde un técnico hacia la bodega.
export function ModalDevolucionTecnico({
  open,
  onClose,
  formDevolucion,
  setFormDevolucion,
  guardando,
  errorModal,
  onSubmit,
}) {
  if (!open) return null;

  return (
    <Modal
      open={true}
      onClose={onClose}
      title="Devolver material a bodega"
      subtitle={`Técnico: ${formDevolucion.nombre_tecnico}`}
      size="md"
      icon={RotateCcw}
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
            form="form-devolucion-tecnico"
            disabled={guardando}
            className="btn btn-primary text-xs font-semibold"
          >
            {guardando ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              'Devolver a Bodega'
            )}
          </button>
        </div>
      }
    >
      <form id="form-devolucion-tecnico" onSubmit={onSubmit} className="space-y-4 text-xs">
        {errorModal && <AlertBanner type="error" message={errorModal} />}

        <div className="flex items-center justify-between text-[11px] text-ink-500">
          <span>Indica las cantidades que regresan al almacén general.</span>
          <button
            type="button"
            onClick={() =>
              setFormDevolucion({
                ...formDevolucion,
                detalles: formDevolucion.detalles.map((d) => ({
                  ...d,
                  cantidad_devolver: d.cantidad_actual,
                })),
              })
            }
            className="text-brand-600 hover:text-brand-800 font-semibold cursor-pointer"
          >
            Devolver todo
          </button>
        </div>

        <div className="border border-ink-200 rounded-lg overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-ink-50 text-[12px] font-medium text-ink-500 border-b border-ink-200">
              <tr>
                <th className="px-3 py-2">Artículo</th>
                <th className="px-2 py-2 text-center w-24">En camioneta</th>
                <th className="px-2 py-2 text-center w-28">Devolver</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 bg-white">
              {formDevolucion.detalles.map((d, index) => (
                <tr key={d.producto_id}>
                  <td className="px-3 py-2.5 font-medium text-ink-900">
                    {d.nombre_producto}{' '}
                    <span className="text-[11px] text-ink-500 font-normal">({d.unidad_medida})</span>
                  </td>
                  <td className="px-2 py-2.5 text-center font-mono font-semibold text-ink-700 tabular">
                    {parseFloat(d.cantidad_actual)}
                  </td>
                  <td className="px-2 py-2.5 text-center">
                    <input
                      type="number"
                      min="0"
                      max={d.cantidad_actual}
                      step="any"
                      value={d.cantidad_devolver}
                      onChange={(e) => {
                        const copia = [...formDevolucion.detalles];
                        copia[index] = { ...copia[index], cantidad_devolver: e.target.value };
                        setFormDevolucion({ ...formDevolucion, detalles: copia });
                      }}
                      className="input text-xs py-1 px-1.5 text-center font-mono tabular"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div>
          <label className="label">Nota de devolución (opcional)</label>
          <input
            type="text"
            value={formDevolucion.motivo}
            onChange={(e) => setFormDevolucion({ ...formDevolucion, motivo: e.target.value })}
            className="input text-xs"
            placeholder="Ej. Reingreso por cierre de ruta"
          />
        </div>
      </form>
    </Modal>
  );
}
