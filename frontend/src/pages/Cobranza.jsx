// Cobro de mensualidades, promesas de pago, recibo por WhatsApp e historial.
import React, { useState, useEffect, useMemo } from 'react';
import { useLocation } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  CreditCard,
  Search,
  Printer,
  CheckCircle2,
  User,
  Loader2,
  X,
  XCircle,
  ExternalLink,
  History,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  Receipt,
  MessageCircle,
} from 'lucide-react';
import {
  PageHeader,
  PageTabs,
  FilterPills,
  FilterChips,
  SemaforoBadge,
  ClasificacionBadge,
  EmptyState,
  ToastNotification,
  Badge,
  ConfirmModal,
  Skeleton,
  SkeletonTableRows,
} from '../components/ui';
import PanelCorteDiario from '../components/caja/PanelCorteDiario';
import { formatearFecha, formatearFechaHora } from '../utils/fechas';
import { imprimirReciboPago } from '../utils/impresion';
import { alertaMensaje } from '../utils/alerta';

// Permite cobrar mensualidades, otorgar promesas de pago, consultar historial y corte.
export default function Cobranza() {
  const { user } = useAuth();
  const esAdmin = user?.rol_id === 1;
  const location = useLocation();
  const [tabActiva, setTabActiva] = useState('cobranza');
  const [clientesCobranza, setClientesCobranza] = useState([]);
  const [buscandoClientes, setBuscandoClientes] = useState(true);
  const [indiceSugerido, setIndiceSugerido] = useState(-1);
  const [buscar, setBuscar] = useState('');
  const [filtroSemaforo, setFiltroSemaforo] = useState('todos');
  const [clienteSeleccionado, setClienteSeleccionado] = useState(null);
  const [monto, setMonto] = useState('350.00');
  const [metodo, setMetodo] = useState('efectivo');
  const [montoRecibido, setMontoRecibido] = useState('');
  const [mesesCobrar, setMesesCobrar] = useState(1);
  const [notas, setNotas] = useState('Cobro de mensualidad en ventanilla');
  const [cargando, setCargando] = useState(false);
  const [ultimoPago, setUltimoPago] = useState(null);
  const [imprimiendoRecibo, setImprimiendoRecibo] = useState(false);
  const [error, setError] = useState('');
  const [otorgandoPromesa, setOtorgandoPromesa] = useState(false);
  const [mensajePromesa, setMensajePromesa] = useState('');
  const [diasACobrar, setDiasACobrar] = useState(7);
  const [historialCliente, setHistorialCliente] = useState([]);
  const [cargandoHistorialCliente, setCargandoHistorialCliente] = useState(false);
  const [historialPagos, setHistorialPagos] = useState([]);
  const [cargandoHistorial, setCargandoHistorial] = useState(false);
  const [buscarHistorial, setBuscarHistorial] = useState('');
  const [paginaHistorial, setPaginaHistorial] = useState(1);
  const [pagoACancelar, setPagoACancelar] = useState(null);
  const [cancelandoPago, setCancelandoPago] = useState(false);

  const recargarClientesCobranza = async (query = buscar) => {
    setBuscandoClientes(true);
    try {
      const params = { limite: 30, solo_internet: true };
      const term = query.trim();
      if (term) params.buscar = term;
      const res = await api.get('/clientes', { params });
      setClientesCobranza(res.data || []);
      setIndiceSugerido(-1);
      return res.data || [];
    } catch (err) {
      console.error('Error al consultar clientes:', err);
      return [];
    } finally {
      setBuscandoClientes(false);
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) setBuscandoClientes(true);
    });
    const timer = setTimeout(async () => {
      try {
        const params = { limite: 30, solo_internet: true };
        const term = buscar.trim();
        if (term) params.buscar = term;
        const res = await api.get('/clientes', { params });
        if (activo) {
          setClientesCobranza(res.data || []);
          setIndiceSugerido(-1);
        }
      } catch (err) {
        console.error('Error al consultar clientes:', err);
      } finally {
        if (activo) setBuscandoClientes(false);
      }
    }, 250);

    return () => {
      activo = false;
      clearTimeout(timer);
    };
  }, [buscar]);

  const cargarHistorial = async () => {
    setCargandoHistorial(true);
    try {
      const resPagos = await api.get('/pagos?limite=150');
      setHistorialPagos(resPagos.data || []);
    } catch (err) {
      console.error('Error al cargar historial de pagos:', err);
    } finally {
      setCargandoHistorial(false);
    }
  };

  const cargarHistorialCliente = (clienteId) => {
    if (!clienteId) return;
    setCargandoHistorialCliente(true);
    api
      .get('/pagos', { params: { cliente_id: clienteId, limite: 5 } })
      .then((res) => setHistorialCliente(res.data || []))
      .catch(() => setHistorialCliente([]))
      .finally(() => setCargandoHistorialCliente(false));
  };

  // Selecciona un cliente y calcula el monto sugerido según su plan o modalidad.
  const seleccionar = (c) => {
    setClienteSeleccionado(c);
    setMesesCobrar(1);
    setMontoRecibido('');
    const precioBase = Number(c.precio_contratado) || 350;
    if (c.modalidad_cobro === 'diario') {
      let diasIniciales = 7;
      if (c.fecha_instalacion && c.fecha_vencimiento) {
        const diff = Math.round(
          (new Date(`${c.fecha_vencimiento}T12:00:00`) -
            new Date(`${c.fecha_instalacion}T12:00:00`)) /
            86400000
        );
        if (diff >= 1) diasIniciales = diff;
      }
      setDiasACobrar(diasIniciales);
      setMonto(((precioBase / 30) * diasIniciales).toFixed(2));
      setNotas(`Cobro por ${diasIniciales} día(s) de servicio`);
    } else {
      setMonto(precioBase.toFixed(2));
      setNotas('Cobro de mensualidad en ventanilla');
    }
    setError('');
    setUltimoPago(null);
    setMensajePromesa('');
    cargarHistorialCliente(c.id);
  };

  const cambiarMeses = (cant) => {
    setMesesCobrar(cant);
    if (!clienteSeleccionado) return;
    const precioBase = Number(clienteSeleccionado.precio_contratado) || 350;
    const totalMeses = (precioBase * cant).toFixed(2);
    setMonto(totalMeses);
    setNotas(cant > 1 ? `Cobro de ${cant} meses de servicio` : 'Cobro de mensualidad en ventanilla');
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarHistorial();
    });

    if (location.state?.clienteId) {
      api.get(`/clientes/${location.state.clienteId}`).then((res) => {
        if (activo && res.data) seleccionar(res.data);
      }).catch(() => {});
    }
    return () => {
      activo = false;
    };
  }, [location]);

  useEffect(() => {
    if (tabActiva !== 'historial') return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarHistorial();
    });
    return () => {
      activo = false;
    };
  }, [tabActiva]);

  const clientesFiltrados = useMemo(() => {
    if (filtroSemaforo === 'todos') return clientesCobranza;
    if (filtroSemaforo === 'verde') return clientesCobranza.filter((c) => c.semaforo === 'verde');
    if (filtroSemaforo === 'ambar') return clientesCobranza.filter((c) => c.semaforo === 'ambar');
    if (filtroSemaforo === 'rojo') {
      return clientesCobranza.filter((c) => c.semaforo === 'rojo' || c.estado === 'suspendido');
    }
    return clientesCobranza;
  }, [clientesCobranza, filtroSemaforo]);

  const alTeclaBuscar = (e) => {
    if (clientesFiltrados.length === 0) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setIndiceSugerido((prev) => (prev < clientesFiltrados.length - 1 ? prev + 1 : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setIndiceSugerido((prev) => (prev > 0 ? prev - 1 : clientesFiltrados.length - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (indiceSugerido >= 0 && indiceSugerido < clientesFiltrados.length) {
        seleccionar(clientesFiltrados[indiceSugerido]);
      } else if (clientesFiltrados.length === 1) {
        seleccionar(clientesFiltrados[0]);
      }
    } else if (e.key === 'Escape') {
      setBuscar('');
      setIndiceSugerido(-1);
    }
  };

  // Registra una prórroga temporal de pago y reactiva el servicio si aplica.
  const otorgarPromesa = async (horas = 24) => {
    if (otorgandoPromesa || !clienteSeleccionado) return;
    setOtorgandoPromesa(true);
    setError('');
    setMensajePromesa('');

    try {
      const res = await api.post('/promesas-pago', {
        cliente_id: clienteSeleccionado.id,
        horas_prorroga: horas,
        notas: `Promesa de ${horas}h concedida desde ventanilla de cobranza`,
      });
      setMensajePromesa(`${res.data.mensaje} Vence el ${res.data.fecha_limite_txt}`);
      const listaAct = await recargarClientesCobranza();
      const actualizado = listaAct.find((c) => c.id === clienteSeleccionado.id);
      if (actualizado) setClienteSeleccionado(actualizado);
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al otorgar la promesa de pago.');
    } finally {
      setOtorgandoPromesa(false);
    }
  };

  // Registra el pago del cliente y actualiza su estado y lista reciente.
  const cobrar = async (e) => {
    e.preventDefault();
    if (cargando || !clienteSeleccionado) return;
    setCargando(true);
    setError('');

    try {
      const res = await api.post('/pagos', {
        cliente_id: clienteSeleccionado.id,
        monto: parseFloat(monto),
        metodo_pago: metodo,
        notas: notas,
        meses: clienteSeleccionado.modalidad_cobro === 'diario' ? 1 : mesesCobrar,
      });

      setUltimoPago(res.data);
      setCargando(false);

      const clienteIdCobrado = clienteSeleccionado.id;
      cargarHistorialCliente(clienteIdCobrado);
      recargarClientesCobranza()
        .then((listaAct) => {
          const actualizado = (listaAct || []).find((c) => c.id === clienteIdCobrado);
          if (actualizado) setClienteSeleccionado(actualizado);
        })
        .catch(() => {});
    } catch (err) {
      const esTimeout = err.code === 'ECONNABORTED';
      setError(
        esTimeout
          ? 'La conexión tardó demasiado en responder. Verifica en el historial si el pago se registró.'
          : err.response?.data?.detail || 'Error al procesar la transacción.'
      );
      setCargando(false);
    }
  };

  const imprimirReciboDirecto = async (pagoId, copias = 1) => {
    setImprimiendoRecibo(true);
    try {
      const ok = await imprimirReciboPago(pagoId, copias);
      if (!ok) {
        setError('No se pudo enviar la orden directa de impresión.');
      }
    } finally {
      setImprimiendoRecibo(false);
    }
  };

  const abrirReciboImpresion = async (pagoId, copias = 1) => {
    try {
      const res = await api.get(
        `/pagos/${pagoId}/imprimir?copias=${copias}&barra=true&autoprint=false`,
        { responseType: 'text' }
      );
      const blobUrl = URL.createObjectURL(new Blob([res.data], { type: 'text/html;charset=utf-8' }));
      window.open(blobUrl, '_blank', 'noopener');
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo abrir la vista previa del recibo.');
    }
  };

  // Abre WhatsApp con el comprobante de pago listo para enviar al cliente.
  const abrirReciboWhatsApp = (pago, clienteInfo = null) => {
    const telRaw = pago?.cliente_telefono || clienteInfo?.telefono || '';
    const limpio = String(telRaw).replace(/\D/g, '');
    if (!limpio) {
      alertaMensaje({
        type: 'warning',
        title: 'Sin teléfono registrado',
        message: 'Este cliente no tiene un número de teléfono registrado para enviar el recibo por WhatsApp.',
      });
      return;
    }
    const numeroWa = limpio.length === 10 ? `52${limpio}` : limpio;
    const folio = pago?.folio || `#${pago?.id || ''}`;
    const nombre = pago?.cliente_nombre || clienteInfo?.nombre_completo || 'Cliente';
    const montoFmt = parseFloat(pago?.monto || 0).toFixed(2);
    const metodoTxt = String(pago?.metodo_pago || 'efectivo').toUpperCase();
    const fechaTxt = pago?.fecha_pago ? formatearFecha(pago.fecha_pago) : formatearFecha(new Date().toISOString());
    const periodoTxt =
      pago?.periodo_inicio && pago?.periodo_fin
        ? `${formatearFecha(pago.periodo_inicio)} al ${formatearFecha(pago.periodo_fin)}`
        : null;

    const lineas = [
      '*TECNO SERVICE EBEN-EZER*',
      'Comprobante de Pago de Internet',
      '',
      `Folio: ${folio}`,
      `Cliente: ${nombre}`,
      `Monto pagado: $${montoFmt} MXN`,
      `Método: ${metodoTxt}`,
      ...(periodoTxt ? [`Periodo cubierto: ${periodoTxt}`] : []),
      `Fecha: ${fechaTxt}`,
      '',
      'Gracias por su puntualidad.',
      'Soporte: 9531281949 / 9512871670',
    ];
    window.open(`https://wa.me/${numeroWa}?text=${encodeURIComponent(lineas.join('\n'))}`, '_blank', 'noopener,noreferrer');
  };

  const confirmarCancelarPago = async () => {
    if (!pagoACancelar) return;
    setCancelandoPago(true);
    setError('');
    try {
      await api.post(`/pagos/${pagoACancelar.id}/cancelar`, {
        motivo: 'Cancelado desde historial de cobranza',
      });
      const clienteIdCancelado = pagoACancelar.cliente_id;
      setPagoACancelar(null);
      await Promise.all([cargarHistorial(), recargarClientesCobranza()]);
      if (clienteSeleccionado?.id === clienteIdCancelado) {
        cargarHistorialCliente(clienteIdCancelado);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo cancelar el pago.');
      setPagoACancelar(null);
    } finally {
      setCancelandoPago(false);
    }
  };

  const montoNum = parseFloat(monto) || 0;
  const recibidoNum = parseFloat(montoRecibido) || 0;
  const cambio = recibidoNum >= montoNum && montoNum > 0 ? recibidoNum - montoNum : 0;
  const faltante = recibidoNum > 0 && recibidoNum < montoNum ? montoNum - recibidoNum : 0;

  const pagosHistorialFiltrados = useMemo(() => {
    if (!buscarHistorial.trim()) return historialPagos;
    const term = buscarHistorial.toLowerCase().trim();
    return historialPagos.filter((p) => {
      const cli = p.cliente_nombre?.toLowerCase() || '';
      const folio = (p.id || '').toString();
      const ref = p.referencia?.toLowerCase() || '';
      return cli.includes(term) || folio.includes(term) || ref.includes(term);
    });
  }, [historialPagos, buscarHistorial]);

  const FILAS_HISTORIAL = 6;
  const totalPaginasHistorial = Math.max(1, Math.ceil(pagosHistorialFiltrados.length / FILAS_HISTORIAL));
  const pagosPaginados = pagosHistorialFiltrados.slice(
    (paginaHistorial - 1) * FILAS_HISTORIAL,
    paginaHistorial * FILAS_HISTORIAL
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cobranza"
        icon={CreditCard}
      />

      <PageTabs
        activeTab={tabActiva}
        onTabChange={(id) => setTabActiva(id)}
        tabs={[
          { id: 'cobranza', label: 'Cobranza de Internet', icon: CreditCard },
          { id: 'historial', label: 'Historial de Pagos', icon: History },
          { id: 'corte', label: 'Corte de Caja', icon: Receipt },
        ]}
      />

      {tabActiva === 'cobranza' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="card p-4 sm:p-5 lg:col-span-5 flex flex-col space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ink-100 pb-3">
              <div className="flex items-center gap-2">
                <User className="h-4 w-4 text-ink-500" />
                <h3 className="text-sm font-semibold text-ink-900">Seleccionar Cliente</h3>
              </div>
              {buscandoClientes && (
                <span className="text-[11px] text-ink-500">
                  Buscando...
                </span>
              )}
            </div>

            {clienteSeleccionado && (
              <div className="p-3 bg-brand-50/70 border border-brand-200 rounded-lg flex flex-wrap sm:flex-nowrap items-center justify-between gap-2.5 transition-all">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <p className="text-xs font-bold text-ink-900 truncate">
                      {clienteSeleccionado.nombre_completo}
                    </p>
                    <SemaforoBadge semaforo={clienteSeleccionado.semaforo} />
                  </div>
                  <div className="text-[11px] text-ink-600 mt-1">
                    <span>Corte: <strong>{clienteSeleccionado.fecha_vencimiento || 'N/A'}</strong></span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setClienteSeleccionado(null);
                    setUltimoPago(null);
                    setError('');
                  }}
                  className="btn btn-ghost py-1 px-2 text-[11px] text-ink-500 hover:text-ink-900 border border-ink-200 bg-white shrink-0 cursor-pointer inline-flex items-center gap-1"
                  title="Seleccionar otro cliente"
                >
                  <X className="w-3.5 h-3.5" />
                  <span>Cambiar</span>
                </button>
              </div>
            )}

            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-ink-400" />
              <input
                type="text"
                placeholder="Escribe ID, nombre, teléfono o IP..."
                value={buscar}
                onChange={(e) => setBuscar(e.target.value)}
                onKeyDown={alTeclaBuscar}
                className="input pl-9 pr-9 text-xs"
                autoComplete="off"
              />
              <div className="absolute right-2.5 top-1/2 -translate-y-1/2 flex items-center">
                {buscandoClientes ? (
                  <Loader2 className="h-4 w-4 text-brand-600 animate-spin" />
                ) : buscar ? (
                  <button
                    type="button"
                    onClick={() => {
                      setBuscar('');
                      setIndiceSugerido(-1);
                    }}
                    className="text-ink-400 hover:text-ink-700 p-0.5 cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </div>
            </div>

            <FilterPills
              value={filtroSemaforo}
              onChange={setFiltroSemaforo}
              options={[
                { id: 'todos', label: 'Todos' },
                { id: 'rojo', label: 'Suspendidos', dot: 'bg-red-600' },
                { id: 'ambar', label: 'En gracia', dot: 'bg-amber-500' },
                { id: 'verde', label: 'Al corriente', dot: 'bg-emerald-600' },
              ]}
            />

            <div className="space-y-2 max-h-[380px] overflow-y-auto pr-1">
              {buscandoClientes && clientesFiltrados.length === 0 ? (
                <div role="status" aria-label="Cargando clientes" className="space-y-2">
                  {Array.from({ length: 5 }).map((_, idx) => (
                    <div key={idx} className="rounded-lg border border-ink-200 bg-white p-3 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <Skeleton className="h-3.5 w-32" />
                          <Skeleton className="h-4 w-12 rounded" />
                        </div>
                        <Skeleton className="h-5 w-20 rounded-md" />
                      </div>
                      <div className="flex items-center justify-between border-t border-ink-100 pt-1.5">
                        <Skeleton className="h-3 w-24" />
                        <Skeleton className="h-3.5 w-20" />
                      </div>
                    </div>
                  ))}
                </div>
              ) : clientesFiltrados.length === 0 ? (
                <div className="py-8 text-center text-xs text-ink-400">
                  No se encontraron clientes.
                </div>
              ) : (
                clientesFiltrados.map((c, idx) => {
                  const estaSeleccionado = clienteSeleccionado?.id === c.id;
                  const esSugeridoTeclado = indiceSugerido === idx;

                  return (
                    <div
                      key={c.id}
                      onClick={() => seleccionar(c)}
                      className={`cursor-pointer rounded-lg border p-3 transition-all duration-150 ${
                        estaSeleccionado
                          ? 'border-brand-500 bg-brand-50/50 ring-1 ring-brand-500/30'
                          : esSugeridoTeclado
                          ? 'border-ink-400 bg-ink-50 shadow-xs'
                          : 'border-ink-200 bg-white hover:border-ink-300 hover:bg-ink-50/50'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <p className="text-xs font-semibold text-ink-900 truncate">
                            {c.nombre_completo}
                          </p>
                          <ClasificacionBadge clasificacion={c.clasificacion_cliente} />
                        </div>
                        <SemaforoBadge semaforo={c.semaforo} />
                      </div>
                      <div className="mt-2 flex items-center justify-between text-[11px] text-ink-500 border-t border-ink-100 pt-1.5">
                        <span>Corte: <strong>{c.fecha_vencimiento || 'N/A'}</strong></span>
                        <span className="tabular font-bold text-ink-800">
                          ${parseFloat(c.precio_contratado || 0).toFixed(2)}/mes
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <div className="card p-5 lg:col-span-7 flex flex-col justify-between space-y-4">
            <div>
              <div className="flex items-center justify-between border-b border-ink-100 pb-3 mb-4">
                <h3 className="text-sm font-semibold text-ink-900">Registrar Pago de Servicio</h3>
              </div>

              {error && (
                <ToastNotification type="error" message={error} onClose={() => setError('')} />
              )}
              {mensajePromesa && (
                <ToastNotification
                  type="success"
                  title="Prórroga concedida"
                  message={mensajePromesa}
                  onClose={() => setMensajePromesa('')}
                />
              )}

              {!clienteSeleccionado ? (
                <div className="py-16 text-center">
                  <EmptyState
                    icon={User}
                    title="Ningún cliente seleccionado"
                    description="Selecciona un cliente de la lista para registrar cobro o prórroga."
                  />
                </div>
              ) : (
                <form id="form-cobro" onSubmit={cobrar} className="space-y-4 text-xs">
                  {clienteSeleccionado.modalidad_cobro === 'diario' && (
                    <div className="p-3 bg-amber-50/60 border border-amber-200 rounded-lg">
                      <div className="flex items-center justify-between mb-1.5">
                        <label htmlFor="cobro-dias-rango" className="font-semibold text-amber-900">
                          Cobro Prorrateado por Días
                        </label>
                        <span className="tabular font-mono font-bold text-amber-800">
                          ${((Number(clienteSeleccionado.precio_contratado || 350) / 30) * diasACobrar).toFixed(2)} MXN
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          id="cobro-dias-rango"
                          type="range"
                          min="1"
                          max="30"
                          value={diasACobrar}
                          onChange={(e) => {
                            const d = parseInt(e.target.value) || 1;
                            setDiasACobrar(d);
                            const precioBase = Number(clienteSeleccionado.precio_contratado) || 350;
                            setMonto(((precioBase / 30) * d).toFixed(2));
                            setNotas(`Cobro por ${d} día(s) de servicio`);
                          }}
                          className="w-full accent-brand-600 cursor-pointer"
                        />
                        <span className="tabular font-bold text-ink-800 w-12 text-center text-xs">
                          {diasACobrar} d
                        </span>
                      </div>
                    </div>
                  )}

                  {clienteSeleccionado.modalidad_cobro !== 'diario' && (
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-ink-700">Meses a Cobrar</span>
                        <span className="text-[11px] text-ink-500 font-mono">
                          Tarifa base: ${parseFloat(clienteSeleccionado.precio_contratado || 350).toFixed(2)}/mes
                        </span>
                      </div>
                      <FilterChips
                        value={mesesCobrar}
                        onChange={cambiarMeses}
                        options={[
                          { id: 1, label: '1 Mes' },
                          { id: 2, label: '2 Meses' },
                          { id: 3, label: '3 Meses' },
                          { id: 6, label: '6 Meses' },
                          { id: 12, label: '1 Año' },
                        ]}
                      />
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label htmlFor="cobro-monto" className="label">Monto a Cobrar ($ MXN) *</label>
                      <input
                        id="cobro-monto"
                        type="number"
                        step="0.01"
                        min="1"
                        required
                        readOnly={!esAdmin && clienteSeleccionado?.modalidad_cobro !== 'diario'}
                        title={
                          !esAdmin && clienteSeleccionado?.modalidad_cobro !== 'diario'
                            ? 'Solo Administración puede modificar el monto de una mensualidad'
                            : undefined
                        }
                        value={monto}
                        onChange={(e) => {
                          if (esAdmin || clienteSeleccionado?.modalidad_cobro === 'diario') {
                            setMonto(e.target.value);
                          }
                        }}
                        className={`input font-mono font-bold text-base text-ink-900 tabular ${
                          !esAdmin && clienteSeleccionado?.modalidad_cobro !== 'diario'
                            ? 'bg-ink-100 cursor-not-allowed'
                            : ''
                        }`}
                      />
                    </div>

                    <div>
                      <label htmlFor="cobro-metodo" className="label">Método de Pago *</label>
                      <select
                        id="cobro-metodo"
                        value={metodo}
                        onChange={(e) => setMetodo(e.target.value)}
                        className="input text-xs bg-white font-medium cursor-pointer"
                      >
                        <option value="efectivo">Efectivo en Ventanilla</option>
                        <option value="transferencia">Transferencia SPEI</option>
                        <option value="tarjeta">Tarjeta de Débito / Crédito</option>
                        <option value="deposito">Depósito Bancario</option>
                      </select>
                    </div>
                  </div>

                  {metodo === 'efectivo' && (
                    <div className="p-3 bg-ink-50 border border-ink-200 rounded-lg space-y-2">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                        <label htmlFor="cobro-recibido" className="font-semibold text-ink-700">
                          Monto Recibido en Efectivo ($):
                        </label>
                        <input
                          id="cobro-recibido"
                          type="number"
                          step="any"
                          min="0"
                          placeholder="0.00"
                          value={montoRecibido}
                          onChange={(e) => setMontoRecibido(e.target.value)}
                          className="input text-xs py-1.5 px-2.5 w-full sm:w-32 text-right font-mono font-bold tabular"
                        />
                      </div>
                      {recibidoNum >= montoNum && montoNum > 0 && (
                        <div className="p-2 bg-emerald-50 border border-emerald-200 rounded text-xs flex items-center justify-between text-emerald-900 font-medium">
                          <span>Cambio a entregar:</span>
                          <span className="font-bold font-mono text-sm text-emerald-800 tabular">
                            ${cambio.toFixed(2)} MXN
                          </span>
                        </div>
                      )}
                      {faltante > 0 && (
                        <div className="p-2 bg-amber-50 border border-amber-200 rounded text-xs flex items-center justify-between text-amber-900">
                          <span>Falta por cubrir:</span>
                          <span className="font-bold font-mono text-xs text-amber-800 tabular">
                            ${faltante.toFixed(2)} MXN
                          </span>
                        </div>
                      )}
                    </div>
                  )}

                  <div>
                    <label htmlFor="cobro-notas" className="label">Notas / Concepto del Recibo</label>
                    <input
                      id="cobro-notas"
                      type="text"
                      value={notas}
                      onChange={(e) => setNotas(e.target.value)}
                      className="input text-xs"
                      placeholder="Ej. Cobro mensualidad adelantada"
                    />
                  </div>

                  {(clienteSeleccionado.semaforo === 'rojo' || clienteSeleccionado.semaforo === 'ambar') && (
                    clienteSeleccionado.clasificacion_cliente === 'malo' ? (
                      <div className="p-3 bg-red-50/70 border border-red-200 rounded-lg text-xs text-red-800">
                        <p className="font-semibold">Prórroga no disponible (Cliente Malo)</p>
                        <p className="text-[11px] text-red-700 mt-0.5">
                          Requiere liquidar su adeudo para reactivar el servicio.
                        </p>
                      </div>
                    ) : clienteSeleccionado.clasificacion_cliente === 'bueno' ? (
                      <div className="p-3 bg-emerald-50/60 border border-emerald-200 rounded-lg text-xs text-emerald-800">
                        <p className="font-semibold">Cliente Bueno (Exento de corte automático)</p>
                        <p className="text-[11px] text-emerald-700 mt-0.5">
                          El servicio permanece activo aunque tenga meses acumulados pendientes.
                        </p>
                      </div>
                    ) : (
                      <div className="p-3 bg-ink-50 border border-ink-200 rounded-lg flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div>
                          <p className="font-semibold text-ink-900 text-xs">Conceder Prórroga Temporal</p>
                          <p className="text-[11px] text-ink-500">Reactiva el servicio en MikroTik de inmediato.</p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 sm:gap-1.5 shrink-0">
                          {[24, 48, 72].map((h) => (
                            <button
                              key={h}
                              type="button"
                              disabled={otorgandoPromesa}
                              onClick={() => otorgarPromesa(h)}
                              className="btn btn-secondary py-1 px-2.5 text-xs text-amber-700 border-amber-300 hover:bg-amber-50 cursor-pointer"
                            >
                              +{h}h
                            </button>
                          ))}
                        </div>
                      </div>
                    )
                  )}

                  <button
                    type="submit"
                    disabled={cargando}
                    className="w-full btn btn-primary py-2.5 text-xs font-bold flex items-center justify-center gap-2 cursor-pointer bg-brand-600 hover:bg-brand-700 shadow-xs"
                  >
                    {cargando ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        <span>Procesando pago y activando en MikroTik...</span>
                      </>
                    ) : (
                      <>
                        <CheckCircle2 className="h-4 w-4" />
                        <span>Registrar Pago y Generar Recibo</span>
                      </>
                    )}
                  </button>
                </form>
              )}

              {ultimoPago && (
                <div className="mt-4 p-4 bg-emerald-50 border border-emerald-200 rounded-xl space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-emerald-950">¡Pago Registrado Exitosamente!</p>
                        <p className="text-[11px] text-emerald-700 font-mono">Folio #{ultimoPago.id}</p>
                      </div>
                    </div>
                    <span className="tabular font-mono text-sm font-bold text-emerald-900 shrink-0">
                      ${parseFloat(ultimoPago.monto).toFixed(2)} MXN
                    </span>
                  </div>

                  <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 pt-2 border-t border-emerald-200">
                    <button
                      type="button"
                      disabled={imprimiendoRecibo}
                      onClick={() => imprimirReciboDirecto(ultimoPago.id, 1)}
                      className="btn btn-primary flex-1 py-2 text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      {imprimiendoRecibo ? (
                        <>
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          <span>Preparando recibo...</span>
                        </>
                      ) : (
                        <>
                          <Printer className="h-3.5 w-3.5" />
                          <span>Imprimir Recibo (Directo)</span>
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => abrirReciboImpresion(ultimoPago.id, 1)}
                      className="btn btn-secondary py-2 text-xs font-medium flex items-center justify-center gap-1.5 cursor-pointer"
                      title="Abrir formato en pestaña"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      <span>Vista previa</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => abrirReciboWhatsApp(ultimoPago, clienteSeleccionado)}
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-emerald-300 bg-white px-3 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-50 transition-colors cursor-pointer"
                      title="Enviar comprobante por WhatsApp"
                    >
                      <MessageCircle className="h-3.5 w-3.5" />
                      <span>WhatsApp</span>
                    </button>
                  </div>
                </div>
              )}

              {clienteSeleccionado && (
                <div className="mt-6 border-t border-ink-100 pt-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-bold text-ink-900">
                      Últimos pagos de este cliente
                    </h4>
                    {cargandoHistorialCliente && (
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-ink-400" />
                    )}
                  </div>

                  {cargandoHistorialCliente && historialCliente.length === 0 ? (
                    <div role="status" aria-label="Cargando historial de pagos" className="divide-y divide-ink-100 rounded-lg border border-ink-200 bg-white overflow-hidden">
                      {Array.from({ length: 3 }).map((_, idx) => (
                        <div key={idx} className="p-2.5 flex items-center justify-between">
                          <div className="space-y-1.5">
                            <Skeleton className="h-3.5 w-20" />
                            <Skeleton className="h-2.5 w-32" />
                          </div>
                          <div className="flex items-center gap-2">
                            <Skeleton className="h-3.5 w-16" />
                            <Skeleton className="h-6 w-6 rounded" />
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : historialCliente.length === 0 ? (
                    <p className="text-[11px] text-ink-400 py-2">
                      No hay pagos previos registrados para este cliente.
                    </p>
                  ) : (
                    <div className="divide-y divide-ink-100 rounded-lg border border-ink-200 bg-white overflow-hidden text-xs">
                      {historialCliente.map((p) => (
                        <div key={p.id} className="p-2.5 flex items-center justify-between hover:bg-ink-50/50">
                          <div>
                            <span className="font-mono font-bold text-ink-900">{p.folio}</span>
                            <span className="text-[11px] text-ink-500 block">
                              {formatearFecha(p.fecha_pago)} · {p.metodo_pago}
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-bold text-ink-900 tabular">
                              ${parseFloat(p.monto).toFixed(2)}
                            </span>
                            <button
                              type="button"
                              onClick={() => abrirReciboWhatsApp(p, clienteSeleccionado)}
                              className="p-1.5 text-emerald-600 hover:text-emerald-700 hover:bg-emerald-50 rounded cursor-pointer"
                              title="Enviar comprobante por WhatsApp"
                            >
                              <MessageCircle className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => imprimirReciboDirecto(p.id, 1)}
                              className="p-1.5 text-ink-500 hover:text-ink-900 hover:bg-ink-100 rounded cursor-pointer"
                              title="Reimprimir recibo"
                            >
                              <Printer className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {tabActiva === 'historial' && (
        <div className="card p-5 space-y-4">
          {error && <ToastNotification type="error" message={error} onClose={() => setError('')} />}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-ink-100 pb-3">
            <div className="relative flex-1 w-full sm:max-w-md">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-400" />
              <input
                type="text"
                placeholder="Buscar por folio, cliente o referencia..."
                value={buscarHistorial}
                onChange={(e) => {
                  setBuscarHistorial(e.target.value);
                  setPaginaHistorial(1);
                }}
                className="input pl-8 text-xs py-1.5 w-full"
              />
            </div>
            <button
              type="button"
              onClick={cargarHistorial}
              disabled={cargandoHistorial}
              className="btn btn-secondary text-xs flex items-center gap-1.5 cursor-pointer shrink-0"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${cargandoHistorial ? 'animate-spin' : ''}`} />
              <span>Actualizar</span>
            </button>
          </div>

          {cargandoHistorial ? (
            <div role="status" aria-label="Cargando historial de pagos">
              <div className="space-y-2.5 md:hidden">
                {Array.from({ length: 5 }).map((_, idx) => (
                  <div key={idx} className="rounded-xl border border-ink-200 bg-white p-3.5 space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="space-y-1.5">
                        <Skeleton className="h-3.5 w-36" />
                        <Skeleton className="h-2.5 w-44" />
                      </div>
                      <Skeleton className="h-4 w-16" />
                    </div>
                    <div className="flex items-center justify-between gap-2 pt-2 border-t border-ink-100">
                      <Skeleton className="h-3 w-36" />
                      <Skeleton className="h-7 w-20 rounded-lg" />
                    </div>
                  </div>
                ))}
              </div>
              <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
                <table className="w-full table-fixed text-left text-xs">
                  <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <tr>
                      <th className="w-[14%] px-4 py-3">Folio</th>
                      <th className="w-[19%] px-4 py-3">Fecha y Hora</th>
                      <th className="w-[29%] px-4 py-3">Cliente</th>
                      <th className="w-[13%] px-4 py-3">Método</th>
                      <th className="w-[13%] px-4 py-3 text-right">Monto</th>
                      <th className="w-[12%] px-4 py-3 text-right">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100 bg-white">
                    <SkeletonTableRows
                      rows={6}
                      columns={[
                        { type: 'mono-sm', tdClass: 'px-4 py-3.5' },
                        { type: 'mono', tdClass: 'px-4 py-3.5' },
                        { type: 'title-sub', tdClass: 'px-4 py-3.5' },
                        { type: 'text', width: 'w-20', tdClass: 'px-4 py-3.5' },
                        { type: 'price-right', align: 'right', tdClass: 'px-4 py-3.5' },
                        { type: 'actions-2', align: 'right', tdClass: 'px-4 py-3.5' },
                      ]}
                    />
                  </tbody>
                </table>
              </div>
            </div>
          ) : pagosPaginados.length > 0 ? (
            <>
              <div className="space-y-2.5 md:hidden">
                {pagosPaginados.map((pago) => {
                  const estaCancelado = pago.estado === 'cancelado';
                  return (
                    <div
                      key={pago.id}
                      className={`rounded-xl border border-ink-200 bg-white p-3.5 space-y-2 text-xs ${estaCancelado ? 'opacity-65' : ''}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <p className="font-semibold text-ink-900 truncate">
                              {pago.cliente_nombre || 'Cliente'}
                            </p>
                            {estaCancelado && <Badge tone="bad">Cancelado</Badge>}
                          </div>
                          {pago.notas && (
                            <p className="text-[11px] text-ink-500 mt-0.5 line-clamp-2">{pago.notas}</p>
                          )}
                        </div>
                        <span className={`font-mono font-bold tabular shrink-0 ${estaCancelado ? 'line-through text-ink-400' : 'text-ink-900'}`}>
                          ${parseFloat(pago.monto || 0).toFixed(2)}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-ink-100 text-[11px] text-ink-500">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                          <span className="font-mono font-bold text-ink-800">{pago.folio || `#${pago.id}`}</span>
                          <span>·</span>
                          <span>{formatearFechaHora(pago.creado_en || pago.fecha_pago)}</span>
                          <span>·</span>
                          <span className="capitalize text-ink-700">{pago.metodo_pago || 'efectivo'}</span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          {!estaCancelado && (
                            <button
                              type="button"
                              onClick={() => abrirReciboWhatsApp(pago)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-emerald-200 text-emerald-700 hover:bg-emerald-50 font-medium cursor-pointer"
                              title="Enviar comprobante por WhatsApp"
                            >
                              <MessageCircle className="w-3.5 h-3.5" />
                              <span>WhatsApp</span>
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => imprimirReciboDirecto(pago.id, 1)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-ink-200 text-ink-700 hover:bg-ink-50 font-medium cursor-pointer"
                          >
                            <Printer className="w-3.5 h-3.5" />
                            <span>Recibo</span>
                          </button>
                          {esAdmin && !estaCancelado && (
                            <button
                              type="button"
                              onClick={() => setPagoACancelar(pago)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 font-medium cursor-pointer"
                            >
                              <XCircle className="w-3.5 h-3.5" />
                              <span>Cancelar</span>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="hidden md:block overflow-x-auto rounded-xl border border-ink-200">
                <table className="w-full table-fixed text-left text-xs">
                  <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                    <tr>
                      <th className="w-[14%] px-4 py-3">Folio</th>
                      <th className="w-[19%] px-4 py-3">Fecha y Hora</th>
                      <th className="w-[29%] px-4 py-3">Cliente</th>
                      <th className="w-[13%] px-4 py-3">Método</th>
                      <th className="w-[13%] px-4 py-3 text-right">Monto</th>
                      <th className="w-[12%] px-4 py-3 text-right">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100 bg-white">
                    {pagosPaginados.map((pago) => {
                      const estaCancelado = pago.estado === 'cancelado';
                      return (
                        <tr key={pago.id} className={`hover:bg-ink-50/50 transition-colors ${estaCancelado ? 'opacity-65' : ''}`}>
                          <td className="px-4 py-3.5 font-mono font-bold text-ink-900">
                            <div>{pago.folio || `#${pago.id}`}</div>
                            {estaCancelado && <Badge tone="bad">Cancelado</Badge>}
                          </td>
                          <td className="px-4 py-3.5 text-ink-600">
                            {formatearFechaHora(pago.creado_en || pago.fecha_pago)}
                          </td>
                          <td className="px-4 py-3.5">
                            <p className="font-semibold text-ink-900 truncate">
                              {pago.cliente_nombre || 'Cliente'}
                            </p>
                            {pago.notas && (
                              <p className="text-[11px] text-ink-400 truncate mt-0.5">{pago.notas}</p>
                            )}
                          </td>
                          <td className="px-4 py-3.5 capitalize text-ink-700">
                            {pago.metodo_pago || 'efectivo'}
                          </td>
                          <td className={`px-4 py-3.5 text-right font-mono font-bold tabular ${estaCancelado ? 'line-through text-ink-400' : 'text-ink-900'}`}>
                            ${parseFloat(pago.monto || 0).toFixed(2)}
                          </td>
                          <td className="px-4 py-3.5 text-right">
                            <div className="inline-flex items-center justify-end gap-1">
                              {!estaCancelado && (
                                <button
                                  type="button"
                                  onClick={() => abrirReciboWhatsApp(pago)}
                                  className="p-1.5 text-emerald-600 hover:text-emerald-700 hover:bg-emerald-50 rounded-lg transition-colors cursor-pointer"
                                  title="Enviar comprobante por WhatsApp"
                                >
                                  <MessageCircle className="w-4 h-4" />
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => imprimirReciboDirecto(pago.id, 1)}
                                className="p-1.5 text-ink-500 hover:text-ink-900 hover:bg-ink-100 rounded-lg transition-colors cursor-pointer"
                                title="Reimprimir Recibo"
                              >
                                <Printer className="w-4 h-4" />
                              </button>
                              {esAdmin && !estaCancelado && (
                                <button
                                  type="button"
                                  onClick={() => setPagoACancelar(pago)}
                                  className="p-1.5 text-ink-500 hover:text-red-700 hover:bg-red-50 rounded-lg transition-colors cursor-pointer"
                                  title="Cancelar pago"
                                >
                                  <XCircle className="w-4 h-4" />
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {totalPaginasHistorial > 1 && (
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-ink-100 pt-3 text-xs text-ink-500">
                  <span className="tabular">
                    Mostrando {(paginaHistorial - 1) * FILAS_HISTORIAL + 1} a {Math.min(paginaHistorial * FILAS_HISTORIAL, pagosHistorialFiltrados.length)} de {pagosHistorialFiltrados.length} pagos
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={paginaHistorial === 1}
                      onClick={() => setPaginaHistorial((p) => Math.max(1, p - 1))}
                      className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                      <span>Anterior</span>
                    </button>
                    <span className="tabular font-medium text-ink-700">
                      {paginaHistorial} / {totalPaginasHistorial}
                    </span>
                    <button
                      type="button"
                      disabled={paginaHistorial >= totalPaginasHistorial}
                      onClick={() => setPaginaHistorial((p) => Math.min(totalPaginasHistorial, p + 1))}
                      className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                    >
                      <span>Siguiente</span>
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="py-12">
              <EmptyState
                icon={CreditCard}
                title="No hay pagos registrados"
                description="Los cobros registrados a clientes de internet aparecerán listados aquí."
              />
            </div>
          )}
        </div>
      )}

      {tabActiva === 'corte' && (
        <PanelCorteDiario
          modulo="internet"
          tituloDocumento="Corte de Cobranza"
          encabezadoImpresion="TECNO SERVICE EBEN-EZER — CORTE DE COBRANZA (INTERNET)"
          columnaPersona="Cliente"
          mensajeVacio="No hubo cobros registrados en este periodo."
        />
      )}

      <ConfirmModal
        open={Boolean(pagoACancelar)}
        title="Cancelar pago registrado"
        message={
          pagoACancelar
            ? `¿Confirmas cancelar el pago ${pagoACancelar.folio || `#${pagoACancelar.id}`} de ${pagoACancelar.cliente_nombre || 'este cliente'} por $${parseFloat(pagoACancelar.monto || 0).toFixed(2)} MXN? Se revertirá su fecha de vencimiento al último pago activo.`
            : ''
        }
        confirmLabel="Cancelar pago"
        cancelLabel="Conservar"
        tone="danger"
        loading={cancelandoPago}
        onConfirm={confirmarCancelarPago}
        onCancel={() => setPagoACancelar(null)}
      />
    </div>
  );
}
