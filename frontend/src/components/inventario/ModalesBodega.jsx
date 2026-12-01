// Modales para alta, edicion, eliminacion y movimientos de productos en bodega.
import React, { useState } from 'react';
import { Package, ArrowDownRight, Plus, Trash2, Loader2, Camera, ScanBarcode, CheckCircle2 } from 'lucide-react';
import { Modal, AlertBanner, ConfirmModal } from '../ui';
import api from '../../services/api';
import EscanerCodigoBarras from './EscanerCodigoBarras';
import CamaraFotoProducto from './CamaraFotoProducto';

// Formulario modal para dar de alta o editar un producto, con apoyo de cámara y lector de barras.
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
  const [analizandoFoto, setAnalizandoFoto] = useState(false);
  const [mensajeCaptura, setMensajeCaptura] = useState('');
  const [errorCaptura, setErrorCaptura] = useState('');
  const [camaraFotoAbierta, setCamaraFotoAbierta] = useState(false);
  const [escanerAbierto, setEscanerAbierto] = useState(false);

  if (!open) return null;

  // Envía la foto al servidor para extraer marca, modelo, código y categoría automáticamente.
  const analizarImagenBase64 = async (imagen_base64) => {
    if (!imagen_base64) return;
    setAnalizandoFoto(true);
    setErrorCaptura('');
    setMensajeCaptura('');
    try {
      const res = await api.post('/inventario/analizar-foto', {
        imagen_base64,
        mime_type: 'image/jpeg',
      });
      const d = res.data || {};
      setFormProducto((prev) => ({
        ...prev,
        nombre: d.nombre || prev.nombre,
        marca: d.marca || prev.marca,
        modelo: d.modelo || prev.modelo,
        codigo_barras: d.codigo_barras || prev.codigo_barras,
        categoria: d.categoria || prev.categoria,
        unidad_medida: d.unidad_medida || prev.unidad_medida,
        es_serializable:
          typeof d.es_serializable === 'boolean' ? d.es_serializable : prev.es_serializable,
        descripcion: d.descripcion || prev.descripcion,
      }));
      setMensajeCaptura('Campos completados desde la foto. Revisa y ajusta precios o stock antes de guardar.');
    } catch (err) {
      const detail = err.response?.data?.detail;
      setErrorCaptura(
        typeof detail === 'string'
          ? detail
          : 'No se pudo analizar la foto del producto. Intenta con mejor iluminación.'
      );
    } finally {
      setAnalizandoFoto(false);
    }
  };

  return (
    <>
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
              disabled={guardando || analizandoFoto}
              className="btn btn-ghost text-xs"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={onSubmit}
              disabled={guardando || analizandoFoto}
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

        <div className="mb-4 p-2.5 bg-ink-50 rounded-lg border border-ink-200 space-y-2 text-xs">
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => setCamaraFotoAbierta(true)}
              disabled={analizandoFoto || guardando}
              title="Tomar foto de caja o etiqueta"
              aria-label="Tomar foto de caja o etiqueta"
              className="btn btn-secondary p-2"
            >
              {analizandoFoto ? (
                <Loader2 className="w-4 h-4 animate-spin text-ink-600" />
              ) : (
                <Camera className="w-4 h-4 text-ink-600" />
              )}
            </button>
            <button
              type="button"
              onClick={() => setEscanerAbierto(true)}
              disabled={analizandoFoto || guardando}
              title="Escanear código de barras"
              aria-label="Escanear código de barras"
              className="btn btn-secondary p-2"
            >
              <ScanBarcode className="w-4 h-4 text-ink-600" />
            </button>
          </div>

          {mensajeCaptura && (
            <div className="flex items-center gap-1.5 text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-md px-2.5 py-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
              <span>{mensajeCaptura}</span>
            </div>
          )}
          {errorCaptura && <AlertBanner type="error" message={errorCaptura} />}
        </div>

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
              <div className="flex items-center gap-1.5">
                <input
                  type="text"
                  placeholder="Código para escáner..."
                  value={formProducto.codigo_barras}
                  onChange={(e) =>
                    setFormProducto({ ...formProducto, codigo_barras: e.target.value })
                  }
                  className="input font-mono flex-1"
                />
                <button
                  type="button"
                  onClick={() => setEscanerAbierto(true)}
                  title="Escanear código con cámara"
                  className="btn btn-secondary p-2 shrink-0"
                >
                  <ScanBarcode className="w-3.5 h-3.5 text-ink-600" />
                </button>
              </div>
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

      <CamaraFotoProducto
        open={camaraFotoAbierta}
        onClose={() => setCamaraFotoAbierta(false)}
        analizando={analizandoFoto}
        onFotoCapturada={analizarImagenBase64}
      />

      <EscanerCodigoBarras
        open={escanerAbierto}
        onClose={() => setEscanerAbierto(false)}
        onDetectado={(codigo) => {
          setFormProducto((prev) => ({ ...prev, codigo_barras: codigo }));
          setMensajeCaptura(`Código de barras capturado: ${codigo}`);
          setErrorCaptura('');
        }}
      />
    </>
  );
}

