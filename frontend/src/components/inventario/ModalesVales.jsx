// Modales para crear vales de salida de material y registrar devoluciones.
import React, { useState } from 'react';
import { Truck, CheckCircle2, Trash2, Loader2, ScanBarcode } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';
import EscanerCodigoBarras from './EscanerCodigoBarras';

// Modal para generar un vale de salida con los artículos que se entregan a un técnico.
export function ModalNuevoVale({
  open,
  onClose,
  formNuevoVale,
  setFormNuevoVale,
  tecnicos,
  productos,
  guardando,
  errorModal,
  onSubmit,
}) {
  const [escanerAbierto, setEscanerAbierto] = useState(false);
  const [avisoEscaneo, setAvisoEscaneo] = useState('');

  if (!open) return null;

  const handleCodigoVale = (codigo) => {
    const term = codigo.trim().toLowerCase();
    const match = productos.find(
      (p) =>
        (p.codigo_barras && p.codigo_barras.trim().toLowerCase() === term) ||
        (p.modelo && p.modelo.trim().toLowerCase() === term)
    );
    if (!match) {
      setAvisoEscaneo(`Código "${codigo}" no encontrado en el catálogo.`);
      return;
    }
    setAvisoEscaneo('');
    const pid = String(match.id);
    setFormNuevoVale((prev) => {
      const detalles = [...(prev.detalles || [])];
      const idx = detalles.findIndex((d) => String(d.producto_id) === pid);
      if (idx >= 0) {
        detalles[idx] = {
          ...detalles[idx],
          cantidad_entregada: (parseFloat(detalles[idx].cantidad_entregada) || 0) + 1,
        };
      } else if (detalles.length === 1 && !detalles[0].producto_id) {
        detalles[0] = { producto_id: pid, cantidad_entregada: 1 };
      } else {
        detalles.push({ producto_id: pid, cantidad_entregada: 1 });
      }
      return { ...prev, detalles };
    });
  };

  return (
    <>
      <Modal
      open={true}
      onClose={onClose}
      title="Nuevo Vale de Salida a Campo"
      subtitle="Equipos y materiales entregados en resguardo a los técnicos"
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
            form="form-nuevo-vale"
            disabled={guardando}
            className="btn btn-primary text-xs bg-brand-600 hover:bg-brand-700 font-semibold"
          >
            {guardando ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              'Generar Vale e Imprimir'
            )}
          </button>
        </div>
      }
    >
      <form id="form-nuevo-vale" onSubmit={onSubmit} className="space-y-4 text-xs">
        {errorModal && <AlertBanner type="error" message={errorModal} />}
        {avisoEscaneo && <AlertBanner type="warning" message={avisoEscaneo} />}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="label">Técnico Responsable *</label>
            <select
              required
              value={formNuevoVale.tecnico_id}
              onChange={(e) => setFormNuevoVale({ ...formNuevoVale, tecnico_id: e.target.value })}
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
            <label className="label">Motivo / Destino de la Salida</label>
            <input
              type="text"
              value={formNuevoVale.motivo}
              onChange={(e) => setFormNuevoVale({ ...formNuevoVale, motivo: e.target.value })}
              className="input"
              placeholder="Ej. Instalaciones en San Pedro"
            />
          </div>
        </div>

        <div className="space-y-2 border-t border-ink-100 pt-3">
          <div className="flex items-center justify-between">
            <label className="label mb-0">Artículos y Cantidades a Entregar</label>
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
                  setFormNuevoVale({
                    ...formNuevoVale,
                    detalles: [
                      ...formNuevoVale.detalles,
                      {
                        producto_id: productos[0]?.id ? String(productos[0].id) : '',
                        cantidad_entregada: 1,
                      },
                    ],
                  })
                }
                className="text-xs text-brand-600 hover:text-brand-800 font-semibold cursor-pointer"
              >
                + Agregar otro artículo
              </button>
            </div>
          </div>

          <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
            {formNuevoVale.detalles.map((d, index) => (
              <div key={index} className="flex items-center gap-2">
                <select
                  value={d.producto_id}
                  onChange={(e) => {
                    const copia = [...formNuevoVale.detalles];
                    copia[index] = { ...copia[index], producto_id: e.target.value };
                    setFormNuevoVale({ ...formNuevoVale, detalles: copia });
                  }}
                  className="input flex-1 text-xs py-1"
                >
                  <option value="">Selecciona artículo...</option>
                  {productos.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.nombre} ({p.stock_actual} {p.unidad_medida || 'pz'})
                    </option>
                  ))}
                </select>

                <div className="w-24">
                  <input
                    type="number"
                    min="1"
                    step="any"
                    value={d.cantidad_entregada}
                    onChange={(e) => {
                      const copia = [...formNuevoVale.detalles];
                      copia[index] = { ...copia[index], cantidad_entregada: e.target.value };
                      setFormNuevoVale({ ...formNuevoVale, detalles: copia });
                    }}
                    className="input text-xs py-1 text-center font-mono"
                    placeholder="Cant."
                  />
                </div>

                {formNuevoVale.detalles.length > 1 && (
                  <button
                    type="button"
                    onClick={() => {
                      const copia = formNuevoVale.detalles.filter((_, i) => i !== index);
                      setFormNuevoVale({ ...formNuevoVale, detalles: copia });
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
        titulo="Escanear artículo para vale"
        onDetectado={handleCodigoVale}
      />
    </>
  );
}

// Modal para cerrar un vale indicando cuánto se instaló, cuánto se devolvió y si hubo faltante.
export function ModalLiquidarVale({
  open,
  vale,
  onClose,
  formLiquidarVale,
  setFormLiquidarVale,
  guardando,
  errorModal,
  onSubmit,
}) {
  if (!open || !vale) return null;

  const renglonesConDiferencia = formLiquidarVale.detalles
    .map((d) => {
      const entregada = Number(d.cantidad_entregada) || 0;
      const utilizada = Number(d.cantidad_utilizada) || 0;
      const devuelta = Number(d.cantidad_devuelta) || 0;
      const diferencia = Number((entregada - (utilizada + devuelta)).toFixed(2));
      return { nombre: d.nombre_producto, diferencia };
    })
    .filter((r) => r.diferencia > 0);

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={`Liquidar Vale ${vale.folio}`}
      subtitle={`Técnico: ${vale.nombre_tecnico}`}
      size="md"
      icon={CheckCircle2}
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
            form="form-liquidar-vale"
            disabled={guardando}
            className="btn btn-primary text-xs bg-emerald-600 hover:bg-emerald-700 font-semibold"
          >
            {guardando ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              'Confirmar Liquidación y Reingreso'
            )}
          </button>
        </div>
      }
    >
      <form id="form-liquidar-vale" onSubmit={onSubmit} className="space-y-4 text-xs">
        {errorModal && <AlertBanner type="error" message={errorModal} />}

        <p className="text-[11px] text-ink-500">
          Los artículos devueltos reingresan automáticamente al inventario.
        </p>

        {renglonesConDiferencia.length > 0 && (
          <div className="p-2.5 rounded-lg border border-amber-200 bg-amber-50 text-[11px] text-amber-900">
            <span className="font-semibold">Diferencia sin reingresar a bodega:</span>{' '}
            {renglonesConDiferencia
              .map((r) => `${r.diferencia} de ${r.nombre}`)
              .join(' · ')}
            . Se registrará como merma o faltante en el cierre del vale.
          </div>
        )}

        <div className="border border-ink-200 rounded-lg overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-ink-50 text-[11px] font-medium text-ink-500 border-b border-ink-200">
              <tr>
                <th className="px-3 py-2">Artículo</th>
                <th className="px-2 py-2 text-center w-20">Entregado</th>
                <th className="px-2 py-2 text-center w-24">Instalado</th>
                <th className="px-2 py-2 text-center w-24">Devuelto</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 bg-white">
              {formLiquidarVale.detalles.map((d, index) => (
                <tr key={d.detalle_id}>
                  <td className="px-3 py-2.5 font-medium text-ink-900">{d.nombre_producto}</td>
                  <td className="px-2 py-2.5 text-center font-mono font-bold text-ink-700 tabular">
                    {d.cantidad_entregada}
                  </td>
                  <td className="px-2 py-2.5 text-center">
                    <input
                      type="number"
                      min="0"
                      max={d.cantidad_entregada}
                      step="any"
                      value={d.cantidad_utilizada}
                      onChange={(e) => {
                        const val = parseFloat(e.target.value) || 0;
                        const copia = [...formLiquidarVale.detalles];
                        copia[index] = {
                          ...copia[index],
                          cantidad_utilizada: e.target.value,
                          cantidad_devuelta: Math.max(0, d.cantidad_entregada - val),
                        };
                        setFormLiquidarVale({ ...formLiquidarVale, detalles: copia });
                      }}
                      className="input text-xs py-1 px-1.5 text-center font-mono tabular"
                    />
                  </td>
                  <td className="px-2 py-2.5 text-center">
                    <input
                      type="number"
                      min="0"
                      max={d.cantidad_entregada}
                      step="any"
                      value={d.cantidad_devuelta}
                      onChange={(e) => {
                        const copia = [...formLiquidarVale.detalles];
                        copia[index] = { ...copia[index], cantidad_devuelta: e.target.value };
                        setFormLiquidarVale({ ...formLiquidarVale, detalles: copia });
                      }}
                      className="input text-xs py-1 px-1.5 text-center font-mono tabular text-emerald-800 font-bold"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div>
          <label className="label">Notas / Observaciones de Liquidación</label>
          <input
            type="text"
            value={formLiquidarVale.notas_liquidacion}
            onChange={(e) =>
              setFormLiquidarVale({ ...formLiquidarVale, notas_liquidacion: e.target.value })
            }
            className="input text-xs"
            placeholder="Ej. Técnico entregó 1 antena y 1 router en buen estado"
          />
        </div>
      </form>
    </Modal>
  );
}
