// Gestión de bodega, movimientos de stock, vales de salida y stock de técnicos.
import React, { useState, useEffect, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import api from '../services/api';
import { imprimirValeMaterial } from '../utils/impresion';
import {
  Package,
  Plus,
  AlertTriangle,
  ArrowDownRight,
  Trash2,
  Edit,
  Truck,
  RefreshCw,
  Users,
  Clock,
  ScanBarcode,
} from 'lucide-react';
import {
  PageHeader,
  PageTabs,
  ActionButton,
  DataTableContainer,
  EmptyState,
  Badge,
  Th,
  ToastNotification,
  SkeletonTableRows,
  Modal,
  FilterPills,
} from '../components/ui';
import TabValesSalida from '../components/inventario/TabValesSalida';
import TabStockTecnicos from '../components/inventario/TabStockTecnicos';
import {
  ModalProducto,
  ModalEntradaStock,
  ModalEliminarProducto,
} from '../components/inventario/ModalesBodega';
import {
  ModalNuevoVale,
  ModalLiquidarVale,
} from '../components/inventario/ModalesVales';
import {
  ModalTraspasoTecnico,
  ModalDevolucionTecnico,
} from '../components/inventario/ModalesStockTecnico';
import EscanerCodigoBarras from '../components/inventario/EscanerCodigoBarras';

const CATEGORIAS = [
  { valor: 'antena', etiqueta: 'Antena' },
  { valor: 'router', etiqueta: 'Router' },
  { valor: 'switch', etiqueta: 'Switch' },
  { valor: 'cable', etiqueta: 'Cable' },
  { valor: 'conector', etiqueta: 'Conector' },
  { valor: 'fuente', etiqueta: 'Fuente PoE' },
  { valor: 'accesorio', etiqueta: 'Accesorio' },
  { valor: 'papeleria', etiqueta: 'Papelería' },
  { valor: 'computo', etiqueta: 'Cómputo' },
  { valor: 'otro', etiqueta: 'Otro' },
];

const PRODUCTO_INICIAL = {
  id: null,
  nombre: '',
  codigo_barras: '',
  marca: '',
  modelo: '',
  descripcion: '',
  categoria: 'antena',
  unidad_medida: 'pieza',
  es_serializable: false,
  stock_minimo: 0,
  precio_costo: '',
  precio_general: '',
  precio_nuevo: '',
  precio_frecuente: '',
  stock_inicial: 0,
};

// Administra catálogo de productos, entradas, vales de salida y material en campo.
export default function Inventario() {
  const location = useLocation();
  const [tabActiva, setTabActiva] = useState(() => {
    if (location.state?.tab === 'vales') return 'vales';
    if (location.state?.tab === 'tecnicos') return 'tecnicos';
    return 'catalogo';
  });
  const [productos, setProductos] = useState([]);
  const [cargandoProductos, setCargandoProductos] = useState(true);
  const [buscar, setBuscar] = useState('');
  const [categoriaSel, setCategoriaSel] = useState('todas');
  const [filtroBajos, setFiltroBajos] = useState(false);
  const [toast, setToast] = useState(null);
  const [modalProductoAbierto, setModalProductoAbierto] = useState(false);
  const [escanerBusquedaAbierto, setEscanerBusquedaAbierto] = useState(false);
  const [modalStockAbierto, setModalStockAbierto] = useState(false);
  const [productoAEliminar, setProductoAEliminar] = useState(null);
  const [vales, setVales] = useState([]);
  const [cargandoVales, setCargandoVales] = useState(false);
  const [tecnicos, setTecnicos] = useState([]);
  const [buscarVales, setBuscarVales] = useState('');
  const [filtroEstadoVale, setFiltroEstadoVale] = useState('todos');
  const [modalNuevoVale, setModalNuevoVale] = useState(false);
  const [formNuevoVale, setFormNuevoVale] = useState({
    tecnico_id: '',
    motivo: '',
    detalles: [{ producto_id: '', cantidad_entregada: 1 }],
  });
  const [modalLiquidarVale, setModalLiquidarVale] = useState(false);
  const [valeALiquidar, setValeALiquidar] = useState(null);
  const [formLiquidarVale, setFormLiquidarVale] = useState({
    notas_liquidacion: '',
    detalles: [],
  });
  const [stockTecnicos, setStockTecnicos] = useState([]);
  const [cargandoStockTecnicos, setCargandoStockTecnicos] = useState(false);
  const [buscarStockTecnicos, setBuscarStockTecnicos] = useState('');
  const [filtroTecnicoStock, setFiltroTecnicoStock] = useState('todos');
  const [modalTraspasoTecnico, setModalTraspasoTecnico] = useState(false);
  const [formTraspasoTecnico, setFormTraspasoTecnico] = useState({
    tecnico_id: '',
    motivo: '',
    detalles: [{ producto_id: '', cantidad: 1 }],
  });
  const [modalDevolucionTecnico, setModalDevolucionTecnico] = useState(false);
  const [formDevolucionTecnico, setFormDevolucionTecnico] = useState({
    tecnico_id: '',
    nombre_tecnico: '',
    motivo: '',
    detalles: [],
  });
  const [guardando, setGuardando] = useState(false);
  const [errorModal, setErrorModal] = useState('');
  const [formProducto, setFormProducto] = useState(PRODUCTO_INICIAL);
  const [formStock, setFormStock] = useState({
    tipo: 'entrada',
    motivo: 'Compra de lote',
    items: [{ producto_id: '', cantidad: 1 }],
  });
  const [modalKardex, setModalKardex] = useState(null);
  const [movimientosKardex, setMovimientosKardex] = useState([]);
  const [cargandoKardex, setCargandoKardex] = useState(false);
  const [ubicacionKardex, setUbicacionKardex] = useState('todas');

  const mostrarToast = (type, title, message) => {
    setToast({ type, title, message });
    setTimeout(() => setToast(null), 4000);
  };

  const formatearError = (err, defaultMsg) => {
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail.length > 0) return detail[0]?.msg || defaultMsg;
    return defaultMsg;
  };

  const cargarProductos = useCallback(() => {
    setCargandoProductos(true);
    api
      .get('/inventario/productos')
      .then((res) => {
        setProductos(res.data || []);
        if ((res.data || []).length > 0) {
          const idDefecto = String(res.data[0].id);
          setFormStock((prev) => {
            if (!prev.items || prev.items.length === 0 || !prev.items[0].producto_id) {
              return { ...prev, items: [{ producto_id: idDefecto, cantidad: 1 }] };
            }
            return prev;
          });
        }
      })
      .catch(() => {})
      .finally(() => setCargandoProductos(false));
  }, []);

  const cargarVales = useCallback(async () => {
    setCargandoVales(true);
    try {
      const res = await api.get('/inventario/vales?limite=100');
      setVales(res.data || []);
    } catch (err) {
      console.error('Error al consultar vales de campo:', err);
    } finally {
      setCargandoVales(false);
    }
  }, []);

  const cargarTecnicos = useCallback(async () => {
    try {
      const res = await api.get('/inventario/tecnicos');
      setTecnicos(res.data || []);
    } catch (err) {
      console.error('Error al cargar lista de técnicos:', err);
    }
  }, []);

  const cargarStockTecnicos = useCallback(async () => {
    setCargandoStockTecnicos(true);
    try {
      const res = await api.get('/inventario/stock-tecnicos');
      setStockTecnicos(res.data || []);
    } catch (err) {
      console.error('Error al cargar stock de técnicos:', err);
    } finally {
      setCargandoStockTecnicos(false);
    }
  }, []);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      cargarProductos();
      cargarTecnicos();
      cargarVales();
      cargarStockTecnicos();
    });
    return () => {
      activo = false;
    };
  }, [cargarProductos, cargarTecnicos, cargarVales, cargarStockTecnicos]);

  useEffect(() => {
    const tabDestino = location.state?.tab;
    if (tabDestino !== 'vales' && tabDestino !== 'tecnicos') return;
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      if (tabDestino === 'vales') {
        setTabActiva('vales');
        cargarVales();
      } else if (tabDestino === 'tecnicos') {
        setTabActiva('tecnicos');
        cargarStockTecnicos();
      }
    });
    return () => {
      activo = false;
    };
  }, [location.state?.tab, cargarVales, cargarStockTecnicos]);

  // Registra un vale de salida de material para un técnico y lo manda a imprimir.
  const crearVale = async (e) => {
    e.preventDefault();
    if (!formNuevoVale.tecnico_id) {
      setErrorModal('Selecciona al técnico responsable.');
      return;
    }
    const detallesValidos = formNuevoVale.detalles.filter(
      (d) => d.producto_id && Number(d.cantidad_entregada) > 0
    );
    if (detallesValidos.length === 0) {
      setErrorModal('Agrega al menos un artículo con cantidad válida.');
      return;
    }

    setGuardando(true);
    setErrorModal('');
    try {
      const payload = {
        tecnico_id: parseInt(formNuevoVale.tecnico_id, 10),
        motivo: formNuevoVale.motivo.trim() || 'Salida de material para instalaciones',
        detalles: detallesValidos.map((d) => ({
          producto_id: parseInt(d.producto_id, 10),
          cantidad: parseFloat(d.cantidad_entregada),
        })),
      };
      const res = await api.post('/inventario/vales', payload);
      mostrarToast('success', 'Vale Registrado', `Vale ${res.data.folio} generado correctamente.`);
      setModalNuevoVale(false);
      setFormNuevoVale({
        tecnico_id: '',
        motivo: '',
        detalles: [{ producto_id: '', cantidad_entregada: 1 }],
      });
      cargarVales();
      cargarProductos();
      imprimirValeDirecto(res.data.id);
    } catch (err) {
      setErrorModal(formatearError(err, 'Error al registrar el vale de salida.'));
    } finally {
      setGuardando(false);
    }
  };

  const abrirModalLiquidar = (vale) => {
    setValeALiquidar(vale);
    setFormLiquidarVale({
      notas_liquidacion: '',
      detalles: (vale.detalles || []).map((d) => {
        const entregada = parseFloat(d.cantidad_entregada) || 0;
        const usadaRegistrada = parseFloat(d.cantidad_utilizada) || 0;
        const usadaInicial = Math.min(entregada, Math.max(0, usadaRegistrada));
        return {
          detalle_id: d.id,
          nombre_producto: d.nombre_producto,
          cantidad_entregada: entregada,
          cantidad_utilizada: usadaInicial,
          cantidad_devuelta: Math.max(0, entregada - usadaInicial),
        };
      }),
    });
    setErrorModal('');
    setModalLiquidarVale(true);
  };

  // Registra el material usado y devuelve a bodega el sobrante del vale.
  const liquidarVale = async (e) => {
    e.preventDefault();
    if (!valeALiquidar) return;

    for (const d of formLiquidarVale.detalles) {
      const u = Number(d.cantidad_utilizada) || 0;
      const dev = Number(d.cantidad_devuelta) || 0;
      const total = u + dev;
      if (total > Number(d.cantidad_entregada)) {
        setErrorModal(
          `La suma de utilizado (${u}) y devuelto (${dev}) excede lo entregado (${d.cantidad_entregada}) para "${d.nombre_producto}".`
        );
        return;
      }
    }

    setGuardando(true);
    setErrorModal('');
    try {
      const payload = {
        notas_liquidacion: formLiquidarVale.notas_liquidacion.trim() || 'Liquidación en ventanilla',
        detalles: formLiquidarVale.detalles.map((d) => ({
          detalle_id: d.detalle_id,
          cantidad_utilizada: parseFloat(d.cantidad_utilizada) || 0,
          cantidad_devuelta: parseFloat(d.cantidad_devuelta) || 0,
        })),
      };
      const res = await api.post(`/inventario/vales/${valeALiquidar.id}/liquidar`, payload);
      mostrarToast('success', 'Vale Liquidado', `Vale ${res.data.folio} liquidado y stock devuelto reingresado.`);
      setModalLiquidarVale(false);
      setValeALiquidar(null);
      cargarVales();
      cargarProductos();
    } catch (err) {
      setErrorModal(formatearError(err, 'Error al liquidar el vale de salida.'));
    } finally {
      setGuardando(false);
    }
  };

  const imprimirValeDirecto = (valeId) => imprimirValeMaterial(valeId);

  const abrirModalTraspasoTecnico = (tecnicoIdInicial = '') => {
    setErrorModal('');
    const prodConStock = productos.find((p) => parseFloat(p.stock_actual || 0) > 0);
    setFormTraspasoTecnico({
      tecnico_id: tecnicoIdInicial
        ? String(tecnicoIdInicial)
        : tecnicos[0]?.id
          ? String(tecnicos[0].id)
          : '',
      motivo: '',
      detalles: [
        {
          producto_id: prodConStock?.id ? String(prodConStock.id) : '',
          cantidad: 1,
        },
      ],
    });
    setModalTraspasoTecnico(true);
  };

  const traspasarTecnico = async (e) => {
    e.preventDefault();
    if (!formTraspasoTecnico.tecnico_id) {
      setErrorModal('Selecciona el técnico que recibirá el material.');
      return;
    }
    const detallesValidos = formTraspasoTecnico.detalles.filter(
      (d) => d.producto_id && Number(d.cantidad) > 0
    );
    if (detallesValidos.length === 0) {
      setErrorModal('Agrega al menos un artículo con cantidad válida.');
      return;
    }

    setGuardando(true);
    setErrorModal('');
    try {
      await api.post('/inventario/stock-tecnicos/traspasar', {
        tecnico_id: parseInt(formTraspasoTecnico.tecnico_id, 10),
        motivo: formTraspasoTecnico.motivo.trim() || null,
        detalles: detallesValidos.map((d) => ({
          producto_id: parseInt(d.producto_id, 10),
          cantidad: parseFloat(d.cantidad),
        })),
      });
      mostrarToast(
        'success',
        'Stock asignado',
        'Material traspasado de bodega a la camioneta del técnico.'
      );
      setModalTraspasoTecnico(false);
      cargarStockTecnicos();
      cargarProductos();
    } catch (err) {
      setErrorModal(formatearError(err, 'Error al traspasar material al técnico.'));
    } finally {
      setGuardando(false);
    }
  };

  const abrirModalDevolverTecnico = (tecnicoId, items) => {
    const tec = tecnicos.find((t) => String(t.id) === String(tecnicoId));
    setErrorModal('');
    setFormDevolucionTecnico({
      tecnico_id: String(tecnicoId),
      nombre_tecnico:
        tec?.nombre_completo ||
        items[0]?.nombre_tecnico ||
        `Técnico #${tecnicoId}`,
      motivo: '',
      detalles: (items || []).map((item) => ({
        producto_id: item.producto_id,
        nombre_producto: item.nombre_producto,
        unidad_medida: item.unidad_medida || 'pieza',
        cantidad_actual: parseFloat(item.cantidad) || 0,
        cantidad_devolver: parseFloat(item.cantidad) || 0,
      })),
    });
    setModalDevolucionTecnico(true);
  };

  const devolverTecnico = async (e) => {
    e.preventDefault();
    const detallesValidos = formDevolucionTecnico.detalles.filter(
      (d) => Number(d.cantidad_devolver) > 0
    );
    if (detallesValidos.length === 0) {
      setErrorModal('Indica al menos un artículo con cantidad mayor a cero para devolver.');
      return;
    }
    for (const d of detallesValidos) {
      if (Number(d.cantidad_devolver) > Number(d.cantidad_actual)) {
        setErrorModal(
          `No puedes devolver más de ${d.cantidad_actual} para "${d.nombre_producto}".`
        );
        return;
      }
    }

    setGuardando(true);
    setErrorModal('');
    try {
      await api.post('/inventario/stock-tecnicos/devolver', {
        tecnico_id: parseInt(formDevolucionTecnico.tecnico_id, 10),
        motivo: formDevolucionTecnico.motivo.trim() || null,
        detalles: detallesValidos.map((d) => ({
          producto_id: parseInt(d.producto_id, 10),
          cantidad: parseFloat(d.cantidad_devolver),
        })),
      });
      mostrarToast(
        'success',
        'Material reingresado',
        'Los equipos devueltos reingresaron a la bodega.'
      );
      setModalDevolucionTecnico(false);
      cargarStockTecnicos();
      cargarProductos();
    } catch (err) {
      setErrorModal(formatearError(err, 'Error al devolver material a bodega.'));
    } finally {
      setGuardando(false);
    }
  };

  const abrirModalKardex = async (producto, ubicacionFiltro = 'todas') => {
    setModalKardex(producto);
    setUbicacionKardex(ubicacionFiltro);
    setCargandoKardex(true);
    try {
      const qs = ubicacionFiltro !== 'todas' ? `?ubicacion=${ubicacionFiltro}&limite=100` : '?limite=100';
      const res = await api.get(`/inventario/kardex/${producto.id}${qs}`);
      setMovimientosKardex(res.data || []);
    } catch {
      setMovimientosKardex([]);
    } finally {
      setCargandoKardex(false);
    }
  };

  const abrirModalNuevo = () => {
    setErrorModal('');
    setFormProducto(PRODUCTO_INICIAL);
    setModalProductoAbierto(true);
  };

  const abrirModalEditar = (p) => {
    setErrorModal('');
    const pGeneral = p.precios?.find((pr) => pr.tipo_precio_id === 1)?.precio || '';
    const pNuevo = p.precios?.find((pr) => pr.tipo_precio_id === 2)?.precio || '';
    const pFrecuente = p.precios?.find((pr) => pr.tipo_precio_id === 3)?.precio || '';

    setFormProducto({
      id: p.id,
      nombre: p.nombre || '',
      codigo_barras: p.codigo_barras || '',
      marca: p.marca || '',
      modelo: p.modelo || '',
      descripcion: p.descripcion || '',
      categoria: p.categoria || 'antena',
      unidad_medida: p.unidad_medida || 'pieza',
      es_serializable: Boolean(p.es_serializable),
      stock_minimo: 0,
      precio_costo: p.precio_costo || '',
      precio_general: pGeneral,
      precio_nuevo: pNuevo,
      precio_frecuente: pFrecuente,
      stock_inicial: 0,
    });
    setModalProductoAbierto(true);
  };

  const eliminarProducto = async () => {
    if (!productoAEliminar) return;
    setGuardando(true);
    try {
      await api.delete(`/inventario/productos/${productoAEliminar.id}`);
      mostrarToast('success', 'Producto Eliminado', `El producto "${productoAEliminar.nombre}" fue eliminado.`);
      setProductoAEliminar(null);
      cargarProductos();
    } catch (err) {
      mostrarToast('error', 'Error', formatearError(err, 'No se pudo eliminar el producto.'));
    } finally {
      setGuardando(false);
    }
  };

  const crearProducto = async (e) => {
    e.preventDefault();
    setGuardando(true);
    setErrorModal('');

    const payload = {
      nombre: formProducto.nombre.trim(),
      codigo_barras: formProducto.codigo_barras.trim() || null,
      marca: formProducto.marca.trim() || null,
      modelo: formProducto.modelo.trim() || null,
      descripcion: formProducto.descripcion.trim() || null,
      categoria: formProducto.categoria,
      unidad_medida: formProducto.unidad_medida,
      es_serializable: Boolean(formProducto.es_serializable),
      stock_minimo: 0,
      precio_costo: parseFloat(formProducto.precio_costo) || 0,
      stock_inicial: parseFloat(formProducto.stock_inicial) || 0,
      precios: [
        { tipo_precio_id: 1, precio: parseFloat(formProducto.precio_general) || 0 },
        { tipo_precio_id: 2, precio: parseFloat(formProducto.precio_nuevo) || 0 },
        { tipo_precio_id: 3, precio: parseFloat(formProducto.precio_frecuente) || 0 },
      ],
    };

    try {
      if (formProducto.id) {
        await api.patch(`/inventario/productos/${formProducto.id}`, payload);
        mostrarToast('success', 'Producto Actualizado', `"${payload.nombre}" fue actualizado.`);
      } else {
        await api.post('/inventario/productos', payload);
        mostrarToast('success', 'Producto Registrado', `"${payload.nombre}" fue registrado.`);
      }
      setModalProductoAbierto(false);
      cargarProductos();
    } catch (err) {
      setErrorModal(formatearError(err, 'Error al guardar el producto.'));
    } finally {
      setGuardando(false);
    }
  };

  const abrirModalStock = () => {
    setErrorModal('');
    const idDefecto = productos.length > 0 ? String(productos[0].id) : '';
    setFormStock({
      tipo: 'entrada',
      motivo: 'Compra de lote',
      items: [{ producto_id: idDefecto, cantidad: 1 }],
    });
    setModalStockAbierto(true);
  };

  const agregarFilaItemStock = () => {
    const idDefecto = productos.length > 0 ? String(productos[0].id) : '';
    setFormStock((prev) => ({
      ...prev,
      items: [...prev.items, { producto_id: idDefecto, cantidad: 1 }],
    }));
  };

  const eliminarFilaItemStock = (index) => {
    setFormStock((prev) => ({
      ...prev,
      items: prev.items.filter((_, i) => i !== index),
    }));
  };

  const cambiarItemStock = (index, field, value) => {
    setFormStock((prev) => {
      const nuevosItems = [...prev.items];
      nuevosItems[index] = { ...nuevosItems[index], [field]: value };
      return { ...prev, items: nuevosItems };
    });
  };

  const entradaStock = async (e) => {
    e.preventDefault();
    setGuardando(true);
    setErrorModal('');

    if (!formStock.items || formStock.items.length === 0) {
      setErrorModal('Selecciona al menos un producto.');
      setGuardando(false);
      return;
    }

    try {
      for (const item of formStock.items) {
        const payload = {
          producto_id: parseInt(item.producto_id),
          tipo: formStock.tipo,
          cantidad: parseFloat(item.cantidad),
          motivo: formStock.motivo.trim() || 'Ingreso a almacén',
        };
        await api.post('/inventario/movimientos', payload);
      }

      mostrarToast('success', 'Entrada Registrada', 'Entrada de mercancía registrada correctamente.');
      setModalStockAbierto(false);
      cargarProductos();
    } catch (err) {
      setErrorModal(formatearError(err, 'Error al registrar la entrada.'));
    } finally {
      setGuardando(false);
    }
  };

  const filtrados = productos.filter((p) => {
    const coincideTexto =
      p.nombre.toLowerCase().includes(buscar.toLowerCase()) ||
      (p.codigo_barras && p.codigo_barras.toLowerCase().includes(buscar.toLowerCase())) ||
      (p.marca && p.marca.toLowerCase().includes(buscar.toLowerCase())) ||
      (p.modelo && p.modelo.toLowerCase().includes(buscar.toLowerCase()));

    const coincideCat = categoriaSel === 'todas' || p.categoria === categoriaSel;
    const coincideBajos = !filtroBajos || parseFloat(p.stock_actual || 0) <= 3;

    return coincideTexto && coincideCat && coincideBajos;
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inventario"
        icon={Package}
        actions={
          tabActiva === 'catalogo' ? (
            <>
              <ActionButton variant="secondary" icon={ArrowDownRight} onClick={abrirModalStock}>
                Entrada de stock
              </ActionButton>
              <ActionButton variant="primary" icon={Plus} onClick={abrirModalNuevo}>
                Nuevo producto
              </ActionButton>
            </>
          ) : tabActiva === 'tecnicos' ? (
            <>
              <ActionButton
                variant="secondary"
                icon={RefreshCw}
                onClick={cargarStockTecnicos}
                disabled={cargandoStockTecnicos}
              >
                Actualizar
              </ActionButton>
              <ActionButton
                variant="primary"
                icon={Plus}
                onClick={() => abrirModalTraspasoTecnico('')}
              >
                Cargar material a técnico
              </ActionButton>
            </>
          ) : (
            <>
              <ActionButton
                variant="secondary"
                icon={RefreshCw}
                onClick={cargarVales}
                disabled={cargandoVales}
              >
                Actualizar
              </ActionButton>
              <ActionButton
                variant="primary"
                icon={Plus}
                onClick={() => {
                  setErrorModal('');
                  setFormNuevoVale({
                    tecnico_id: tecnicos[0]?.id ? String(tecnicos[0].id) : '',
                    motivo: '',
                    detalles: [{ producto_id: productos[0]?.id ? String(productos[0].id) : '', cantidad_entregada: 1 }],
                  });
                  setModalNuevoVale(true);
                }}
              >
                Nuevo vale de salida
              </ActionButton>
            </>
          )
        }
      />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={(id) => {
          setTabActiva(id);
          if (id === 'vales') cargarVales();
          if (id === 'tecnicos') cargarStockTecnicos();
        }}
        tabs={[
          { id: 'catalogo', label: 'Catálogo de Bodega', icon: Package },
          { id: 'tecnicos', label: 'Stock de Técnicos', icon: Users },
          { id: 'vales', label: 'Vales de Salida', icon: Truck },
        ]}
      />

      {tabActiva === 'catalogo' && (
        <>
          {filtroBajos && (
            <div className="flex items-center justify-between p-2.5 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-red-600 shrink-0" />
                <span>Mostrando productos con 3 o menos unidades.</span>
              </div>
              <button
                type="button"
                onClick={() => setFiltroBajos(false)}
                className="text-red-700 hover:text-red-900 font-semibold underline cursor-pointer"
              >
                Quitar filtro
              </button>
            </div>
          )}

          <DataTableContainer
            title="Productos"
            count={filtrados.length}
            search={buscar}
            onSearchChange={setBuscar}
            searchPlaceholder="Buscar por nombre o modelo..."
            loading={cargandoProductos}
            skeleton={
              <div role="status" aria-label="Cargando inventario" className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-ink-200 bg-ink-50">
                      <Th>Nombre</Th>
                      <Th>Modelo</Th>
                      <Th>Categoría</Th>
                      <Th>Costo</Th>
                      <Th>Existencia</Th>
                      <Th>Estado</Th>
                      <Th align="right">Acciones</Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100">
                    <SkeletonTableRows
                      rows={7}
                      columns={[
                        { type: 'text', width: 'w-44', tdClass: 'px-5 py-3' },
                        { type: 'mono', tdClass: 'px-5 py-3' },
                        { type: 'text', width: 'w-20', tdClass: 'px-5 py-3' },
                        { type: 'mono-sm', tdClass: 'px-5 py-3' },
                        { type: 'mono-sm', tdClass: 'px-5 py-3' },
                        { type: 'badge', tdClass: 'px-5 py-3' },
                        { type: 'actions-2', align: 'right', tdClass: 'px-5 py-3' },
                      ]}
                    />
                  </tbody>
                </table>
              </div>
            }
            actions={
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setEscanerBusquedaAbierto(true)}
                  className="btn btn-secondary p-1.5"
                  title="Escanear código de barras"
                  aria-label="Escanear código de barras"
                >
                  <ScanBarcode className="w-4 h-4 text-ink-600" />
                </button>
                <select
                  value={categoriaSel}
                  onChange={(e) => setCategoriaSel(e.target.value)}
                  className="input py-1 px-2.5 text-xs w-auto cursor-pointer"
                >
                  <option value="todas">Todas las categorías</option>
                  {CATEGORIAS.map((cat) => (
                    <option key={cat.valor} value={cat.valor}>
                      {cat.etiqueta}
                    </option>
                  ))}
                </select>
              </div>
            }
            empty={
              <EmptyState
                icon={Package}
                title="Sin productos"
                description="No hay artículos para mostrar."
              />
            }
          >
            {/* Vista móvil para escaneo y consulta rápida en bodega */}
            <div className="md:hidden divide-y divide-ink-100">
              {filtrados.map((p) => {
                const esBajoStock = parseFloat(p.stock_actual || 0) <= 3;
                return (
                  <div key={p.id} className="p-4 space-y-2.5 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-semibold text-sm text-ink-900 truncate">{p.nombre}</p>
                        <p className="text-[11px] text-ink-500 mt-0.5 truncate">
                          <span className="font-mono text-ink-700">{p.modelo || 'Sin modelo'}</span>
                          {' · '}
                          <span className="capitalize">{p.categoria}</span>
                        </p>
                      </div>
                      <Badge tone={esBajoStock ? 'bad' : 'ok'}>
                        {esBajoStock ? 'Bajo stock' : 'Normal'}
                      </Badge>
                    </div>

                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="text-ink-500">
                        Costo:{' '}
                        <strong className="font-mono text-ink-900 tabular">
                          ${parseFloat(p.precio_costo || 0).toFixed(2)}
                        </strong>
                      </span>
                      <span className="font-mono tabular font-bold text-xs">
                        <span className={esBajoStock ? 'text-red-600' : 'text-ink-900'}>
                          {p.stock_actual}
                        </span>{' '}
                        <span className="text-[11px] font-normal text-ink-500">{p.unidad_medida}</span>
                      </span>
                    </div>

                    <div className="flex items-center justify-end gap-2 pt-2 border-t border-ink-100">
                      <button
                        type="button"
                        onClick={() => abrirModalKardex(p, 'todas')}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-ink-200 bg-white text-ink-700 hover:bg-ink-50 font-medium cursor-pointer"
                        title="Ver movimientos"
                      >
                        <Clock className="w-3.5 h-3.5 text-ink-500" />
                        <span>Movimientos</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => abrirModalEditar(p)}
                        className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:text-brand-600 cursor-pointer"
                        title="Editar"
                      >
                        <Edit className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setProductoAEliminar(p)}
                        className="grid h-8 w-8 place-items-center rounded-lg border border-red-200 bg-white text-red-600 hover:bg-red-50 cursor-pointer"
                        title="Eliminar"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50">
                  <Th>Nombre</Th>
                  <Th>Modelo</Th>
                  <Th>Categoría</Th>
                  <Th>Costo</Th>
                  <Th>Existencia</Th>
                  <Th>Estado</Th>
                  <Th align="right">Acciones</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {filtrados.map((p) => {
                  const esBajoStock = parseFloat(p.stock_actual || 0) <= 3;
                  return (
                    <tr key={p.id} className="hover:bg-ink-50/70">
                      <td className="px-5 py-3 font-semibold text-ink-900">{p.nombre}</td>
                      <td className="px-5 py-3 font-mono text-xs text-ink-700">{p.modelo || '—'}</td>
                      <td className="px-5 py-3">
                        <span className="text-ink-700 capitalize text-xs font-medium">
                          {p.categoria}
                        </span>
                      </td>
                      <td className="px-5 py-3 font-mono tabular">${parseFloat(p.precio_costo || 0).toFixed(2)}</td>
                      <td className="px-5 py-3 font-mono tabular font-bold">
                        <span className={esBajoStock ? 'text-red-600' : 'text-ink-800'}>
                          {p.stock_actual}
                        </span>{' '}
                        <span className="text-[11px] font-normal text-ink-500">{p.unidad_medida}</span>
                      </td>
                      <td className="px-5 py-3">
                        <Badge tone={esBajoStock ? 'bad' : 'ok'}>
                          {esBajoStock ? 'Bajo stock' : 'Normal'}
                        </Badge>
                      </td>
                      <td className="px-5 py-3 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            onClick={() => abrirModalKardex(p, 'todas')}
                            className="p-1 text-ink-500 hover:text-brand-600 rounded cursor-pointer"
                            title="Ver movimientos (Kardex)"
                          >
                            <Clock className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => abrirModalEditar(p)}
                            className="p-1 text-ink-500 hover:text-brand-600 rounded cursor-pointer"
                            title="Editar"
                          >
                            <Edit className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => setProductoAEliminar(p)}
                            className="p-1 text-ink-500 hover:text-red-600 rounded cursor-pointer"
                            title="Eliminar"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            </div>
          </DataTableContainer>
        </>
      )}

      {tabActiva === 'tecnicos' && (
        <TabStockTecnicos
          stockTecnicos={stockTecnicos}
          tecnicos={tecnicos}
          cargando={cargandoStockTecnicos}
          buscar={buscarStockTecnicos}
          onBuscarChange={setBuscarStockTecnicos}
          filtroTecnico={filtroTecnicoStock}
          onFiltroTecnicoChange={setFiltroTecnicoStock}
          onCargarMaterial={abrirModalTraspasoTecnico}
          onDevolverMaterial={abrirModalDevolverTecnico}
        />
      )}

      {tabActiva === 'vales' && (
        <TabValesSalida
          vales={vales}
          cargando={cargandoVales}
          buscar={buscarVales}
          onBuscarChange={setBuscarVales}
          filtroEstado={filtroEstadoVale}
          onFiltroEstadoChange={setFiltroEstadoVale}
          onImprimirVale={imprimirValeDirecto}
          onLiquidarVale={abrirModalLiquidar}
        />
      )}

      <ModalProducto
        open={modalProductoAbierto}
        onClose={() => setModalProductoAbierto(false)}
        formProducto={formProducto}
        setFormProducto={setFormProducto}
        categorias={CATEGORIAS}
        guardando={guardando}
        errorModal={errorModal}
        onSubmit={crearProducto}
      />

      <EscanerCodigoBarras
        open={escanerBusquedaAbierto}
        onClose={() => setEscanerBusquedaAbierto(false)}
        titulo="Buscar producto por código"
        onDetectado={(codigo) => {
          const encontrado = productos.find(
            (p) => (p.codigo_barras || '').trim().toLowerCase() === codigo.toLowerCase()
          );
          if (encontrado) {
            setBuscar(codigo);
            mostrarToast('success', 'Producto encontrado', `${encontrado.nombre} (${codigo})`);
          } else {
            setErrorModal('');
            setFormProducto({ ...PRODUCTO_INICIAL, codigo_barras: codigo });
            setModalProductoAbierto(true);
            mostrarToast(
              'info',
              'Código no registrado',
              `Se abrió el formulario para registrar el código ${codigo}.`
            );
          }
        }}
      />

      <ModalEntradaStock
        open={modalStockAbierto}
        onClose={() => setModalStockAbierto(false)}
        formStock={formStock}
        setFormStock={setFormStock}
        productos={productos}
        guardando={guardando}
        errorModal={errorModal}
        onAgregarFila={agregarFilaItemStock}
        onEliminarFila={eliminarFilaItemStock}
        onCambiarItem={cambiarItemStock}
        onSubmit={entradaStock}
      />

      <ModalEliminarProducto
        producto={productoAEliminar}
        onClose={() => setProductoAEliminar(null)}
        guardando={guardando}
        onConfirmar={eliminarProducto}
      />

      <ModalNuevoVale
        open={modalNuevoVale}
        onClose={() => setModalNuevoVale(false)}
        formNuevoVale={formNuevoVale}
        setFormNuevoVale={setFormNuevoVale}
        tecnicos={tecnicos}
        productos={productos}
        guardando={guardando}
        errorModal={errorModal}
        onSubmit={crearVale}
      />

      <ModalLiquidarVale
        open={modalLiquidarVale}
        vale={valeALiquidar}
        onClose={() => setModalLiquidarVale(false)}
        formLiquidarVale={formLiquidarVale}
        setFormLiquidarVale={setFormLiquidarVale}
        guardando={guardando}
        errorModal={errorModal}
        onSubmit={liquidarVale}
      />

      <ModalTraspasoTecnico
        open={modalTraspasoTecnico}
        onClose={() => setModalTraspasoTecnico(false)}
        formTraspaso={formTraspasoTecnico}
        setFormTraspaso={setFormTraspasoTecnico}
        tecnicos={tecnicos}
        productos={productos}
        guardando={guardando}
        errorModal={errorModal}
        onSubmit={traspasarTecnico}
      />

      <ModalDevolucionTecnico
        open={modalDevolucionTecnico}
        onClose={() => setModalDevolucionTecnico(false)}
        formDevolucion={formDevolucionTecnico}
        setFormDevolucion={setFormDevolucionTecnico}
        guardando={guardando}
        errorModal={errorModal}
        onSubmit={devolverTecnico}
      />

      {modalKardex && (
        <Modal
          open={true}
          onClose={() => setModalKardex(null)}
          title={`Movimientos · ${modalKardex.nombre}`}
          size="lg"
          icon={Clock}
        >
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <FilterPills
                value={ubicacionKardex}
                onChange={(val) => abrirModalKardex(modalKardex, val)}
                options={[
                  { id: 'todas', label: 'Todas' },
                  { id: 'bodega', label: 'Bodega' },
                  { id: 'camioneta', label: 'Camioneta' },
                  { id: 'vale_campo', label: 'Vales' },
                ]}
              />
              <span className="text-ink-500 font-mono tabular">
                Bodega actual: <strong className="text-ink-900">{modalKardex.stock_actual}</strong>{' '}
                {modalKardex.unidad_medida}
              </span>
            </div>

            {cargandoKardex ? (
              <div className="py-8 text-center text-ink-500">Cargando movimientos…</div>
            ) : movimientosKardex.length === 0 ? (
              <div className="py-8 text-center text-ink-500">
                Sin movimientos registrados en esta ubicación.
              </div>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-ink-200 max-h-[380px]">
                <table className="w-full text-left text-xs tabular">
                  <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500 sticky top-0">
                    <tr>
                      <th className="px-3 py-2">Fecha</th>
                      <th className="px-3 py-2">Ubicación</th>
                      <th className="px-3 py-2">Tipo</th>
                      <th className="px-3 py-2 text-right">Cant.</th>
                      <th className="px-3 py-2 text-right">Saldo</th>
                      <th className="px-3 py-2">Motivo</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100 bg-white">
                    {movimientosKardex.map((m) => {
                      const esEntrada = ['entrada', 'devolucion', 'ajuste_entrada'].includes(m.tipo);
                      const fechaFmt = m.fecha
                        ? new Date(m.fecha).toLocaleString('es-MX', {
                            year: '2-digit',
                            month: '2-digit',
                            day: '2-digit',
                            hour: '2-digit',
                            minute: '2-digit',
                          })
                        : '—';
                      return (
                        <tr key={m.id} className="hover:bg-ink-50/70">
                          <td className="px-3 py-2 font-mono text-ink-600 whitespace-nowrap">
                            {fechaFmt}
                          </td>
                          <td className="px-3 py-2 text-ink-700 capitalize">
                            {String(m.ubicacion || 'bodega').replace('_', ' ')}
                          </td>
                          <td className="px-3 py-2 capitalize text-ink-800">
                            {String(m.tipo || '').replace('_', ' ')}
                          </td>
                          <td
                            className={`px-3 py-2 text-right font-mono font-semibold ${
                              esEntrada ? 'text-emerald-700' : 'text-red-700'
                            }`}
                          >
                            {esEntrada ? '+' : '-'}
                            {m.cantidad}
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-ink-700 whitespace-nowrap">
                            {m.stock_despues !== null && m.stock_despues !== undefined
                              ? `${m.stock_antes ?? 0} → ${m.stock_despues}`
                              : '—'}
                          </td>
                          <td className="px-3 py-2 text-ink-600 max-w-xs truncate" title={m.motivo || ''}>
                            {m.motivo || '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </Modal>
      )}

      {toast && (
        <ToastNotification
          type={toast.type}
          title={toast.title}
          message={toast.message}
          onClose={() => setToast(null)}
        />
      )}
    </div>
  );
}