// Modal para registrar entradas de mercancía en bodega seleccionando o escaneando artículos.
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
  const [escanerStockAbierto, setEscanerStockAbierto] = useState(false);
  const [avisoEscaneo, setAvisoEscaneo] = useState('');

  if (!open) return null;

  // Busca el código escaneado en el catálogo y suma una unidad en la lista de entrada.
  const codigoStock = (codigo) => {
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
    const prodIdStr = String(match.id);
    setFormStock((prev) => {
      const items = [...(prev.items || [])];
      const idxExist = items.findIndex((it) => String(it.producto_id) === prodIdStr);
      if (idxExist >= 0) {
        items[idxExist] = {
          ...items[idxExist],
          cantidad: (parseFloat(items[idxExist].cantidad) || 0) + 1,
        };
      } else if (items.length === 1 && !items[0].producto_id) {
        items[0] = { producto_id: prodIdStr, cantidad: 1 };
      } else {
        items.push({ producto_id: prodIdStr, cantidad: 1 });
      }
      return { ...prev, items };
    });
  };

  return (
    <>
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
        {avisoEscaneo && (
          <div className="mb-4">
            <AlertBanner type="warning" message={avisoEscaneo} />
          </div>
        )}

        <form onSubmit={onSubmit} className="space-y-4 text-xs">
          <div className="p-3 bg-white rounded-lg border border-ink-200 space-y-3">
            <div className="flex items-center justify-between mb-1">
              <label className="label mb-0 font-semibold">Productos *</label>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setEscanerStockAbierto(true)}
                  title="Escanear código de barras"
                  aria-label="Escanear código de barras"
                  className="btn btn-secondary p-1.5"
                >
                  <ScanBarcode className="w-4 h-4 text-ink-600" />
                </button>
                <button
                  type="button"
                  onClick={onAgregarFila}
                  className="btn btn-secondary py-1 px-2 text-xs flex items-center gap-1"
                >
                  <Plus className="w-3 h-3" />
                  <span>Agregar renglón</span>
                </button>
              </div>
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

      <EscanerCodigoBarras
        open={escanerStockAbierto}
        onClose={() => setEscanerStockAbierto(false)}
        titulo="Escanear entrada de stock"
        onDetectado={codigoStock}
      />
    </>
  );
}

// Diálogo de confirmación para eliminar un producto del catálogo.
export function ModalEliminarProducto({
  producto,
  onClose,
  guardando,
  onConfirmar,
}) {
  return (
    <ConfirmModal
      open={Boolean(producto)}
      title="Eliminar producto"
      message={producto ? `¿Deseas eliminar el producto "${producto.nombre}"?` : ''}
      confirmLabel="Eliminar"
      cancelLabel="Cancelar"
      tone="danger"
      loading={guardando}
      onConfirm={onConfirmar}
      onCancel={onClose}
    />
  );
}
