// Carrito y cobro final de articulos en Caja Mostrador.
import React from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  Printer,
  Plus,
  Minus,
  Trash2,
  Package,
  UserPlus,
  Search,
  Loader2,
  X,
} from 'lucide-react';

// Muestra el resumen del carrito, selección de comprador, método de pago y confirmación de venta.
export default function PasoCobroPOS({
  carrito,
  ultimaVenta,
  subtotalCarrito,
  totalNetoCarrito,
  totalArticulosCarrito,
  tipoClienteOp,
  setTipoClienteOp,
  clientePOS,
  setClientePOS,
  buscarClientePOS,
  setBuscarClientePOS,
  buscandoClientePOS,
  clientesPOSResultados,
  setClientesPOSResultados,
  tiposPrecio,
  tipoPrecioSel,
  onCambiarListaPrecios,
  metodoPagoPOS,
  setMetodoPagoPOS,
  montoRecibido,
  setMontoRecibido,
  billetesSugeridos,
  recibidoNum,
  cambioEntregar,
  faltantePago,
  esAdmin = false,
  descuentoPOS,
  setDescuentoPOS,
  descuentoAplicado = 0,
  descuentoInvalido = false,
  mensajeDescuentoInvalido = '',
  notasPOS,
  setNotasPOS,
  procesandoVenta,
  onVolverCatalogo,
  onVaciarCarrito,
  onActualizarCantidad,
  onEliminarItem,
  onAbrirNuevoComprador,
  onCompletarVenta,
  onImprimirTicket,
  onNuevaVenta,
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-ink-200">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={onVolverCatalogo}
            className="btn btn-secondary text-xs flex items-center gap-1.5 cursor-pointer py-1.5 px-3"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Volver al catálogo</span>
          </button>
          <div>
            <h2 className="text-base font-bold text-ink-900 leading-tight">Liquidación de Venta</h2>
            <p className="text-xs text-ink-500">Revisión de artículos, comprador y cobro</p>
          </div>
        </div>

        {carrito.length > 0 && !ultimaVenta && (
          <div className="text-left sm:text-right">
            <span className="text-[11px] text-ink-400 block">Total a cobrar</span>
            <span className="text-lg font-bold font-mono text-ink-950 tabular">
              ${totalNetoCarrito.toFixed(2)} MXN
            </span>
          </div>
        )}
      </div>

      {ultimaVenta ? (
        <div className="card p-5 sm:p-8 max-w-xl mx-auto text-center space-y-5">
          <div className="w-14 h-14 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-600 flex items-center justify-center mx-auto">
            <CheckCircle2 className="w-8 h-8" />
          </div>
          <div>
            <h3 className="text-lg font-bold text-ink-900">Venta #{ultimaVenta.id} Registrada</h3>
            <p className="text-xs text-ink-500 mt-1">
              El ticket se generó con éxito y el stock de inventario fue rebajado.
            </p>
          </div>

          <div className="bg-ink-50 rounded-xl p-4 text-xs space-y-2 border border-ink-200 text-left">
            <div className="flex justify-between">
              <span className="text-ink-500">Comprador:</span>
              <span className="font-bold text-ink-900">
                {ultimaVenta.nombre_comprador_snapshot || 'Público en General'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-ink-500">Método de pago:</span>
              <span className="font-semibold text-ink-900 capitalize">
                {ultimaVenta.metodo_pago || 'efectivo'}
              </span>
            </div>
            <div className="flex justify-between border-t border-ink-200 pt-2 font-mono">
              <span className="text-ink-700 font-bold">Total Pagado:</span>
              <span className="font-bold text-sm text-ink-950 tabular">
                ${parseFloat(ultimaVenta.total).toFixed(2)} MXN
              </span>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={() => onImprimirTicket(ultimaVenta)}
              className="btn btn-secondary text-xs flex items-center gap-1.5 py-2 px-4 cursor-pointer"
            >
              <Printer className="w-4 h-4" />
              <span>Imprimir Ticket</span>
            </button>
            <button
              type="button"
              onClick={onNuevaVenta}
              className="btn btn-success text-xs flex items-center gap-1.5 py-2 px-5 cursor-pointer font-semibold"
            >
              <Plus className="w-4 h-4" />
              <span>Iniciar Nueva Venta</span>
            </button>
          </div>
        </div>
      ) : carrito.length === 0 ? (
        <div className="card p-12 text-center space-y-3">
          <Package className="w-10 h-10 text-ink-300 mx-auto stroke-[1.25]" />
          <h3 className="text-sm font-bold text-ink-900">El carrito de compras está vacío</h3>
          <p className="text-xs text-ink-500 max-w-sm mx-auto">
            Selecciona artículos del catálogo para proceder con la liquidación.
          </p>
          <button
            type="button"
            onClick={onVolverCatalogo}
            className="btn btn-primary text-xs mt-2"
          >
            Ir al catálogo de productos
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="card p-5 lg:col-span-7 space-y-4">
            <div className="flex items-center justify-between border-b border-ink-100 pb-3">
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-ink-900">Artículos en la Venta</h3>
                <span className="tabular text-xs text-ink-500 font-medium">
                  ({totalArticulosCarrito} unidades)
                </span>
              </div>
              <button
                type="button"
                onClick={onVaciarCarrito}
                className="text-xs text-ink-400 hover:text-red-600 cursor-pointer"
              >
                Vaciar lista
              </button>
            </div>

            <div className="space-y-2.5 md:hidden">
              {carrito.map((item) => (
                <div
                  key={item.producto.id}
                  className="rounded-xl border border-ink-200 bg-white p-3 space-y-2.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold text-ink-900 leading-snug">
                        {item.producto.nombre}
                      </p>
                      <p className="text-[11px] text-ink-400 font-mono">
                        {item.producto.modelo || item.producto.marca || '—'} · $
                        {item.precioUnitario.toFixed(2)} c/u
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => onEliminarItem(item.producto.id)}
                      className="p-1.5 text-ink-400 hover:text-red-600 rounded-lg cursor-pointer shrink-0"
                      title="Quitar artículo"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                  <div className="flex items-center justify-between pt-2 border-t border-ink-100">
                    <div className="inline-flex items-center gap-1.5 bg-ink-100 rounded-lg p-1">
                      <button
                        type="button"
                        onClick={() => onActualizarCantidad(item.producto.id, -1)}
                        className="p-1.5 hover:bg-white rounded text-ink-700 cursor-pointer"
                      >
                        <Minus className="w-3.5 h-3.5" />
                      </button>
                      <span className="tabular font-mono font-bold w-7 text-center text-xs text-ink-900">
                        {item.cantidad}
                      </span>
                      <button
                        type="button"
                        onClick={() => onActualizarCantidad(item.producto.id, 1)}
                        className="p-1.5 hover:bg-white rounded text-ink-700 cursor-pointer"
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <span className="font-mono font-bold text-sm tabular text-ink-900">
                      ${(item.cantidad * item.precioUnitario).toFixed(2)}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ink-200 bg-ink-50 text-[11px] font-medium text-ink-500">
                  <tr>
                    <th className="px-3 py-2">Artículo</th>
                    <th className="px-2 py-2 text-center">Cant.</th>
                    <th className="px-3 py-2 text-right">P. Unit.</th>
                    <th className="px-3 py-2 text-right">Subtotal</th>
                    <th className="px-2 py-2 text-center w-10"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 bg-white">
                  {carrito.map((item) => (
                    <tr key={item.producto.id} className="hover:bg-ink-50/50">
                      <td className="px-3 py-2.5">
                        <p className="font-semibold text-ink-900 leading-snug">
                          {item.producto.nombre}
                        </p>
                        <p className="text-[11px] text-ink-400 font-mono">
                          {item.producto.modelo || item.producto.marca || '—'}
                        </p>
                      </td>
                      <td className="px-2 py-2.5 text-center">
                        <div className="inline-flex items-center gap-1 bg-ink-100 rounded-lg p-0.5">
                          <button
                            type="button"
                            onClick={() => onActualizarCantidad(item.producto.id, -1)}
                            className="p-1 hover:bg-white rounded text-ink-700 cursor-pointer"
                          >
                            <Minus className="w-3 h-3" />
                          </button>
                          <span className="tabular font-mono font-bold w-6 text-center text-xs text-ink-900">
                            {item.cantidad}
                          </span>
                          <button
                            type="button"
                            onClick={() => onActualizarCantidad(item.producto.id, 1)}
                            className="p-1 hover:bg-white rounded text-ink-700 cursor-pointer"
                          >
                            <Plus className="w-3 h-3" />
                          </button>
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular text-ink-600">
                        ${item.precioUnitario.toFixed(2)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono font-bold tabular text-ink-900">
                        ${(item.cantidad * item.precioUnitario).toFixed(2)}
                      </td>
                      <td className="px-2 py-2.5 text-center">
                        <button
                          type="button"
                          onClick={() => onEliminarItem(item.producto.id)}
                          className="p-1 text-ink-400 hover:text-red-600 rounded cursor-pointer"
                          title="Quitar artículo"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-ink-100 pt-3">
              <button
                type="button"
                onClick={onVolverCatalogo}
                className="text-xs text-brand-600 hover:text-brand-800 font-semibold cursor-pointer flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Agregar más productos</span>
              </button>
              <div className="text-right text-xs text-ink-500">
                <span>Subtotal de artículos: </span>
                <span className="font-mono font-bold text-ink-900 tabular">
                  ${subtotalCarrito.toFixed(2)}
                </span>
              </div>
            </div>
          </div>

          <div className="card p-5 lg:col-span-5 space-y-4">
            <h3 className="text-sm font-bold text-ink-900 border-b border-ink-100 pb-2">
              Datos de Cobro
            </h3>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-ink-700">Comprador</label>
                <button
                  type="button"
                  onClick={onAbrirNuevoComprador}
                  className="text-[11px] text-brand-600 hover:text-brand-800 font-semibold cursor-pointer flex items-center gap-1"
                >
                  <UserPlus className="w-3 h-3" />
                  <span>+ Nuevo Comprador</span>
                </button>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-2">
                <select
                  value={tipoClienteOp}
                  onChange={(e) => {
                    setTipoClienteOp(e.target.value);
                    if (e.target.value === 'publico') setClientePOS(null);
                  }}
                  className="input text-xs py-1.5 px-2 bg-white flex-1 font-medium cursor-pointer"
                >
                  <option value="publico">Público en General</option>
                  <option value="cliente">Cliente Registrado</option>
                </select>

                <div className="w-full sm:w-[145px]">
                  <select
                    value={tipoPrecioSel}
                    disabled={!esAdmin}
                    title={esAdmin ? 'Seleccionar tarifa' : 'Solo Administración puede cambiar la tarifa'}
                    onChange={(e) => esAdmin && onCambiarListaPrecios(e.target.value)}
                    className={`input text-xs py-1.5 px-2 font-medium w-full ${
                      esAdmin ? 'bg-white cursor-pointer' : 'bg-ink-100 text-ink-500 cursor-not-allowed'
                    }`}
                  >
                    {tiposPrecio.map((tp) => (
                      <option key={tp.id} value={tp.id}>
                        Tarifa: {tp.nombre}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {tipoClienteOp === 'cliente' && (
                <div className="space-y-1.5 pt-1">
                  {clientePOS ? (
                    <div className="p-2.5 bg-brand-50 border border-brand-200 rounded-lg flex items-center justify-between text-xs">
                      <div className="truncate">
                        <span className="font-bold text-brand-950 block truncate">
                          {clientePOS.nombre_completo}
                        </span>
                        <span className="text-[11px] text-brand-700 font-mono">
                          {clientePOS.telefono || 'Sin teléfono'}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => setClientePOS(null)}
                        className="p-1 text-brand-700 hover:text-brand-950 cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ) : (
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-400" />
                      <input
                        type="text"
                        placeholder="Buscar cliente por nombre o teléfono..."
                        value={buscarClientePOS}
                        onChange={(e) => setBuscarClientePOS(e.target.value)}
                        className="input pl-8 pr-3 text-xs py-1.5 w-full"
                      />
                      {buscandoClientePOS && (
                        <Loader2 className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 animate-spin text-brand-600" />
                      )}
                      {clientesPOSResultados.length > 0 && (
                        <div className="absolute z-20 left-0 right-0 top-full mt-1 bg-white border border-ink-200 rounded-lg shadow-lg max-h-40 overflow-y-auto">
                          {clientesPOSResultados.map((c) => (
                            <button
                              key={c.id}
                              type="button"
                              onClick={() => {
                                setClientePOS(c);
                                setBuscarClientePOS('');
                                setClientesPOSResultados([]);
                              }}
                              className="w-full text-left p-2 hover:bg-ink-50 border-b border-ink-100 last:border-0 text-xs cursor-pointer"
                            >
                              <p className="font-bold text-ink-900">{c.nombre_completo}</p>
                              <p className="text-[10px] text-ink-500 font-mono">
                                {c.telefono || c.direccion}
                              </p>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="space-y-1.5 pt-1">
              <label className="text-xs font-semibold text-ink-700">Método de Pago</label>
              <div className="grid grid-cols-3 gap-1 bg-ink-100 p-1 rounded-lg text-xs">
                {['efectivo', 'transferencia', 'tarjeta'].map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMetodoPagoPOS(m)}
                    className={`py-1.5 rounded-md text-center font-semibold capitalize transition-all cursor-pointer ${
                      metodoPagoPOS === m
                        ? 'bg-emerald-600 text-white shadow-xs'
                        : 'text-ink-600 hover:text-ink-900'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            </div>

            {metodoPagoPOS === 'efectivo' && (
              <div className="p-3 bg-ink-50 border border-ink-200 rounded-xl space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-ink-700">Monto Recibido ($):</span>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    placeholder="0.00"
                    value={montoRecibido}
                    onChange={(e) => setMontoRecibido(e.target.value)}
                    className="input text-xs py-1 px-2 w-28 text-right font-mono font-bold tabular"
                  />
                </div>

                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-[10px] text-ink-400">Sugerencias:</span>
                  {billetesSugeridos.map((b) => (
                    <button
                      key={b}
                      type="button"
                      onClick={() => setMontoRecibido(b.toString())}
                      className="px-2 py-0.5 rounded bg-white border border-ink-200 hover:border-ink-400 text-[11px] font-mono font-semibold text-ink-700 cursor-pointer tabular"
                    >
                      ${b}
                    </button>
                  ))}
                </div>

                {recibidoNum >= totalNetoCarrito && totalNetoCarrito > 0 && (
                  <div className="p-2 bg-emerald-50 border border-emerald-200 rounded-lg flex items-center justify-between text-xs">
                    <span className="font-semibold text-emerald-900">Cambio a entregar:</span>
                    <span className="font-bold font-mono text-sm text-emerald-800 tabular">
                      ${cambioEntregar.toFixed(2)} MXN
                    </span>
                  </div>
                )}

                {faltantePago > 0 && (
                  <div className="p-2 bg-amber-50 border border-amber-200 rounded-lg flex items-center justify-between text-xs">
                    <span className="font-semibold text-amber-900">Falta por cubrir:</span>
                    <span className="font-bold font-mono text-xs text-amber-800 tabular">
                      ${faltantePago.toFixed(2)} MXN
                    </span>
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1 text-xs">
              <div>
                <label className="text-[11px] font-medium text-ink-600 block mb-1">
                  {esAdmin ? 'Descuento ($)' : 'Descuento ($) · Solo Admin'}
                </label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  max={subtotalCarrito}
                  disabled={!esAdmin}
                  value={esAdmin ? descuentoPOS : '0.00'}
                  onChange={(e) => esAdmin && setDescuentoPOS(e.target.value)}
                  className={`input text-xs py-1 px-2 font-mono tabular text-right ${
                    !esAdmin
                      ? 'bg-ink-100 text-ink-400 cursor-not-allowed'
                      : descuentoInvalido
                      ? 'border-red-400 text-red-700 focus:border-red-500'
                      : ''
                  }`}
                  placeholder="0.00"
                />
                {esAdmin && descuentoInvalido && (
                  <p className="text-[11px] text-red-600 font-medium mt-1">
                    {mensajeDescuentoInvalido}
                  </p>
                )}
              </div>
              <div>
                <label className="text-[11px] font-medium text-ink-600 block mb-1">
                  Notas / Observaciones
                </label>
                <input
                  type="text"
                  value={notasPOS}
                  onChange={(e) => setNotasPOS(e.target.value)}
                  className="input text-xs py-1 px-2"
                  placeholder="Opcional..."
                />
              </div>
            </div>

            <div className="border-t border-ink-100 pt-3 space-y-1.5 text-xs">
              <div className="flex items-center justify-between text-ink-500">
                <span>Subtotal</span>
                <span className="tabular font-mono">${subtotalCarrito.toFixed(2)}</span>
              </div>
              {descuentoAplicado > 0 && !descuentoInvalido && (
                <div className="flex items-center justify-between text-emerald-700 font-medium">
                  <span>Descuento aplicado</span>
                  <span className="tabular font-mono">
                    -${descuentoAplicado.toFixed(2)}
                  </span>
                </div>
              )}
              <div className="flex items-baseline justify-between pt-2 border-t border-ink-100">
                <span className="text-xs font-bold text-ink-700 uppercase tracking-wider">
                  Total a Cobrar
                </span>
                <span className="tabular font-mono font-bold text-2xl text-ink-950">
                  ${totalNetoCarrito.toFixed(2)}
                </span>
              </div>
            </div>

            <button
              type="button"
              disabled={procesandoVenta || carrito.length === 0 || descuentoInvalido}
              onClick={onCompletarVenta}
              className="w-full h-12 btn btn-primary text-sm font-bold flex items-center justify-center gap-2 cursor-pointer bg-emerald-600 hover:bg-emerald-700 shadow-xs disabled:opacity-50"
            >
              {procesandoVenta ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Procesando venta...</span>
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-4 w-4" />
                  <span>Completar Venta y Generar Ticket</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
