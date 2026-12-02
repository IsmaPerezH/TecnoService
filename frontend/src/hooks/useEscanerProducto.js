// Estado y busqueda compartidos por los modales que escanean articulos del inventario.
import { useState } from 'react';
import { agregarProductoEscaneado, buscarProductoPorCodigo } from '../utils/inventario';

// Agrega o incrementa un producto escaneado dentro de la lista de articulos del formulario.
export function useEscanerProducto({
  productos,
  setForm,
  campoItems = 'detalles',
  campoCantidad = 'cantidad',
  mensajeNoEncontrado = 'no encontrado en el catálogo.',
}) {
  const [escanerAbierto, setEscanerAbierto] = useState(false);
  const [avisoEscaneo, setAvisoEscaneo] = useState('');

  const abrirEscaner = () => {
    setAvisoEscaneo('');
    setEscanerAbierto(true);
  };

  const cerrarEscaner = () => setEscanerAbierto(false);

  const handleCodigo = (codigo) => {
    const match = buscarProductoPorCodigo(productos, codigo);
    if (!match) {
      setAvisoEscaneo(`Código "${codigo}" ${mensajeNoEncontrado}`);
      return;
    }
    setAvisoEscaneo('');
    setForm((prev) => ({
      ...prev,
      [campoItems]: agregarProductoEscaneado(prev[campoItems], match.id, campoCantidad),
    }));
  };

  return { escanerAbierto, avisoEscaneo, abrirEscaner, cerrarEscaner, handleCodigo };
}
