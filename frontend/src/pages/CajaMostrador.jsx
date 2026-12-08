// Punto de venta en mostrador, historial de ventas y corte de caja.
import React, { useState, useEffect, useMemo } from 'react';
import { useLocation } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  ShoppingBag,
  Search,
  X,
  History,
  Package,
  ArrowRight,
  ShoppingCart,
  Receipt,
  ScanBarcode,
} from 'lucide-react';
import { PageHeader, PageTabs, FilterChips, EmptyState, ToastNotification, ConfirmModal, Skeleton } from '../components/ui';
import PanelCorteDiario from '../components/caja/PanelCorteDiario';
import TabHistorialVentas from '../components/caja/TabHistorialVentas';
import PasoCobroPOS from '../components/caja/PasoCobroPOS';
import ModalNuevoComprador from '../components/caja/ModalNuevoComprador';
import EscanerCodigoBarras from '../components/inventario/EscanerCodigoBarras';
import { imprimirTicketVenta } from '../utils/impresion';

// Gestiona ventas de productos en mostrador, historial y corte diario.
export default function CajaMostrador() {
  const { user } = useAuth();
  const esAdmin = user?.rol_id === 1;
  const location = useLocation();
  const [tabActiva, setTabActiva] = useState('ventas_pos');
  const [pasoVenta, setPasoVenta] = useState('catalogo');
  const [clientesPOSResultados, setClientesPOSResultados] = useState([]);
  const [buscandoClientePOS, setBuscandoClientePOS] = useState(false);
  const [productosPOS, setProductosPOS] = useState([]);
  const [cargandoProductos, setCargandoProductos] = useState(true);
  const [buscarProdPOS, setBuscarProdPOS] = useState('');
  const [tiposPrecio, setTiposPrecio] = useState([]);
  const [tipoPrecioSel, setTipoPrecioSel] = useState(1);
  const [tipoClienteOp, setTipoClienteOp] = useState('publico');
  const [clientePOS, setClientePOS] = useState(null);
  const [carrito, setCarrito] = useState([]);
  const [descuentoPOS, setDescuentoPOS] = useState('0.00');
  const [metodoPagoPOS, setMetodoPagoPOS] = useState('efectivo');
  const [montoRecibido, setMontoRecibido] = useState('');
  const [notasPOS, setNotasPOS] = useState('');
  const [procesandoVenta, setProcesandoVenta] = useState(false);
  const [ultimaVenta, setUltimaVenta] = useState(null);
  const [errorPOS, setErrorPOS] = useState('');
  const [escanerPOSAbierto, setEscanerPOSAbierto] = useState(false);
  const [categoriaSelPOS, setCategoriaSelPOS] = useState('todas');
  const [buscarClientePOS, setBuscarClientePOS] = useState('');
  const [modalNuevoComprador, setModalNuevoComprador] = useState(false);
  const [formNuevoComprador, setFormNuevoComprador] = useState({
    nombre_completo: '',
    telefono: '',
    direccion: 'San Pedro y San Pablo Teposcolula',
  });
  const [guardandoComprador, setGuardandoComprador] = useState(false);
  const [historialVentas, setHistorialVentas] = useState([]);
  const [cargandoHistorial, setCargandoHistorial] = useState(true);
  const [buscarHistorial, setBuscarHistorial] = useState('');
  const [paginaHistorial, setPaginaHistorial] = useState(1);
  const [ventaACancelar, setVentaACancelar] = useState(null);
  const [cancelandoVenta, setCancelandoVenta] = useState(false);
  const [errorHistorial, setErrorHistorial] = useState('');

  useEffect(() => {
    if (tipoClienteOp !== 'cliente') return;
    let activo = true;
    const timer = setTimeout(async () => {
      if (activo) setBuscandoClientePOS(true);
      try {
        const params = { limite: 25 };
        const term = buscarClientePOS.trim();
        if (term) params.buscar = term;
        const res = await api.get('/clientes', { params });
        if (activo) {
          setClientesPOSResultados(res.data || []);
        }
      } catch (err) {
        console.error('Error al consultar clientes mostrador:', err);
      } finally {
        if (activo) setBuscandoClientePOS(false);
      }
    }, 250);

    return () => {
      activo = false;
      clearTimeout(timer);
    };
  }, [buscarClientePOS, tipoClienteOp]);

  const cargarProductosPOS = () => {
    api.get('/inventario/productos').then((res) => setProductosPOS(res.data || [])).catch(() => {});
  };

  const cargarHistorial = async () => {
    setCargandoHistorial(true);
    try {
      const resVentas = await api.get('/ventas?limite=150');
      setHistorialVentas(resVentas.data || []);
    } catch (err) {
      console.error('Error al cargar historial de ventas:', err);
    } finally {
      setCargandoHistorial(false);
    }
  };

  // Cancela la venta seleccionada y actualiza inventario e historial.
  const confirmarCancelarVenta = async () => {
    if (!ventaACancelar) return;
    setCancelandoVenta(true);
    setErrorHistorial('');
    try {
      await api.post(`/ventas/${ventaACancelar.id}/cancelar`, {
        motivo: 'Cancelada desde historial de mostrador',
      });
      setVentaACancelar(null);
      await cargarHistorial();
      cargarProductosPOS();
    } catch (err) {
      setErrorHistorial(err.response?.data?.detail || 'No se pudo cancelar la venta.');
      setVentaACancelar(null);
    } finally {
      setCancelandoVenta(false);
    }
  };

  useEffect(() => {
    let activo = true;
    Promise.allSettled([
      api.get('/inventario/productos'),
      api.get('/ventas/tipos-precio'),
      api.get('/ventas?limite=150'),
    ]).then(([resProds, resTipos, resVentas]) => {
      if (!activo) return;
      if (resProds.status === 'fulfilled') setProductosPOS(resProds.value.data || []);
      if (resTipos.status === 'fulfilled') {
        setTiposPrecio(resTipos.value.data || []);
      } else {
        setTiposPrecio([
          { id: 1, nombre: 'General', descripcion: 'Público en general' },
          { id: 2, nombre: 'Nuevo', descripcion: 'Promocional' },
          { id: 3, nombre: 'Frecuente', descripcion: 'Preferencial / Mayoreo' },
        ]);
      }
      if (resVentas.status === 'fulfilled') setHistorialVentas(resVentas.value.data || []);
      setCargandoProductos(false);
      setCargandoHistorial(false);
    });

    if (location.state?.clienteId) {
      api.get(`/clientes/${location.state.clienteId}`).then((res) => {
        if (activo && res.data) {
          setTipoClienteOp('cliente');
          setClientePOS(res.data);
          setTipoPrecioSel(res.data.tipo_precio_pred_id ? Number(res.data.tipo_precio_pred_id) : 1);
        }
      }).catch(() => {});
    }

    return () => {
      activo = false;
    };
  }, [location]);

  // Obtiene el precio de venta configurado según la lista elegida (0 si no tiene precio asignado).
  const obtenerPrecioProductoPorTipo = (producto, tipoId) => {
    if (!producto.precios || producto.precios.length === 0) {
      return 0;
    }
    const match = producto.precios.find((p) => p.tipo_precio_id === parseInt(tipoId));
    if (match && parseFloat(match.precio) > 0) {
      return parseFloat(match.precio);
    }
    const general = producto.precios.find((p) => p.tipo_precio_id === 1);
    if (general && parseFloat(general.precio) > 0) {
      return parseFloat(general.precio);
    }
    return 0;
  };

  // Agrega un producto al carrito validando que haya existencia y precio de venta disponible.
  const agregarAlCarrito = (prod) => {
    setErrorPOS('');
    if (parseFloat(prod.stock_actual) <= 0) {
      setErrorPOS(`El producto "${prod.nombre}" no cuenta con stock disponible en bodega.`);
      return;
    }

    const precioUnit = obtenerPrecioProductoPorTipo(prod, tipoPrecioSel);
    if (precioUnit <= 0) {
      setErrorPOS(
        `El producto "${prod.nombre}" no tiene un precio de venta configurado en Inventario.`
      );
      return;
    }

    setCarrito((prev) => {
      const existe = prev.find((item) => item.producto.id === prod.id);
      if (existe) {
        if (existe.cantidad >= parseFloat(prod.stock_actual)) {
          setErrorPOS(`Stock máximo alcanzado (${prod.stock_actual} unidades) para "${prod.nombre}".`);
          return prev;
        }
        return prev.map((item) =>
          item.producto.id === prod.id ? { ...item, cantidad: item.cantidad + 1 } : item
        );
      } else {
        return [...prev, { producto: prod, cantidad: 1, precioUnitario: precioUnit }];
      }
    });
  };

  const actualizarCantidadItem = (prodId, delta) => {
    setCarrito((prev) =>
      prev
        .map((item) => {
          if (item.producto.id === prodId) {
            const nuevaCant = item.cantidad + delta;
            if (nuevaCant > parseFloat(item.producto.stock_actual)) {
              setErrorPOS(`Stock disponible en bodega: ${item.producto.stock_actual}`);
              return item;
            }
            return nuevaCant > 0 ? { ...item, cantidad: nuevaCant } : null;
          }
          return item;
        })
        .filter(Boolean)
    );
  };

  const eliminarItemCarrito = (prodId) => {
    setCarrito((prev) => prev.filter((item) => item.producto.id !== prodId));
  };

  const cambiarListaPreciosPOS = (nuevoTipoId) => {
    setTipoPrecioSel(nuevoTipoId);
    setCarrito((prev) =>
      prev.map((item) => ({
        ...item,
        precioUnitario: obtenerPrecioProductoPorTipo(item.producto, nuevoTipoId),
      }))
    );
  };

  const seleccionarClientePOS = (cli) => {
    setClientePOS(cli);
    const tarifaObjetivo = cli?.tipo_precio_pred_id ? Number(cli.tipo_precio_pred_id) : 1;
    cambiarListaPreciosPOS(tarifaObjetivo);
  };

  const subtotalCarrito = carrito.reduce((sum, i) => sum + i.cantidad * i.precioUnitario, 0);
  const descuentoRaw = descuentoPOS === '' ? 0 : parseFloat(descuentoPOS);
  const descuentoInvalido =
    descuentoPOS !== '' &&
    (Number.isNaN(descuentoRaw) || descuentoRaw < 0 || descuentoRaw > subtotalCarrito);
  const mensajeDescuentoInvalido = !descuentoInvalido
    ? ''
    : Number.isNaN(descuentoRaw) || descuentoRaw < 0
      ? 'El descuento no puede ser negativo.'
      : `El descuento no puede superar el subtotal ($${subtotalCarrito.toFixed(2)}).`;
  const descuentoAplicado = Number.isNaN(descuentoRaw)
    ? 0
    : Math.min(subtotalCarrito, Math.max(0, descuentoRaw));
  const totalNetoCarrito = Math.max(0, subtotalCarrito - descuentoAplicado);
  const totalArticulosCarrito = carrito.reduce((sum, item) => sum + item.cantidad, 0);

  const obtenerCantidadEnCarrito = (prodId) => {
    const item = carrito.find((i) => i.producto.id === prodId);
    return item ? item.cantidad : 0;
  };

  const billetesSugeridos = useMemo(() => {
    const total = totalNetoCarrito;
    if (total <= 0) return [];
    const redondeado = Math.ceil(total);
    const sugerencias = [redondeado];
    [50, 100, 200, 500, 1000].forEach((den) => {
      if (den >= total && !sugerencias.includes(den)) {
        sugerencias.push(den);
      }
    });
    return sugerencias.slice(0, 4);
  }, [totalNetoCarrito]);

  const recibidoNum = parseFloat(montoRecibido) || 0;
  const cambioEntregar = recibidoNum >= totalNetoCarrito ? recibidoNum - totalNetoCarrito : 0;
  const faltantePago = recibidoNum > 0 && recibidoNum < totalNetoCarrito ? totalNetoCarrito - recibidoNum : 0;

  const alTeclaBuscarProd = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const term = buscarProdPOS.trim();
      if (!term) return;

      const matchCodigo = productosPOS.find(
        (p) => p.codigo_barras && p.codigo_barras.trim().toLowerCase() === term.toLowerCase()
      );
      if (matchCodigo) {
        agregarAlCarrito(matchCodigo);
        setBuscarProdPOS('');
        return;
      }

      const matchModelo = productosPOS.find(
        (p) => p.modelo && p.modelo.trim().toLowerCase() === term.toLowerCase()
      );
      if (matchModelo) {
        agregarAlCarrito(matchModelo);
        setBuscarProdPOS('');
        return;
      }

      if (productosPOSFiltrados.length === 1) {
        agregarAlCarrito(productosPOSFiltrados[0]);
        setBuscarProdPOS('');
      }
    }
  };

  const crearNuevoCompradorRapido = async (e) => {
    e.preventDefault();
    if (guardandoComprador) return;
    setGuardandoComprador(true);
    setErrorPOS('');

    try {
      const payload = {
        nombre_completo: formNuevoComprador.nombre_completo.trim(),
        telefono: formNuevoComprador.telefono.trim(),
        direccion: formNuevoComprador.direccion.trim(),
        tipo_cliente_id: 3, // Solo Compra de Productos
      };
      const res = await api.post('/clientes', payload);
      setModalNuevoComprador(false);

      // Seleccionar automáticamente
      setTipoClienteOp('cliente');
      seleccionarClientePOS(res.data);
      setFormNuevoComprador({
        nombre_completo: '',
        telefono: '',
        direccion: 'San Pedro y San Pablo Teposcolula',
      });
    } catch (err) {
      setErrorPOS(err.response?.data?.detail || 'Error al registrar comprador rápido.');
    } finally {
      setGuardandoComprador(false);
    }
  };

  // Registra la venta en el servidor, limpia el carrito y recarga existencias.
  const completarVentaPOS = async (e) => {
    e.preventDefault();
    if (procesandoVenta) return;
    if (carrito.length === 0) {
      setErrorPOS('El carrito de compras está vacío.');
      return;
    }
    if (descuentoInvalido) {
      setErrorPOS(mensajeDescuentoInvalido || 'Verifica el monto del descuento.');
      return;
    }
    setProcesandoVenta(true);
    setErrorPOS('');

    const payload = {
      cliente_id: tipoClienteOp === 'cliente' && clientePOS ? clientePOS.id : null,
      nombre_comprador_snapshot:
        tipoClienteOp === 'publico'
          ? 'Público en General'
          : clientePOS
          ? clientePOS.nombre_completo
          : 'Comprador',
      tipo_precio_id: parseInt(tipoPrecioSel),
      metodo_pago: metodoPagoPOS,
      descuento: descuentoAplicado,
      notas: notasPOS.trim() || 'Venta en mostrador',
      detalles: carrito.map((i) => ({
        producto_id: i.producto.id,
        cantidad: i.cantidad,
        precio_unitario: i.precioUnitario,
      })),
    };

    try {
      const res = await api.post('/ventas', payload);
      setUltimaVenta(res.data);
      setCarrito([]);
      setDescuentoPOS('0.00');
      setMontoRecibido('');
      setNotasPOS('');
      cargarProductosPOS();
      cargarHistorial();
    } catch (err) {
      setErrorPOS(err.response?.data?.detail || 'Error al procesar la venta en mostrador.');
    } finally {
      setProcesandoVenta(false);
    }
  };

  const topCategorias = useMemo(() => {
    const prodCatMap = {};
    productosPOS.forEach((p) => {
      if (p.id && p.categoria) {
        prodCatMap[p.id] = p.categoria;
      }
    });

    const conteo = {};
    historialVentas.forEach((v) => {
      (v.detalles || []).forEach((d) => {
        const cat = prodCatMap[d.producto_id];
        if (cat) {
          conteo[cat] = (conteo[cat] || 0) + (Number(d.cantidad) || 1);
        }
      });
    });

    const categoriasOrdenadas = Object.entries(conteo)
      .sort((a, b) => b[1] - a[1])
      .map(([cat]) => cat);

    const categoriasDisponibles = Array.from(new Set(productosPOS.map((p) => p.categoria).filter(Boolean)));
    const combinadas = [
      ...categoriasOrdenadas,
      ...categoriasDisponibles.filter((c) => !categoriasOrdenadas.includes(c)),
    ];

    const etiquetas = {
      antena: 'Antenas',
      router: 'Routers',
      cable: 'Cables',
      conector: 'Conectores',
      fuente: 'Fuentes PoE',
      switch: 'Switches',
      accesorio: 'Accesorios',
      computo: 'Cómputo',
      papeleria: 'Papelería',
      otro: 'Otros',
    };

    const top5 = combinadas.slice(0, 5).map((cat) => ({
      valor: cat,
      label: etiquetas[cat] || cat.charAt(0).toUpperCase() + cat.slice(1),
    }));

    return [{ valor: 'todas', label: 'Todos' }, ...top5];
  }, [productosPOS, historialVentas]);

  const termProd = buscarProdPOS.toLowerCase().trim();
  const productosPOSFiltrados = productosPOS.filter((p) => {
    const matchCat = categoriaSelPOS === 'todas' || p.categoria === categoriaSelPOS;
    const matchSearch =
      !termProd ||
      p.nombre?.toLowerCase().includes(termProd) ||
      p.modelo?.toLowerCase().includes(termProd) ||
      p.marca?.toLowerCase().includes(termProd) ||
      p.codigo_barras?.toLowerCase().includes(termProd);
    return matchCat && matchSearch;
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Caja Mostrador"
        icon={ShoppingBag}
      />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={(id) => {
          setTabActiva(id);
          if (id === 'historial') cargarHistorial();
        }}
        tabs={[
          { id: 'ventas_pos', label: 'Venta de Mostrador', icon: ShoppingBag },
          { id: 'historial', label: 'Historial de Ventas', icon: History },
          { id: 'corte', label: 'Corte de Caja', icon: Receipt },
        ]}
      />

      {tabActiva === 'ventas_pos' && (
        <div className="space-y-4">
          {pasoVenta === 'catalogo' && (
            <div className="space-y-4">
              <div className="card p-4 space-y-3">
                <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">
                  <div className="flex items-center gap-2 flex-1">
                    <div className="relative flex-1">
                      <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-ink-400" />
                      <input
                        type="text"
                        placeholder="Buscar por artículo, modelo, o escanear código de barras (Enter)..."
                        value={buscarProdPOS}
                        onChange={(e) => setBuscarProdPOS(e.target.value)}
                        onKeyDown={alTeclaBuscarProd}
                        className="input pl-9 pr-9 text-xs py-2 w-full"
                      />
                      {buscarProdPOS && (
                        <button
                          type="button"
                          onClick={() => setBuscarProdPOS('')}
                          className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 p-0.5 cursor-pointer"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => setEscanerPOSAbierto(true)}
                      title="Escanear código de barras"
                      aria-label="Escanear código de barras"
                      className="btn btn-secondary p-2 shrink-0"
                    >
                      <ScanBarcode className="w-4 h-4 text-ink-600" />
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-3 shrink-0">
                    <div className="flex items-center gap-1.5 bg-ink-50 px-2.5 py-1 rounded-lg border border-ink-200 flex-1 sm:flex-none justify-between sm:justify-start">
                      <span className="text-[11px] font-medium text-ink-500 whitespace-nowrap">Tarifa:</span>
                      <select
                        value={tipoPrecioSel}
                        onChange={(e) => cambiarListaPreciosPOS(e.target.value)}
                        className="bg-transparent text-xs font-semibold text-ink-800 outline-none cursor-pointer py-1"
                      >
                        {tiposPrecio.map((tp) => (
                          <option key={tp.id} value={tp.id}>
                            {tp.nombre}
                          </option>
                        ))}
                      </select>
                    </div>

                    {carrito.length > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setUltimaVenta(null);
                          setPasoVenta('cobro');
                        }}
                        className="btn btn-success text-xs flex items-center justify-center gap-2 cursor-pointer font-bold px-3.5 py-2 shadow-xs w-full sm:w-auto"
                      >
                        <ShoppingCart className="w-3.5 h-3.5" />
                        <span>Pagar · ${totalNetoCarrito.toFixed(2)}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <div className="border-t border-ink-100 pt-2.5">
                  <FilterChips
                    value={categoriaSelPOS}
                    onChange={(val) =>
                      setCategoriaSelPOS(val === categoriaSelPOS && val !== 'todas' ? 'todas' : val)
                    }
                    options={topCategorias.map((c) => ({ id: c.valor, label: c.label }))}
                  />
                </div>
              </div>

              {errorPOS && (
                <ToastNotification
                  type="error"
                  message={errorPOS}
                  onClose={() => setErrorPOS('')}
                />
              )}

              {cargandoProductos ? (
                <div role="status" aria-label="Cargando catálogo de mostrador" className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
                  {Array.from({ length: 8 }).map((_, idx) => (
                    <div
                      key={idx}
                      className="p-4 rounded-xl border border-ink-200 bg-white flex flex-col justify-between min-h-[130px]"
                    >
                      <div className="space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <Skeleton className="h-2.5 w-20" />
                          <Skeleton className="h-4 w-14 rounded" />
                        </div>
                        <Skeleton className="h-3.5 w-full" />
                        <Skeleton className="h-3.5 w-3/4" />
                      </div>
                      <div className="flex items-baseline justify-between border-t border-ink-100 pt-1.5 mt-2">
                        <Skeleton className="h-3 w-14" />
                        <Skeleton className="h-4 w-16" />
                      </div>
                    </div>
                  ))}
                </div>
              ) : productosPOSFiltrados.length === 0 ? (
                <div className="card">
                  <EmptyState
                    icon={Package}
                    title="Sin artículos coincidentes"
                    description="No se encontraron productos en bodega con la categoría o búsqueda actual."
                    action={
                      (buscarProdPOS || categoriaSelPOS !== 'todas') && (
                        <button
                          type="button"
                          onClick={() => {
                            setBuscarProdPOS('');
                            setCategoriaSelPOS('todas');
                          }}
                          className="btn btn-secondary text-xs cursor-pointer"
                        >
                          Mostrar todo el catálogo
                        </button>
                      )
                    }
                  />
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
                  {productosPOSFiltrados.map((p) => {
                    const sinStock = parseFloat(p.stock_actual) <= 0;
                    const esStockBajo = !sinStock && parseFloat(p.stock_actual) <= (parseFloat(p.stock_minimo) || 3);
                    const precio = obtenerPrecioProductoPorTipo(p, tipoPrecioSel);
                    const cantEnCarrito = obtenerCantidadEnCarrito(p.id);

                    return (
                      <div
                        key={p.id}
                        className={`p-4 rounded-xl border transition-all flex flex-col justify-between min-h-[130px] ${
                          sinStock
                            ? 'border-ink-200 bg-ink-50/70 opacity-40 cursor-not-allowed'
                            : cantEnCarrito > 0
                            ? 'border-brand-500 bg-brand-50/15 shadow-xs'
                            : esStockBajo
                            ? 'border-amber-300 bg-amber-50/20 hover:border-amber-400 hover:shadow-xs'
                            : 'border-ink-200 bg-white hover:border-brand-400 hover:shadow-xs'
                        }`}
                      >
                        <div
                          onClick={() => !sinStock && agregarAlCarrito(p)}
                          className={!sinStock ? 'cursor-pointer flex-1' : ''}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="text-[10px] text-ink-400 truncate">
                              {p.modelo || p.marca || 'Artículo'}
                            </span>
                            {cantEnCarrito > 0 ? (
                              <span className="px-1.5 py-0.2 rounded text-[10px] font-bold bg-brand-600 text-white tabular font-mono">
                                {cantEnCarrito} en carrito
                              </span>
                            ) : esStockBajo ? (
                              <span className="px-1.5 py-0.2 rounded text-[9.5px] font-bold bg-amber-100 text-amber-800 border border-amber-300">
                                Stock bajo
                              </span>
                            ) : null}
                          </div>
                          <p className="text-xs font-semibold text-ink-900 line-clamp-2 leading-snug mt-1 hover:text-brand-600">
                            {p.nombre}
                          </p>
                        </div>

                        <div className="flex items-baseline justify-between border-t border-ink-100 pt-1.5 mt-2">
                          <span className={`text-[11px] font-mono ${esStockBajo ? 'text-amber-800 font-semibold' : 'text-ink-400'}`}>
                            {sinStock ? 'Agotado' : `${parseFloat(p.stock_actual)} ${p.unidad_medida || 'pz'}`}
                          </span>
                          <span className={`tabular font-bold text-sm font-mono ${precio > 0 ? 'text-ink-900' : 'text-amber-700'}`}>
                            {precio > 0 ? `$${precio.toFixed(2)}` : 'Sin precio'}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {pasoVenta === 'cobro' && (
            <PasoCobroPOS
              carrito={carrito}
              ultimaVenta={ultimaVenta}
              errorPOS={errorPOS}
              subtotalCarrito={subtotalCarrito}
              totalNetoCarrito={totalNetoCarrito}
              totalArticulosCarrito={totalArticulosCarrito}
              tipoClienteOp={tipoClienteOp}
              setTipoClienteOp={setTipoClienteOp}
              clientePOS={clientePOS}
              setClientePOS={seleccionarClientePOS}
              buscarClientePOS={buscarClientePOS}
              setBuscarClientePOS={setBuscarClientePOS}
              buscandoClientePOS={buscandoClientePOS}
              clientesPOSResultados={clientesPOSResultados}
              setClientesPOSResultados={setClientesPOSResultados}
              tiposPrecio={tiposPrecio}
              tipoPrecioSel={tipoPrecioSel}
              onCambiarListaPrecios={cambiarListaPreciosPOS}
              metodoPagoPOS={metodoPagoPOS}
              setMetodoPagoPOS={setMetodoPagoPOS}
              montoRecibido={montoRecibido}
              setMontoRecibido={setMontoRecibido}
              billetesSugeridos={billetesSugeridos}
              recibidoNum={recibidoNum}
              cambioEntregar={cambioEntregar}
              faltantePago={faltantePago}
              esAdmin={esAdmin}
              descuentoPOS={descuentoPOS}
              setDescuentoPOS={setDescuentoPOS}
              descuentoAplicado={descuentoAplicado}
              descuentoInvalido={descuentoInvalido}
              mensajeDescuentoInvalido={mensajeDescuentoInvalido}
              notasPOS={notasPOS}
              setNotasPOS={setNotasPOS}
              procesandoVenta={procesandoVenta}
              onVolverCatalogo={() => setPasoVenta('catalogo')}
              onVaciarCarrito={() => {
                setCarrito([]);
                setPasoVenta('catalogo');
              }}
              onActualizarCantidad={actualizarCantidadItem}
              onEliminarItem={eliminarItemCarrito}
              onAbrirNuevoComprador={() => setModalNuevoComprador(true)}
              onCompletarVenta={completarVentaPOS}
              onImprimirTicket={imprimirTicketVenta}
              onNuevaVenta={() => {
                setUltimaVenta(null);
                setPasoVenta('catalogo');
              }}
            />
          )}
        </div>
      )}

      {pasoVenta === 'cobro' && errorPOS && (
        <ToastNotification type="error" message={errorPOS} onClose={() => setErrorPOS('')} />
      )}
      {tabActiva === 'historial' && (
        <TabHistorialVentas
          ventas={historialVentas}
          cargando={cargandoHistorial}
          buscar={buscarHistorial}
          onBuscarChange={setBuscarHistorial}
          pagina={paginaHistorial}
          onPaginaChange={setPaginaHistorial}
          onRefrescar={cargarHistorial}
          onImprimirTicket={imprimirTicketVenta}
          esAdmin={esAdmin}
          onCancelarVenta={(v) => setVentaACancelar(v)}
          errorHistorial={errorHistorial}
          onDismissError={() => setErrorHistorial('')}
        />
      )}

      {tabActiva === 'corte' && (
        <PanelCorteDiario
          modulo="mostrador"
          tituloDocumento="Corte de Caja Mostrador"
          encabezadoImpresion="TECNO SERVICE EBEN-EZER — CORTE DE CAJA MOSTRADOR"
          columnaPersona="Comprador"
          mensajeVacio="No hubo ventas registradas en este periodo."
        />
      )}

      {modalNuevoComprador && (
        <ModalNuevoComprador
          open={true}
          onClose={() => setModalNuevoComprador(false)}
          form={formNuevoComprador}
          setForm={setFormNuevoComprador}
          guardando={guardandoComprador}
          onSubmit={crearNuevoCompradorRapido}
        />
      )}

      <EscanerCodigoBarras
        open={escanerPOSAbierto}
        onClose={() => setEscanerPOSAbierto(false)}
        titulo="Escanear producto"
        onDetectado={(codigo) => {
          const term = codigo.trim().toLowerCase();
          const match = productosPOS.find(
            (p) =>
              (p.codigo_barras && p.codigo_barras.trim().toLowerCase() === term) ||
              (p.modelo && p.modelo.trim().toLowerCase() === term)
          );
          if (match) {
            agregarAlCarrito(match);
            setBuscarProdPOS('');
          } else {
            setErrorPOS(`No se encontró ningún producto con el código "${codigo}".`);
          }
        }}
      />

      <ConfirmModal
        open={Boolean(ventaACancelar)}
        title="Cancelar venta de mostrador"
        message={
          ventaACancelar
            ? `¿Confirmas cancelar el ticket #${ventaACancelar.id} por $${parseFloat(ventaACancelar.total || 0).toFixed(2)} MXN? Se reingresarán las unidades al inventario.`
            : ''
        }
        confirmLabel="Cancelar venta"
        cancelLabel="Conservar"
        tone="danger"
        loading={cancelandoVenta}
        onConfirm={confirmarCancelarVenta}
        onCancel={() => setVentaACancelar(null)}
      />
    </div>
  );
}
