// Formulario multipestaña para alta y edicion de clientes y datos de red.
import React, { useState, useEffect } from 'react';
import {
  User,
  UserPlus,
  Edit,
  Wifi,
  Server,
  DollarSign,
  MapPin,
  Compass,
  Copy,
  Radio,
  Globe,
  Wrench,
  CheckCircle2,
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Loader2,
  RefreshCw,
} from 'lucide-react';
import api from '../../services/api';
import { Modal, AlertBanner } from '../ui';
import {
  DIAS_SERVICIO,
  fechaLocalISO,
  sumarDiasISO,
  contarDiasEntreISO,
} from '../../utils/fechas';
import {
  obtenerUbicacionNavegador,
  manejarCambioCoordenada,
  pegarCoordenadasDesdePortapapeles,
} from '../../utils/gps';
import {
  MODOS_CONEXION_CLIENTE,
  etiquetaModoControl,
  resolverModoEfectivoCliente,
} from '../../utils/modosRouter';

// Prepara los valores iniciales del formulario según si se registra un cliente nuevo o se edita uno existente.
function construirEstadoInicial(cliente, catalogos, tipoInicialComprador) {
  const hoyISO = fechaLocalISO();
  const diaHoy = new Date().getDate();
  const planes = catalogos?.planes || [];
  const sectores = catalogos?.sectores || [];

  if (!cliente) {
    const planInicial = planes[0];
    return {
      nombre_completo: '',
      telefono: '',
      telefono_alternativo: '',
      correo: '',
      direccion: 'Domicilio conocido',
      tipo_cliente_id: tipoInicialComprador ? 3 : 1,
      clasificacion_cliente: '',
      tipo_conexion: 'auto',
      pppoe_usuario: '',
      pppoe_password: '',
      plan_id: planInicial?.id || '',
      sector_id: '',
      ip_asignada: '',
      dia_pago: Math.min(diaHoy, 28),
      precio_contratado: planInicial?.precio || '350.00',
      modalidad_cobro: 'mensual',
      fecha_instalacion: hoyISO,
      fecha_vencimiento: sumarDiasISO(hoyISO, 7),
      dias_contratados: 7,
      dia_ancla: diaHoy,
      mes_gratis: true,
      dias_semana: [],
      latitud: '',
      longitud: '',
      estado: 'pendiente',
      estado_instalacion: 'por_instalar',
      antena_modelo: '',
      antena_ip: '',
      antena_mac: '',
      antena_user: '',
      antena_pass: '',
      router_modelo: '',
      router_user_default: 'admin',
      router_pass_default: '',
      router_user_custom: '',
      router_pass_custom: '',
      wifi_ssid: '',
      wifi_password: '',
      portal_password: '',
    };
  }

  const tipoConexion = cliente.tipo_conexion || 'auto';

  const fechaInst = cliente.fecha_instalacion || cliente.fecha_registro || hoyISO;
  const diaInst = new Date(`${fechaInst}T12:00:00`).getDate();
  const modalidad = cliente.modalidad_cobro || (cliente.tipo_cliente_id === 2 ? 'diario' : 'mensual');
  const fechaVenc = cliente.fecha_vencimiento || sumarDiasISO(fechaInst, 7);
  const esPendiente = cliente.estado === 'pendiente';

  return {
    nombre_completo: cliente.nombre_completo || '',
    telefono: cliente.telefono || '',
    telefono_alternativo: cliente.telefono_alternativo || '',
    correo: cliente.correo || '',
    direccion: cliente.direccion || 'Domicilio conocido',
    tipo_cliente_id: cliente.tipo_cliente_id || 1,
    clasificacion_cliente: cliente.clasificacion_cliente || '',
    tipo_conexion: tipoConexion,
    pppoe_usuario: cliente.pppoe_usuario || '',
    pppoe_password: '',
    plan_id: cliente.plan_id || planes[0]?.id || '',
    sector_id: cliente.sector_id || sectores[0]?.id || '',
    ip_asignada: cliente.ip_asignada || '',
    dia_pago: cliente.dia_pago || Math.min(diaInst, 28),
    precio_contratado: cliente.precio_contratado ?? '350.00',
    modalidad_cobro: modalidad,
    fecha_instalacion: fechaInst,
    fecha_vencimiento: fechaVenc,
    dias_contratados: contarDiasEntreISO(fechaInst, fechaVenc, cliente.dias_semana || []),
    dia_ancla: cliente.dia_ancla || diaInst,
    mes_gratis: cliente.mes_gratis ?? true,
    dias_semana: cliente.dias_semana || [],
    latitud: cliente.latitud ?? '',
    longitud: cliente.longitud ?? '',
    estado: cliente.estado || 'activo',
    estado_instalacion: esPendiente ? 'por_instalar' : 'activo',
    antena_modelo: cliente.antena_modelo || '',
    antena_ip: cliente.antena_ip || '',
    antena_mac: cliente.antena_mac || '',
    antena_user: cliente.antena_user || '',
    antena_pass: cliente.antena_pass || '',
    router_modelo: cliente.router_modelo || '',
    router_user_default: cliente.router_user_default || '',
    router_pass_default: cliente.router_pass_default || '',
    router_user_custom: cliente.router_user_custom || '',
    router_pass_custom: cliente.router_pass_custom || '',
    wifi_ssid: cliente.wifi_ssid || '',
    wifi_password: cliente.wifi_password || '',
    portal_password: cliente.portal_password || '',
  };
}

// Traduce los errores de validación del servidor en mensajes claros para el operador.
function extraerMensajeError(err) {
  const detail = err.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const campo = d.loc?.slice(-1)[0] || 'campo';
        const m = d.msg || '';
        if (campo === 'direccion') return 'La dirección es obligatoria (ej. Centro, Calle Hidalgo #12)';
        if (campo === 'telefono') return 'El teléfono debe tener al menos 10 dígitos numéricos';
        if (campo === 'nombre_completo') return 'El nombre completo debe tener al menos 3 letras';
        if (campo === 'plan_id') return 'Debes seleccionar un plan de internet';
        if (campo === 'ip_asignada') return m.replace(/^Value error,\s*/i, '') || 'La dirección IP no es una IPv4 válida';
        if (m.includes('at least')) return `${campo}: muy corto o incompleto`;
        return `${campo}: ${m.replace(/^Value error,\s*/i, '')}`;
      })
      .join(' · ');
  }
  return err.message || 'Error al guardar los datos del cliente.';
}

