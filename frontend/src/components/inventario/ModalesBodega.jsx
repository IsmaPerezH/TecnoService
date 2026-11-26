import React from 'react';
import { Package, ArrowDownRight, Plus, Trash2, Loader2 } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';

export function ModalProducto({
  open,
  onClose,
  formProducto,
  setFormProducto,
  categorias,
  guardando,
  errorModal,
  onSubmit,
}) {
  if (!open) return null;

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={formProducto.id ? 'Editar producto' : 'Nuevo producto'}
      size="lg"
      icon={Package}
      footer={
        <div className="flex items-center justify-end gap-2 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={guardando}
            className="btn btn-ghost text-xs"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onSubmit}
            disabled={guardando}
            className="btn btn-primary text-xs min-w-[120px]"
          >
            {guardando ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <span>Guardar</span>}
          </button>
        </div>
      }
    >
      {errorModal && (
        <div className="mb-4">
          <AlertBanner type="error" message={errorModal} />
        </div>
      )}

      <form onSubmit={onSubmit} className="space-y-4 text-xs">
        <div className="p-3 bg-white rounded-lg border border-ink-200 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="label">Nombre *</label>
              <input
                type="text"
                required
                placeholder="Ej. LiteBeam 5AC / Router AC1200"
                value={formProducto.nombre}
                onChange={(e) => setFormProducto({ ...formProducto, nombre: e.target.value })}
                className="input font-medium"
              />
            </div>

            <div>
              <label className="label">Marca</label>
              <input
                type="text"
                placeholder="Ubiquiti, MikroTik, TP-Link..."
                value={formProducto.marca}
                onChange={(e) => setFormProducto({ ...formProducto, marca: e.target.value })}
                className="input"
              />
            </div>

            <div>
              <label className="label">Modelo</label>
              <input
                type="text"
                placeholder="Modelo técnico"
                value={formProducto.modelo}
                onChange={(e) => setFormProducto({ ...formProducto, modelo: e.target.value })}
                className="input font-mono"
              />
            </div>

            <div>
              <label className="label">Categoría *</label>
              <select
                value={formProducto.categoria}
                onChange={(e) => setFormProducto({ ...formProducto, categoria: e.target.value })}
                className="input"
              >
                {categorias.map((cat) => (
                  <option key={cat.valor} value={cat.valor}>
                    {cat.etiqueta}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="label">Código de barras</label>
              <input
                type="text"
                placeholder="Código para escáner..."
                value={formProducto.codigo_barras}
                onChange={(e) =>
                  setFormProducto({ ...formProducto, codigo_barras: e.target.value })
                }
                className="input font-mono"
              />
            </div>

            <div>
              <label className="label">Unidad de medida</label>
              <select
                value={formProducto.unidad_medida}
                onChange={(e) =>
                  setFormProducto({ ...formProducto, unidad_medida: e.target.value })
                }
                className="input"
              >
                <option value="pieza">Pieza</option>
                <option value="metro">Metro</option>
                <option value="rollo">Rollo</option>
                <option value="caja">Caja</option>
              </select>
            </div>

            <div>
              <label className="label">Precio costo (MXN)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                placeholder="0.00"
                value={formProducto.precio_costo}
                onChange={(e) =>
                  setFormProducto({ ...formProducto, precio_costo: e.target.value })
                }
                className="input font-mono"
              />
            </div>

            {!formProducto.id && (
              <div>
                <label className="label">Stock inicial</label>
                <input
                  type="number"
                  min="0"
                  value={formProducto.stock_inicial}
                  onChange={(e) =>
                    setFormProducto({ ...formProducto, stock_inicial: e.target.value })
                  }
                  className="input font-mono text-center"
                />
              </div>
            )}
          </div>
        </div>

        <div className="p-3 bg-white rounded-lg border border-ink-200 space-y-3">
          <span className="font-semibold text-ink-900 block text-xs">Precios de venta</span>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="label">Público general *</label>
              <input
                type="number"
                step="0.01"
                min="0"
                required
                placeholder="0.00"
                value={formProducto.precio_general}
                onChange={(e) =>
                  setFormProducto({ ...formProducto, precio_general: e.target.value })
                }
                className="input font-mono bg-white"
              />
            </div>

            <div>
              <label className="label">Cliente nuevo</label>
              <input
                type="number"
                step="0.01"
                min="0"
                placeholder="0.00"
                value={formProducto.precio_nuevo}
                onChange={(e) =>
                  setFormProducto({ ...formProducto, precio_nuevo: e.target.value })
                }
                className="input font-mono bg-white"
              />
            </div>

            <div>
              <label className="label">Cliente frecuente</label>
              <input
                type="number"
                step="0.01"
                min="0"
                placeholder="0.00"
                value={formProducto.precio_frecuente}
                onChange={(e) =>
                  setFormProducto({ ...formProducto, precio_frecuente: e.target.value })
                }
                className="input font-mono bg-white"
              />
            </div>
          </div>
        </div>
      </form>
    </Modal>
  );
}

export function ModalEntradaStock({
  open,
  onClose,
  formStock,
  setFormStock,
  productos,
  guardando,
  errorModal,
  onAgregarFila,
  onEliminarFila,
  onCambiarItem,
  onSubmit,
}) {
  if (!open) return null;

  return (
    <Modal
      open={true}
      onClose={onClose}
      title="Entrada de mercancía"
      size="md"
      icon={ArrowDownRight}
      footer={
        <div className="flex items-center justify-end gap-2 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={guardando}
            className="btn btn-ghost text-xs"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onSubmit}
            disabled={guardando}
            className="btn btn-primary text-xs min-w-[120px]"
          >
            {guardando ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <span>Guardar</span>}
          </button>
        </div>
      }
    >
      {errorModal && (
        <div className="mb-4">
          <AlertBanner type="error" message={errorModal} />
        </div>
      )}

      <form onSubmit={onSubmit} className="space-y-4 text-xs">
        <div className="p-3 bg-white rounded-lg border border-ink-200 space-y-3">
          <div className="flex items-center justify-between mb-1">
            <label className="label mb-0 font-semibold">Productos *</label>
            <button
              type="button"
              onClick={onAgregarFila}
              className="btn btn-secondary py-1 px-2 text-xs flex items-center gap-1"
            >
              <Plus className="w-3 h-3" />
              <span>Agregar renglón</span>
            </button>
          </div>

          <div className="space-y-2">
            {formStock.items.map((item, index) => {
              const prodSel = productos.find((p) => String(p.id) === String(item.producto_id));
              const uMedida = prodSel?.unidad_medida || 'pieza';
              return (
                <div key={index} className="flex items-center gap-2">
                  <div className="flex-1">
                    <select
                      required
                      value={item.producto_id}
                      onChange={(e) => onCambiarItem(index, 'producto_id', e.target.value)}
                      className="input text-xs"
                    >
                      {productos.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.nombre} {p.modelo ? `(${p.modelo})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="w-28 flex items-center gap-1">
                    <input
                      type="number"
                      min="0.01"
                      step="any"
                      required
                      value={item.cantidad}
                      onChange={(e) => onCambiarItem(index, 'cantidad', e.target.value)}
                      className="input font-mono text-center text-xs"
                    />
                    <span className="text-[11px] text-ink-500">{uMedida}</span>
                  </div>

                  {formStock.items.length > 1 && (
                    <button
                      type="button"
                      onClick={() => onEliminarFila(index)}
                      className="p-1 text-ink-500 hover:text-red-600 rounded"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              );
            })}
          </div>

          <div>
            <label className="label">Proveedor o motivo</label>
            <input
              type="text"
              placeholder="Ej. Factura de compra / Proveedor"
              value={formStock.motivo}
              onChange={(e) => setFormStock({ ...formStock, motivo: e.target.value })}
              className="input"
            />
          </div>
        </div>
      </form>
    </Modal>
  );
}

export function ModalEliminarProducto({
  producto,
  onClose,
  guardando,
  onConfirmar,
}) {
  if (!producto) return null;

  return (
    <Modal
      open={true}
      onClose={onClose}
      title="Eliminar producto"
      size="sm"
      icon={Trash2}
      footer={
        <div className="flex items-center justify-end gap-2 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={guardando}
            className="btn btn-ghost text-xs"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onConfirmar}
            disabled={guardando}
            className="btn btn-primary text-xs bg-red-600 hover:bg-red-700 text-white min-w-[100px]"
          >
            {guardando ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <span>Eliminar</span>}
          </button>
        </div>
      }
    >
      <p className="text-xs text-ink-700">
        ¿Deseas eliminar el producto <strong>&quot;{producto.nombre}&quot;</strong>?
      </p>
    </Modal>
  );
}
