// Utilidades puras para buscar articulos escaneados y actualizar listas de movimientos.

// Busca un producto por codigo de barras o modelo, sin distinguir mayusculas.
export function buscarProductoPorCodigo(productos, codigo) {
  const term = String(codigo || '').trim().toLowerCase();
  if (!term) return null;
  return (
    productos.find(
      (p) =>
        (p.codigo_barras && p.codigo_barras.trim().toLowerCase() === term) ||
        (p.modelo && p.modelo.trim().toLowerCase() === term)
    ) || null
  );
}

// Agrega una unidad del producto a la lista o incrementa la cantidad si ya existe.
export function agregarProductoEscaneado(items, productoId, campoCantidad = 'cantidad') {
  const pid = String(productoId);
  const copia = [...(items || [])];
  const idx = copia.findIndex((d) => String(d.producto_id) === pid);
  if (idx >= 0) {
    copia[idx] = {
      ...copia[idx],
      [campoCantidad]: (parseFloat(copia[idx][campoCantidad]) || 0) + 1,
    };
  } else if (copia.length === 1 && !copia[0].producto_id) {
    copia[0] = { producto_id: pid, [campoCantidad]: 1 };
  } else {
    copia.push({ producto_id: pid, [campoCantidad]: 1 });
  }
  return copia;
}