// Modal multipestaña para capturar datos personales, plan, cobranza, red y equipos de un cliente.
export default function ModalClienteForm({
  open,
  onClose,
  cliente = null,
  catalogos = { tipos_cliente: [], sectores: [], planes: [], siguiente_ip: '192.168.88.50' },
  tipoInicialComprador = false,
  tabInicial = 'titular',
  onGuardado,
  onAbrirPlanes = null,
}) {
  const modoEdicion = Boolean(cliente?.id);
  const [tabModal, setTabModal] = useState(tabInicial);
  const [formData, setFormData] = useState(() =>
    construirEstadoInicial(cliente, catalogos, tipoInicialComprador)
  );
  const [guardando, setGuardando] = useState(false);
  const [errorForm, setErrorForm] = useState('');
  const [obteniendoGps, setObteniendoGps] = useState(false);
  const [gpsMensaje, setGpsMensaje] = useState('');
  const [routers, setRouters] = useState([]);
  const [panelEquiposRouter, setPanelEquiposRouter] = useState(false);
  const [cargandoEquiposRouter, setCargandoEquiposRouter] = useState(false);
  const [errorEquiposRouter, setErrorEquiposRouter] = useState('');
  const [equiposRouter, setEquiposRouter] = useState([]);

  useEffect(() => {
    if (!open) return;
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      setTabModal(tabInicial || 'titular');
      setErrorForm('');
      setGpsMensaje('');
      setPanelEquiposRouter(false);
      setErrorEquiposRouter('');
      setEquiposRouter([]);
      setFormData(construirEstadoInicial(cliente, catalogos, tipoInicialComprador));
    });
    api
      .get('/routers')
      .then((res) => {
        if (activo) setRouters(res.data || []);
      })
      .catch(() => {});
    return () => {
      activo = false;
    };
  }, [open, cliente, catalogos, tipoInicialComprador, tabInicial]);

  if (!open) return null;

  const planes = catalogos?.planes || [];
  const sectores = catalogos?.sectores || [];
  const tiposCliente = catalogos?.tipos_cliente || [];

  const planPorId = (planId) => planes.find((p) => String(p.id) === String(planId));
  const sectorSel = sectores.find((s) => String(s.id) === String(formData.sector_id));
  const routerDeSector = routers.find((r) => String(r.id) === String(sectorSel?.router_id));
  const routerEfectivo = routerDeSector || routers.find((r) => r.activo) || routers[0];
  const mostrarAmarreArp = Boolean(routerEfectivo?.amarre_arp);
  const modoEfectivo = resolverModoEfectivoCliente(formData.tipo_conexion, routerDeSector);

  // Consulta DHCP Leases y tabla ARP del router activo para sugerir IP y MAC al operador.
  const cargarEquiposRouter = async () => {
    setPanelEquiposRouter(true);
    setCargandoEquiposRouter(true);
    setErrorEquiposRouter('');
    try {
      const res = await api.get('/mikrotik/dispositivos-detectados', {
        params: routerEfectivo?.id ? { router_id: routerEfectivo.id } : {},
      });
      setEquiposRouter(res.data?.dispositivos || []);
    } catch (err) {
      setErrorEquiposRouter(err.response?.data?.detail || 'No se pudo consultar el router MikroTik.');
      setEquiposRouter([]);
    } finally {
      setCargandoEquiposRouter(false);
    }
  };
  const mostrarCamposPppoe =
    modoEfectivo === 'pppoe' ||
    Boolean(formData.pppoe_usuario?.trim() && formData.tipo_conexion === 'auto' && !routerDeSector);

  const tipoClienteSeleccionado = tiposCliente.find(
    (t) => String(t.id) === String(formData.tipo_cliente_id)
  );
  const esClienteInternet = !tipoClienteSeleccionado || tipoClienteSeleccionado.codigo !== 'inter_compra';
  const ocultarTabEquipos = !modoEdicion && formData.estado_instalacion === 'por_instalar';

  const toggleDiaServicio = (id) =>
    setFormData((prev) => ({
      ...prev,
      dias_semana: prev.dias_semana.includes(id)
        ? prev.dias_semana.filter((d) => d !== id)
        : [...prev.dias_semana, id].sort((a, b) => a - b),
    }));

  const diasContratadosCalculados =
    formData.modalidad_cobro === 'diario'
      ? contarDiasEntreISO(formData.fecha_instalacion, formData.fecha_vencimiento, formData.dias_semana)
      : 0;
  const tarifaDiariaPlan = (parseFloat(formData.precio_contratado) || 0) / 30;
  const montoProporcionalDias = tarifaDiariaPlan * diasContratadosCalculados;

  // Genera una contraseña aleatoria de 8 caracteres para el portal de cliente.
  const generarClavePortal = () => {
    const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    let res = '';
    for (let i = 0; i < 8; i++) {
      res += chars.charAt(Math.floor(Math.random() * chars.length));
    }
    setFormData((prev) => ({ ...prev, portal_password: res }));
  };

  // Arma los datos según el tipo de cliente y guarda o actualiza el registro en el servidor.
  const enviarForm = async (e) => {
    e.preventDefault();
    setGuardando(true);
    setErrorForm('');

    const diaInstalacion = formData.fecha_instalacion
      ? new Date(`${formData.fecha_instalacion}T12:00:00`).getDate()
      : new Date().getDate();

    const payload = {
      nombre_completo: formData.nombre_completo.trim(),
      telefono: formData.telefono.trim(),
      telefono_alternativo: formData.telefono_alternativo?.trim() || null,
      correo: formData.correo?.trim() || null,
      direccion: formData.direccion.trim() || 'Domicilio conocido',
      tipo_cliente_id: parseInt(formData.tipo_cliente_id, 10),
      clasificacion_cliente: formData.clasificacion_cliente || null,
      tipo_conexion: esClienteInternet ? formData.tipo_conexion || 'auto' : 'auto',
      pppoe_usuario:
        esClienteInternet && mostrarCamposPppoe
          ? formData.pppoe_usuario?.trim() || null
          : null,
      pppoe_password:
        esClienteInternet && mostrarCamposPppoe
          ? formData.pppoe_password?.trim() || null
          : null,
      plan_id: esClienteInternet && formData.plan_id ? parseInt(formData.plan_id, 10) : null,
      sector_id: esClienteInternet && formData.sector_id ? parseInt(formData.sector_id, 10) : null,
      ip_asignada: esClienteInternet && formData.ip_asignada ? formData.ip_asignada.trim() : null,
      dia_pago:
        esClienteInternet && formData.modalidad_cobro === 'mensual'
          ? modoEdicion
            ? parseInt(formData.dia_pago, 10) || Math.min(diaInstalacion, 28)
            : Math.min(diaInstalacion, 28)
          : null,
      precio_contratado:
        esClienteInternet && formData.precio_contratado !== ''
          ? parseFloat(formData.precio_contratado)
          : null,
      modalidad_cobro: esClienteInternet ? formData.modalidad_cobro : 'mensual',
      fecha_instalacion: esClienteInternet ? formData.fecha_instalacion || null : null,
      fecha_vencimiento: esClienteInternet ? formData.fecha_vencimiento || null : null,
      dia_ancla:
        esClienteInternet && formData.modalidad_cobro === 'mensual' ? diaInstalacion : null,
      dias_semana: esClienteInternet ? formData.dias_semana : [],
      mes_gratis:
        esClienteInternet && formData.modalidad_cobro === 'mensual' ? !!formData.mes_gratis : false,
      latitud:
        esClienteInternet && formData.latitud !== '' && !isNaN(parseFloat(formData.latitud))
          ? parseFloat(formData.latitud)
          : null,
      longitud:
        esClienteInternet && formData.longitud !== '' && !isNaN(parseFloat(formData.longitud))
          ? parseFloat(formData.longitud)
          : null,
      antena_modelo: esClienteInternet ? formData.antena_modelo?.trim() || null : null,
      antena_ip: esClienteInternet ? formData.antena_ip?.trim() || null : null,
      antena_mac: esClienteInternet ? formData.antena_mac?.trim() || null : null,
      antena_user: esClienteInternet ? formData.antena_user?.trim() || null : null,
      antena_pass: esClienteInternet ? formData.antena_pass?.trim() || null : null,
      router_modelo: esClienteInternet ? formData.router_modelo?.trim() || null : null,
      router_user_default: esClienteInternet ? formData.router_user_default?.trim() || null : null,
      router_pass_default: esClienteInternet ? formData.router_pass_default?.trim() || null : null,
      router_user_custom: esClienteInternet ? formData.router_user_custom?.trim() || null : null,
      router_pass_custom: esClienteInternet ? formData.router_pass_custom?.trim() || null : null,
      wifi_ssid: esClienteInternet ? formData.wifi_ssid?.trim() || null : null,
      wifi_password: esClienteInternet ? formData.wifi_password?.trim() || null : null,
      portal_password: formData.portal_password?.trim() || null,
      ...(modoEdicion
        ? { estado: formData.estado }
        : {
            estado:
              esClienteInternet && formData.estado_instalacion === 'por_instalar'
                ? 'pendiente'
                : 'activo',
          }),
    };

    if (!modoEdicion && formData.estado_instalacion === 'por_instalar') {
      payload.ip_asignada = null;
      payload.sector_id = null;
    }

    try {
      let res;
      if (modoEdicion) {
        res = await api.patch(`/clientes/${cliente.id}`, payload);
      } else {
        res = await api.post('/clientes', payload);
      }
      onGuardado?.(res.data, modoEdicion);
    } catch (err) {
      setErrorForm(extraerMensajeError(err));
      document
        .getElementById('form-cliente-modal')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={modoEdicion ? `Editar Cliente #${cliente.id}` : 'Alta de Nuevo Cliente'}
      size="lg"
      icon={modoEdicion ? Edit : UserPlus}
      footer={
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 w-full">
          {errorForm ? (
            <div className="text-xs text-red-700 font-medium truncate max-w-md flex items-center gap-1.5 bg-red-50 px-3 py-1.5 rounded-lg border border-red-200">
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
              <span className="truncate">{errorForm}</span>
            </div>
          ) : (
            <div />
          )}
          <div className="flex items-center gap-3 shrink-0">
            <button
              type="button"
              onClick={onClose}
              disabled={guardando}
              className="btn btn-ghost text-xs"
            >
              Cancelar
            </button>

            {esClienteInternet && tabModal !== 'titular' && (
              <button
                type="button"
                onClick={() => {
                  if (tabModal === 'equipos') setTabModal('cobranza');
                  else if (tabModal === 'cobranza') setTabModal('titular');
                }}
                className="btn btn-secondary text-xs inline-flex items-center gap-1 cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Anterior</span>
              </button>
            )}

            {esClienteInternet && (tabModal === 'titular' || (!ocultarTabEquipos && tabModal !== 'equipos')) && (
              <button
                type="button"
                onClick={() => {
                  if (tabModal === 'titular') setTabModal('cobranza');
                  else if (tabModal === 'cobranza' && !ocultarTabEquipos) setTabModal('equipos');
                }}
                className="btn btn-secondary text-xs inline-flex items-center gap-1 cursor-pointer"
              >
                <span>Siguiente</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            )}

            <button
              type="submit"
              form="form-cliente-modal"
              disabled={guardando}
              className="btn btn-primary text-xs min-w-[140px] cursor-pointer"
            >
              {guardando ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Guardando...</span>
                </>
              ) : (
                <span>{modoEdicion ? 'Guardar Cambios' : 'Registrar Cliente'}</span>
              )}
            </button>
          </div>
        </div>
      }
    >
      {esClienteInternet && (
        <div className="flex border-b border-ink-200 bg-ink-50/70 -mt-4 -mx-6 px-6 gap-1 mb-4 overflow-x-auto">
          <button
            type="button"
            onClick={() => setTabModal('titular')}
            className={`py-2.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-1.5 transition-colors whitespace-nowrap cursor-pointer ${
              tabModal === 'titular'
                ? 'border-brand-600 text-brand-700 bg-white font-bold'
                : 'border-transparent text-ink-500 hover:text-ink-800'
            }`}
          >
            <User className="w-3.5 h-3.5" />
            <span>Datos y Servicio</span>
          </button>

          <button
            type="button"
            onClick={() => setTabModal('cobranza')}
            className={`py-2.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-1.5 transition-colors whitespace-nowrap cursor-pointer ${
              tabModal === 'cobranza'
                ? 'border-brand-600 text-brand-700 bg-white font-bold'
                : 'border-transparent text-ink-500 hover:text-ink-800'
            }`}
          >
            <DollarSign className="w-3.5 h-3.5" />
            <span>Cobranza</span>
          </button>

          {!ocultarTabEquipos && (
            <button
              type="button"
              onClick={() => setTabModal('equipos')}
              className={`py-2.5 px-3 border-b-2 text-xs font-semibold flex items-center gap-1.5 transition-colors whitespace-nowrap cursor-pointer ${
                tabModal === 'equipos'
                  ? 'border-brand-600 text-brand-700 bg-white font-bold'
                  : 'border-transparent text-ink-500 hover:text-ink-800'
              }`}
            >
              <Server className="w-3.5 h-3.5" />
              <span>Equipos y GPS (Opcional)</span>
            </button>
          )}
        </div>
      )}

      {errorForm && (
        <div className="mb-4">
          <AlertBanner type="error" message={errorForm} />
        </div>
      )}

      <form id="form-cliente-modal" onSubmit={enviarForm} className="space-y-4 text-xs">
        {(tabModal === 'titular' || !esClienteInternet) && (
          <div className="space-y-3.5">
            <div className="p-3.5 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-2">
              <label htmlFor="cli-tipo" className="label mb-0 font-bold text-ink-900">Tipo de Cliente *</label>
              <select
                id="cli-tipo"
                value={formData.tipo_cliente_id}
                onChange={(e) => {
                  const tipoId = e.target.value;
                  const tipo = tiposCliente.find((t) => String(t.id) === String(tipoId));
                  const esInternet = !tipo || tipo.codigo !== 'inter_compra';
                  const nuevaModalidad = tipo?.codigo === 'inter02' ? 'diario' : 'mensual';
                  const planInicial = planes[0];
                  if (esInternet && !formData.plan_id && planInicial) {
                    setFormData({
                      ...formData,
                      tipo_cliente_id: tipoId,
                      modalidad_cobro: nuevaModalidad,
                      mes_gratis: nuevaModalidad === 'mensual',
                      plan_id: planInicial.id,
                      precio_contratado: planInicial.precio,
                      ip_asignada: '',
                    });
                    return;
                  }
                  setFormData({
                    ...formData,
                    tipo_cliente_id: tipoId,
                    modalidad_cobro: esInternet ? nuevaModalidad : formData.modalidad_cobro,
                    mes_gratis: nuevaModalidad === 'mensual',
                  });
                }}
                className="input"
              >
                {tiposCliente.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.codigo} - {t.nombre}
                  </option>
                ))}
              </select>
            </div>

            <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
              <div className="pb-1.5 border-b border-ink-100 flex items-center gap-1.5 font-bold text-ink-900">
                <User className="w-3.5 h-3.5 text-ink-500" />
                <span>Datos del Titular</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="sm:col-span-2">
                  <label htmlFor="cli-nombre" className="label">
                    Nombre Completo <span className="text-red-500">*</span>
                  </label>
                  <input
                    id="cli-nombre"
                    type="text"
                    required
                    placeholder="Ej. Juan Pérez Ramos"
                    value={formData.nombre_completo}
                    onChange={(e) => setFormData({ ...formData, nombre_completo: e.target.value })}
                    className="input"
                  />
                </div>

                <div>
                  <label htmlFor="cli-telefono" className="label">
                    Teléfono Móvil (10 dígitos) <span className="text-red-500">*</span>
                  </label>
                  <input
                    id="cli-telefono"
                    type="tel"
                    required
                    maxLength={15}
                    placeholder="Ej. 9531234567"
                    value={formData.telefono}
                    onChange={(e) => setFormData({ ...formData, telefono: e.target.value })}
                    className="input tabular-nums"
                  />
                </div>

                <div>
                  <label htmlFor="cli-telefono-alt" className="label">Teléfono Alternativo (Opcional)</label>
                  <input
                    id="cli-telefono-alt"
                    type="tel"
                    maxLength={15}
                    placeholder="Ej. 9539876543"
                    value={formData.telefono_alternativo}
                    onChange={(e) =>
                      setFormData({ ...formData, telefono_alternativo: e.target.value })
                    }
                    className="input tabular-nums"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label htmlFor="cli-correo" className="label">Correo Electrónico (Opcional)</label>
                  <input
                    id="cli-correo"
                    type="email"
                    placeholder="Ej. cliente@correo.com"
                    value={formData.correo}
                    onChange={(e) => setFormData({ ...formData, correo: e.target.value })}
                    className="input"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label htmlFor="cli-direccion" className="label">
                    Dirección de Instalación <span className="text-red-500">*</span>
                  </label>
                  <input
                    id="cli-direccion"
                    type="text"
                    required
                    placeholder="Ej. Calle Hidalgo #12, Centro, San Pedro y San Pablo Teposcolula"
                    value={formData.direccion}
                    onChange={(e) => setFormData({ ...formData, direccion: e.target.value })}
                    className="input"
                  />
                </div>

                {esClienteInternet && (
                  <div className="sm:col-span-2">
                    <label htmlFor="cli-clasificacion" className="label">Clasificación de pago (Opcional)</label>
                    <select
                      id="cli-clasificacion"
                      value={formData.clasificacion_cliente}
                      onChange={(e) =>
                        setFormData({ ...formData, clasificacion_cliente: e.target.value })
                      }
                      className="input"
                    >
                      <option value="">Sin especificar</option>
                      <option value="bueno">Bueno</option>
                      <option value="regular">Regular</option>
                      <option value="malo">Malo</option>
                    </select>
                  </div>
                )}
              </div>
            </div>

            {esClienteInternet && (
              <>
                <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
                  <div className="pb-1.5 border-b border-ink-100 flex items-center justify-between gap-2 font-bold text-ink-900">
                    <div className="flex items-center gap-1.5">
                      <Wifi className="w-3.5 h-3.5 text-ink-500" />
                      <span>Plan de Internet Contratado</span>
                    </div>
                    {onAbrirPlanes && (
                      <button
                        type="button"
                        onClick={onAbrirPlanes}
                        className="text-[11px] font-medium text-brand-600 hover:text-brand-700 cursor-pointer"
                      >
                        Administrar planes
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="cli-plan" className="label">Plan IFT Contratado *</label>
                      <select
                        id="cli-plan"
                        value={formData.plan_id}
                        onChange={(e) => {
                          const planId = e.target.value;
                          const plan = planPorId(planId);
                          setFormData({
                            ...formData,
                            plan_id: planId,
                            precio_contratado: plan ? plan.precio : formData.precio_contratado,
                          });
                        }}
                        className="input font-semibold"
                      >
                        {planes.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.nombre} ({p.velocidad_bajada_mbps ?? p.bajada}M /{' '}
                            {p.velocidad_subida_mbps ?? p.subida}M) — ${p.precio} MXN
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label htmlFor="cli-tarifa" className="label">Tarifa Acordada (MXN) *</label>
                      <div className="relative">
                        <span className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-500 font-bold">
                          $
                        </span>
                        <input
                          id="cli-tarifa"
                          type="number"
                          step="0.01"
                          required
                          value={formData.precio_contratado}
                          onChange={(e) =>
                            setFormData({ ...formData, precio_contratado: e.target.value })
                          }
                          className="input pl-7 font-mono font-bold text-ink-900"
                        />
                      </div>
                      {formData.modalidad_cobro === 'diario' && (
                        <p className="mt-1 text-[11px] text-ink-500">
                          Equivale a ${((parseFloat(formData.precio_contratado) || 0) / 30).toFixed(2)}{' '}
                          por día.
                        </p>
                      )}
                    </div>
                  </div>
                </div>

                <div className="p-3.5 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-3">
                  <label className="label font-bold text-ink-900 mb-0">
                    Estado de Instalación / Servicio *
                  </label>

                  {!modoEdicion && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <button
                        type="button"
                        onClick={() => {
                          setFormData({
                            ...formData,
                            estado_instalacion: 'por_instalar',
                            estado: 'pendiente',
                          });
                          if (tabModal === 'equipos') setTabModal('titular');
                        }}
                        className={`p-3 rounded-lg border text-left transition-all cursor-pointer ${
                          formData.estado_instalacion === 'por_instalar'
                            ? 'border-brand-600 bg-brand-50/60 ring-1 ring-brand-500'
                            : 'border-ink-200 bg-white hover:border-ink-300'
                        }`}
                      >
                        <div className="flex items-center gap-2 font-bold text-ink-900">
                          <Wrench className="w-4 h-4 text-amber-600 shrink-0" />
                          <span>Por Instalar (Nuevo Cliente)</span>
                        </div>
                        <p className="text-[11px] text-ink-500 mt-1">
                          Antena, router, Wi-Fi y GPS se capturan al registrar la instalación.
                        </p>
                      </button>

                      <button
                        type="button"
                        onClick={() =>
                          setFormData({
                            ...formData,
                            estado_instalacion: 'activo',
                            estado: 'activo',
                          })
                        }
                        className={`p-3 rounded-lg border text-left transition-all cursor-pointer ${
                          formData.estado_instalacion === 'activo'
                            ? 'border-brand-600 bg-brand-50/60 ring-1 ring-brand-500'
                            : 'border-ink-200 bg-white hover:border-ink-300'
                        }`}
                      >
                        <div className="flex items-center gap-2 font-bold text-ink-900">
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                          <span>Ya Instalado / Activo en Router</span>
                        </div>
                        <p className="text-[11px] text-ink-500 mt-1">
                          Puedes capturar equipos aquí o vincularlos desde Instalaciones (sin descontar stock).
                        </p>
                      </button>
                    </div>
                  )}

                  {(formData.estado_instalacion === 'activo' || modoEdicion) && (
                    <div className="p-3 bg-white rounded-lg border border-ink-200 space-y-3">
                      <div className="flex items-center justify-between gap-2 pb-1 border-b border-ink-100">
                        <div className="font-semibold text-ink-800 text-[11px] flex items-center gap-1.5">
                          <Server className="w-3.5 h-3.5 text-brand-600" />
                          <span>Parámetros de Red y MikroTik</span>
                        </div>
                        {!mostrarCamposPppoe && (
                          <button
                            type="button"
                            onClick={cargarEquiposRouter}
                            disabled={cargandoEquiposRouter}
                            className="text-[11px] font-medium text-brand-600 hover:text-brand-700 inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                          >
                            <RefreshCw className={`w-3 h-3 ${cargandoEquiposRouter ? 'animate-spin' : ''}`} />
                            <span>Detectar en router</span>
                          </button>
                        )}
                      </div>

                      {panelEquiposRouter && !mostrarCamposPppoe && (
                        <div className="rounded-lg border border-ink-200 bg-ink-50/60 p-2.5 space-y-2">
                          <div className="flex items-center justify-between gap-2 text-[11px]">
                            <span className="font-medium text-ink-700">Equipos detectados en el router</span>
                            <button
                              type="button"
                              onClick={() => setPanelEquiposRouter(false)}
                              className="text-ink-500 hover:text-ink-800 font-medium cursor-pointer"
                            >
                              Cerrar
                            </button>
                          </div>

                          {cargandoEquiposRouter ? (
                            <p className="text-[11px] text-ink-500 py-1">Consultando equipos conectados...</p>
                          ) : errorEquiposRouter ? (
                            <p className="text-[11px] text-red-600 py-1">{errorEquiposRouter}</p>
                          ) : equiposRouter.length === 0 ? (
                            <p className="text-[11px] text-ink-500 py-1">No se detectaron equipos en el router.</p>
                          ) : (
                            <div className="max-h-44 overflow-y-auto divide-y divide-ink-200/70 bg-white rounded-md border border-ink-200">
                              {equiposRouter.map((d) => (
                                  <div
                                    key={`${d.ip}-${d.mac}`}
                                    className="flex items-center justify-between gap-2 px-2.5 py-2 text-[11px]"
                                  >
                                    <div className="min-w-0">
                                      <div className="flex items-center gap-1.5">
                                        <span className="font-medium text-ink-900 truncate">
                                          {d.hostname || d.comentario || 'Equipo sin nombre'}
                                        </span>
                                        <span className="font-mono text-[10px] text-ink-500 uppercase">
                                          {d.origen}
                                        </span>
                                      </div>
                                      <div className="font-mono text-[11px] text-ink-600 tabular truncate">
                                        {d.ip} · {d.mac}
                                      </div>
                                    </div>
                                    {d.es_infraestructura ? (
                                      <span className="text-[10px] text-ink-500 shrink-0">Infraestructura</span>
                                    ) : d.registrado ? (
                                      <span className="text-[10px] text-ink-500 shrink-0 truncate max-w-32">
                                        Asignado ({d.cliente_nombre})
                                      </span>
                                    ) : (
                                      <button
                                        type="button"
                                        onClick={() => {
                                          setFormData((prev) => ({
                                            ...prev,
                                            ip_asignada: d.ip,
                                            antena_mac: d.mac,
                                          }));
                                          setPanelEquiposRouter(false);
                                        }}
                                        className="px-2.5 py-1 rounded-md bg-side-900 hover:bg-side-800 text-white text-[11px] font-medium cursor-pointer shrink-0 transition-colors"
                                      >
                                        Usar
                                      </button>
                                    )}
                                  </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label htmlFor="cli-tipo-conexion" className="label">Tipo de Conexión</label>
                          <select
                            id="cli-tipo-conexion"
                            value={formData.tipo_conexion}
                            onChange={(e) =>
                              setFormData({ ...formData, tipo_conexion: e.target.value })
                            }
                            className="input font-semibold"
                          >
                            {MODOS_CONEXION_CLIENTE.map((m) => (
                              <option key={m.value} value={m.value}>
                                {m.label}
                              </option>
                            ))}
                          </select>
                          {formData.tipo_conexion === 'auto' && (
                            <p className="text-[11px] text-ink-500 mt-1">
                              {routerDeSector
                                ? `Router ${routerDeSector.nombre}: ${etiquetaModoControl(routerDeSector.modo_control, true)}`
                                : 'Usará la configuración del router asignado al sector.'}
                            </p>
                          )}
                        </div>

                        <div>
                          <label htmlFor="cli-sector" className="label">Sector / Antena AP</label>
                          <select
                            id="cli-sector"
                            value={formData.sector_id}
                            onChange={(e) =>
                              setFormData({ ...formData, sector_id: e.target.value })
                            }
                            className="input"
                          >
                            <option value="">-- Sin sector asignado --</option>
                            {sectores.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.nombre}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className={mostrarAmarreArp && !mostrarCamposPppoe ? '' : 'sm:col-span-2'}>
                          <label htmlFor="cli-ip" className="label">
                            {mostrarCamposPppoe
                              ? 'IP Fija Remota (opcional para PPPoE)'
                              : `Dirección IP Asignada (${etiquetaModoControl(modoEfectivo, true)})`}
                          </label>
                          <input
                            id="cli-ip"
                            type="text"
                            placeholder={
                              catalogos.siguiente_ip
                                ? `ej. ${catalogos.siguiente_ip}`
                                : '192.168.88.50'
                            }
                            value={formData.ip_asignada}
                            onChange={(e) =>
                              setFormData({ ...formData, ip_asignada: e.target.value })
                            }
                            className="input font-mono text-xs bg-white"
                          />
                        </div>

                        {mostrarAmarreArp && !mostrarCamposPppoe && (
                          <div>
                            <label htmlFor="cli-mac-arp" className="label">MAC del Equipo (Amarre ARP)</label>
                            <input
                              id="cli-mac-arp"
                              type="text"
                              placeholder="AA:BB:CC:DD:EE:FF"
                              value={formData.antena_mac}
                              onChange={(e) =>
                                setFormData({ ...formData, antena_mac: e.target.value })
                              }
                              className="input font-mono text-xs uppercase bg-white"
                            />
                          </div>
                        )}

                        {mostrarCamposPppoe && (
                          <>
                            <div>
                              <label htmlFor="cli-pppoe-user" className="label">Usuario PPPoE</label>
                              <input
                                id="cli-pppoe-user"
                                type="text"
                                value={formData.pppoe_usuario}
                                onChange={(e) =>
                                  setFormData({ ...formData, pppoe_usuario: e.target.value })
                                }
                                placeholder="usuario_ppp"
                                className="input font-mono"
                              />
                            </div>
                            <div>
                              <label htmlFor="cli-pppoe-pass" className="label">
                                {modoEdicion ? 'Nueva Contraseña PPPoE (opcional)' : 'Contraseña PPPoE'}
                              </label>
                              <input
                                id="cli-pppoe-pass"
                                type="text"
                                value={formData.pppoe_password}
                                onChange={(e) =>
                                  setFormData({ ...formData, pppoe_password: e.target.value })
                                }
                                placeholder={
                                  modoEdicion ? 'Dejar vacío para conservar' : 'Clave secret'
                                }
                                className="input font-mono"
                              />
                            </div>
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {tabModal === 'cobranza' && esClienteInternet && (
          <div className="space-y-3.5">
            <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
              <div className="pb-1.5 border-b border-ink-100 flex items-center gap-1.5 font-bold text-ink-900">
                <DollarSign className="w-3.5 h-3.5 text-ink-500" />
                <span>Ciclo de Facturación y Cobro</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">Fecha de Instalación / Inicio *</label>
                  <input
                    type="date"
                    required
                    value={formData.fecha_instalacion}
                    onChange={(e) =>
                      setFormData({ ...formData, fecha_instalacion: e.target.value })
                    }
                    className="input font-mono"
                  />
                </div>

                <div>
                  <label className="label">Modalidad de Cobro *</label>
                  <select
                    value={formData.modalidad_cobro}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        modalidad_cobro: e.target.value,
                        mes_gratis: e.target.value === 'mensual',
                      })
                    }
                    className="input font-semibold"
                  >
                    <option value="mensual">Mensual Anticipado</option>
                    <option value="diario">Cobro por Día (Prorrateado)</option>
                  </select>
                </div>

                {modoEdicion && formData.modalidad_cobro === 'mensual' && (
                  <>
                    <div>
                      <label className="label">Día de Corte Mensual (1 al 28)</label>
                      <input
                        type="number"
                        min="1"
                        max="28"
                        value={formData.dia_pago}
                        onChange={(e) => setFormData({ ...formData, dia_pago: e.target.value })}
                        className="input tabular-nums"
                      />
                    </div>
                    <div>
                      <label className="label">Fecha de Vencimiento Actual</label>
                      <input
                        type="date"
                        value={formData.fecha_vencimiento}
                        onChange={(e) =>
                          setFormData({ ...formData, fecha_vencimiento: e.target.value })
                        }
                        className="input font-mono tabular-nums"
                      />
                    </div>
                  </>
                )}
              </div>

              {formData.modalidad_cobro === 'mensual' && (
                <div className="p-3 bg-emerald-50/60 rounded-lg border border-emerald-200/80">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-emerald-900 text-xs">
                      Ciclo Mensual Automático
                    </span>
                    <label className="flex items-center gap-2 cursor-pointer text-xs font-semibold text-emerald-900">
                      <input
                        type="checkbox"
                        checked={formData.mes_gratis}
                        onChange={(e) =>
                          setFormData({ ...formData, mes_gratis: e.target.checked })
                        }
                        className="rounded text-brand-600 focus:ring-brand-500 h-4 w-4"
                      />
                      <span>Primer mes gratis</span>
                    </label>
                  </div>
                </div>
              )}

              {formData.modalidad_cobro === 'diario' && (
                <div className="p-3 bg-brand-50/60 rounded-lg border border-brand-200/80 space-y-3">
                  <div>
                    <label className="label text-brand-900">Día en que se hace el corte *</label>
                    <input
                      type="date"
                      required
                      min={formData.fecha_instalacion}
                      value={formData.fecha_vencimiento}
                      onChange={(e) => {
                        const nuevaCorte = e.target.value;
                        const diasCalc = contarDiasEntreISO(
                          formData.fecha_instalacion,
                          nuevaCorte,
                          formData.dias_semana
                        );
                        setFormData({
                          ...formData,
                          fecha_vencimiento: nuevaCorte,
                          dias_contratados: diasCalc,
                        });
                      }}
                      className="input font-mono bg-white"
                    />
                    <p className="mt-1 text-[11px] text-brand-800">
                      {diasContratadosCalculados} día
                      {diasContratadosCalculados === 1 ? '' : 's'} calculados — Total proporcional:{' '}
                      <strong className="font-mono text-ink-900">
                        ${montoProporcionalDias.toFixed(2)} MXN
                      </strong>
                    </p>
                  </div>

                  <div>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1.5 mb-1.5">
                      <label className="label mb-0 text-brand-900">
                        Días de servicio de la semana
                      </label>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setFormData((prev) => ({ ...prev, dias_semana: [] }))}
                          className={`rounded-md px-2 py-0.5 text-[10px] font-semibold border transition cursor-pointer ${
                            formData.dias_semana.length === 0
                              ? 'border-ink-800 bg-ink-800 text-white'
                              : 'border-ink-200 bg-white text-ink-600 hover:bg-ink-100'
                          }`}
                        >
                          Todos
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setFormData((prev) => ({ ...prev, dias_semana: [5, 6, 7] }))
                          }
                          className={`rounded-md px-2 py-0.5 text-[10px] font-semibold border transition cursor-pointer ${
                            JSON.stringify(formData.dias_semana) === JSON.stringify([5, 6, 7])
                              ? 'border-brand-600 bg-brand-600 text-white'
                              : 'border-ink-200 bg-white text-ink-600 hover:bg-ink-100'
                          }`}
                        >
                          Vie-Dom
                        </button>
                        <button
                          type="button"
                          onClick={() => setFormData((prev) => ({ ...prev, dias_semana: [6, 7] }))}
                          className={`rounded-md px-2 py-0.5 text-[10px] font-semibold border transition cursor-pointer ${
                            JSON.stringify(formData.dias_semana) === JSON.stringify([6, 7])
                              ? 'border-brand-600 bg-brand-600 text-white'
                              : 'border-ink-200 bg-white text-ink-600 hover:bg-ink-100'
                          }`}
                        >
                          Sáb-Dom
                        </button>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {DIAS_SERVICIO.map((dia) => {
                        const activo = formData.dias_semana.includes(dia.id);
                        return (
                          <button
                            key={dia.id}
                            type="button"
                            onClick={() => toggleDiaServicio(dia.id)}
                            className={`rounded-md border px-2.5 py-1 text-xs font-semibold transition cursor-pointer ${
                              activo
                                ? 'border-brand-600 bg-brand-600 text-white'
                                : 'border-ink-200 bg-white text-ink-600 hover:border-brand-400'
                            }`}
                          >
                            {dia.corto}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {tabModal === 'equipos' && esClienteInternet && (
          <div className="space-y-3.5">
            <div className="p-3.5 bg-ink-50/60 rounded-lg border border-ink-200/70 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-1.5 border-b border-ink-200/60 gap-2">
                <div className="flex items-center gap-1.5 font-bold text-ink-900">
                  <MapPin className="w-3.5 h-3.5 text-ink-500" />
                  <span>Geolocalización GPS</span>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      obtenerUbicacionNavegador({
                        setObteniendoGps,
                        setGpsMensaje,
                        onCoordenadas: (latitud, longitud) =>
                          setFormData((prev) => ({ ...prev, latitud, longitud })),
                      })
                    }
                    disabled={obteniendoGps}
                    className="btn btn-secondary py-1 px-2 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                    title="Usa el GPS del navegador del dispositivo"
                  >
                    <Compass
                      className={`w-3.5 h-3.5 text-brand-600 ${obteniendoGps ? 'animate-spin' : ''}`}
                    />
                    <span>{obteniendoGps ? 'Buscando...' : 'GPS Actual'}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => pegarCoordenadasDesdePortapapeles(setFormData, setGpsMensaje)}
                    className="btn btn-ghost py-1 px-2 text-[11px] inline-flex items-center gap-1 border border-ink-200 bg-white cursor-pointer"
                    title="Pega coordenadas copiadas de Google Maps"
                  >
                    <Copy className="w-3.5 h-3.5 text-brand-600" />
                    <span>Pegar Google Maps</span>
                  </button>
                </div>
              </div>

              {gpsMensaje && (
                <div className="p-2 bg-brand-50 border border-brand-200 rounded-lg text-[11px] text-brand-800 font-medium flex items-center gap-2">
                  <MapPin className="w-3.5 h-3.5 text-brand-600 shrink-0" />
                  <span>{gpsMensaje}</span>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">Latitud Satelital</label>
                  <input
                    type="text"
                    placeholder="17.6978000"
                    value={formData.latitud}
                    onChange={(e) =>
                      manejarCambioCoordenada('latitud', e.target.value, setFormData, setGpsMensaje)
                    }
                    className="input font-mono text-xs bg-white"
                  />
                </div>
                <div>
                  <label className="label">Longitud Satelital</label>
                  <input
                    type="text"
                    placeholder="-97.4691000"
                    value={formData.longitud}
                    onChange={(e) =>
                      manejarCambioCoordenada('longitud', e.target.value, setFormData, setGpsMensaje)
                    }
                    className="input font-mono text-xs bg-white"
                  />
                </div>
              </div>
            </div>

            <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
              <div className="pb-1.5 border-b border-ink-100 flex items-center gap-1.5 font-bold text-ink-900">
                <Radio className="w-3.5 h-3.5 text-ink-500" />
                <span>Antena CPE / Equipo Receptor</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="label">Modelo de Antena / CPE</label>
                  <input
                    type="text"
                    value={formData.antena_modelo}
                    onChange={(e) => setFormData({ ...formData, antena_modelo: e.target.value })}
                    placeholder="Ej. LiteBeam 5AC / NanoStation M5"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">IP de Gestión Antena</label>
                  <input
                    type="text"
                    value={formData.antena_ip}
                    onChange={(e) => setFormData({ ...formData, antena_ip: e.target.value })}
                    placeholder="192.168.1.20"
                    className="input font-mono"
                  />
                </div>
                <div>
                  <label className="label">MAC de la Antena</label>
                  <input
                    type="text"
                    value={formData.antena_mac}
                    onChange={(e) => setFormData({ ...formData, antena_mac: e.target.value })}
                    placeholder="00:15:6D:..."
                    className="input font-mono uppercase"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 border-t border-ink-100">
                <div>
                  <label className="label">Usuario de la Antena</label>
                  <input
                    type="text"
                    value={formData.antena_user}
                    onChange={(e) => setFormData({ ...formData, antena_user: e.target.value })}
                    placeholder="ubnt / admin"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Contraseña de la Antena</label>
                  <input
                    type="text"
                    value={formData.antena_pass}
                    onChange={(e) => setFormData({ ...formData, antena_pass: e.target.value })}
                    placeholder="Clave de gestión"
                    className="input"
                  />
                </div>
              </div>
            </div>

            <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
              <div className="pb-1.5 border-b border-ink-100 flex items-center gap-1.5 font-bold text-ink-900">
                <Server className="w-3.5 h-3.5 text-ink-500" />
                <span>Router Wi-Fi Domicilio</span>
              </div>

              <div>
                <label className="label">Modelo o Marca del Router</label>
                <input
                  type="text"
                  value={formData.router_modelo}
                  onChange={(e) => setFormData({ ...formData, router_modelo: e.target.value })}
                  placeholder="Ej. Huawei EG8145V5 / TP-Link WR840N"
                  className="input"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div>
                  <label className="label">Red / Usuario de Fábrica (Etiqueta)</label>
                  <input
                    type="text"
                    value={formData.router_user_default}
                    onChange={(e) =>
                      setFormData({ ...formData, router_user_default: e.target.value })
                    }
                    placeholder="admin / TP-Link_A1B2"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Contraseña de Fábrica (Etiqueta)</label>
                  <input
                    type="text"
                    value={formData.router_pass_default}
                    onChange={(e) =>
                      setFormData({ ...formData, router_pass_default: e.target.value })
                    }
                    placeholder="admin o clave de etiqueta"
                    className="input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 border-t border-ink-100">
                <div>
                  <label className="label">Usuario Admin Modificado (Gestión ISP)</label>
                  <input
                    type="text"
                    value={formData.router_user_custom}
                    onChange={(e) =>
                      setFormData({ ...formData, router_user_custom: e.target.value })
                    }
                    placeholder="soporte_tsee"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Contraseña Admin Modificada</label>
                  <input
                    type="text"
                    value={formData.router_pass_custom}
                    onChange={(e) =>
                      setFormData({ ...formData, router_pass_custom: e.target.value })
                    }
                    placeholder="Clave técnica personalizada"
                    className="input"
                  />
                </div>
              </div>
            </div>

            <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
              <div className="pb-1.5 border-b border-ink-100 flex items-center gap-1.5 font-bold text-ink-900">
                <Wifi className="w-3.5 h-3.5 text-ink-500" />
                <span>Red Wi-Fi del Cliente y Acceso al Portal</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">Nombre de Red Wi-Fi (SSID)</label>
                  <input
                    type="text"
                    value={formData.wifi_ssid}
                    onChange={(e) => setFormData({ ...formData, wifi_ssid: e.target.value })}
                    placeholder="Ej. TSEE_Familia_Perez"
                    className="input font-medium"
                  />
                </div>
                <div>
                  <label className="label">Contraseña de Red Wi-Fi</label>
                  <input
                    type="text"
                    value={formData.wifi_password}
                    onChange={(e) => setFormData({ ...formData, wifi_password: e.target.value })}
                    placeholder="Clave de red inalámbrica"
                    className="input font-medium"
                  />
                </div>
              </div>

              <div className="pt-2 border-t border-ink-100">
                <div className="flex items-center justify-between mb-1">
                  <label className="label mb-0 flex items-center gap-1.5">
                    <Globe className="w-3.5 h-3.5 text-ink-500" />
                    <span>Contraseña del Portal (/portal)</span>
                  </label>
                  <button
                    type="button"
                    onClick={generarClavePortal}
                    className="text-[11px] font-semibold text-brand-600 hover:text-brand-700 cursor-pointer"
                  >
                    Generar clave aleatoria
                  </button>
                </div>
                <input
                  type="text"
                  value={formData.portal_password}
                  onChange={(e) => setFormData({ ...formData, portal_password: e.target.value })}
                  placeholder="Dejar vacía para permitir consulta por teléfono sin contraseña"
                  className="input"
                />
              </div>
            </div>
          </div>
        )}
      </form>
    </Modal>
  );
}
