// Asistente para registrar una nueva instalacion, material y firma digital.
import React, { useState, useEffect, useRef } from 'react';
import {
  Wrench,
  Radio,
  Wifi,
  MapPin,
  Compass,
  Copy,
  ArrowRight,
  ArrowLeft,
  Check,
  CheckCircle2,
  Loader2,
  ScanBarcode,
} from 'lucide-react';
import api from '../../services/api';
import { Modal, AlertBanner, SelectorClienteAsync } from '../ui';
import EscanerCodigoBarras from '../inventario/EscanerCodigoBarras';
import {
  obtenerUbicacionNavegador,
  manejarCambioCoordenada,
  pegarCoordenadasDesdePortapapeles,
} from '../../utils/gps';
import {
  MODOS_CONEXION_CLIENTE,
  etiquetaModoControl,
  etiquetaTipoConexion,
  resolverModoEfectivoCliente,
} from '../../utils/modosRouter';

// Asistente de 4 pasos para registrar una instalación con equipos, material, IP y GPS.
export default function ModalNuevaInstalacion({
  planes,
  tecnicos,
  productos,
  sectores,
  vales = [],
  stockTecnicos = [],
  onClose,
  onGuardado,
  clienteInicialId = '',
  origenInicial = 'auto',
}) {
  const [paso, setPaso] = useState(1);
  const [guardando, setGuardando] = useState(false);
  const [errorModal, setErrorModal] = useState('');

  const [clienteId, setClienteId] = useState(clienteInicialId ? String(clienteInicialId) : '');
  const [clienteSeleccionado, setClienteSeleccionado] = useState(null);
  const [planId, setPlanId] = useState('');
  const [tecnicoId, setTecnicoId] = useState(tecnicos[0]?.id || '');
  const [fechaProgramada, setFechaProgramada] = useState(new Date().toISOString().split('T')[0]);
  const [costoManoObra, setCostoManoObra] = useState('0.00');
  const [observaciones, setObservaciones] = useState('');
  const [antenaProductoId, setAntenaProductoId] = useState('');
  const [antenaModeloManual, setAntenaModeloManual] = useState('');
  const [antenaSerie, setAntenaSerie] = useState('');
  const [antenaMac, setAntenaMac] = useState('');
  const [antenaIp, setAntenaIp] = useState('');
  const [antenaUser, setAntenaUser] = useState('');
  const [antenaPass, setAntenaPass] = useState('');
  const [routerProductoId, setRouterProductoId] = useState('');
  const [routerModeloManual, setRouterModeloManual] = useState('');
  const [routerSerie, setRouterSerie] = useState('');
  const [routerMac, setRouterMac] = useState('');
  const [routerUserCustom, setRouterUserCustom] = useState('');
  const [routerPassCustom, setRouterPassCustom] = useState('');
  const [wifiSsid, setWifiSsid] = useState('');
  const [wifiPassword, setWifiPassword] = useState('');
  const [coordenadas, setCoordenadas] = useState({ latitud: '', longitud: '' });
  const [obteniendoGps, setObteniendoGps] = useState(false);
  const [gpsMensaje, setGpsMensaje] = useState('');
  const [cableProductoId, setCableProductoId] = useState('');
  const [cableMetros, setCableMetros] = useState(origenInicial === 'sin_stock' ? '0' : '20');
  const [conectoresProductoId, setConectoresProductoId] = useState('');
  const [conectoresCant, setConectoresCant] = useState(origenInicial === 'sin_stock' ? '0' : '2');
  const [ipAsignada, setIpAsignada] = useState('');
  const [sectorId, setSectorId] = useState('');
  const [tipoConexion, setTipoConexion] = useState('auto');
  const [pppoeUsuario, setPppoeUsuario] = useState('');
  const [pppoePassword, setPppoePassword] = useState('');
  const [origenMaterial, setOrigenMaterial] = useState(origenInicial || 'auto');
  const [routers, setRouters] = useState([]);
  const [campoEscaneo, setCampoEscaneo] = useState(null);

  const formatearMacEscaneada = (raw) => {
    const limpio = String(raw || '').replace(/[^a-fA-F0-9]/g, '').toUpperCase();
    if (limpio.length === 12) {
      return limpio.match(/.{1,2}/g).join(':');
    }
    return String(raw || '').trim();
  };

  const handleCodigoInstalacion = (codigo) => {
    const val = String(codigo || '').trim();
    if (!val || !campoEscaneo) return;
    if (campoEscaneo === 'antena_serie') setAntenaSerie(val);
    else if (campoEscaneo === 'antena_mac') setAntenaMac(formatearMacEscaneada(val));
    else if (campoEscaneo === 'router_serie') setRouterSerie(val);
    else if (campoEscaneo === 'router_mac') setRouterMac(formatearMacEscaneada(val));
  };

  const stockCamionetaTecnico = stockTecnicos.filter(
    (s) => String(s.tecnico_id) === String(tecnicoId) && parseFloat(s.cantidad || 0) > 0
  );

  const valesActivosTecnico = vales.filter(
    (v) => String(v.tecnico_id) === String(tecnicoId) && v.estado === 'pendiente'
  );

  const disponibleEnCamioneta = {};
  for (const s of stockCamionetaTecnico) {
    const cant = parseFloat(s.cantidad) || 0;
    if (cant > 0) {
      disponibleEnCamioneta[s.producto_id] = (disponibleEnCamioneta[s.producto_id] || 0) + cant;
    }
  }
  for (const vale of valesActivosTecnico) {
    for (const d of vale.detalles || []) {
      const disp = Math.max(
        0,
        (parseFloat(d.cantidad_entregada) || 0) - (parseFloat(d.cantidad_utilizada) || 0)
      );
      if (disp > 0) {
        disponibleEnCamioneta[d.producto_id] = (disponibleEnCamioneta[d.producto_id] || 0) + disp;
      }
    }
  }

  const ordenarPorOrigen = (a, b) =>
    (disponibleEnCamioneta[b.id] || 0) - (disponibleEnCamioneta[a.id] || 0);

  const estaDisponibleEnOrigen = (p) => {
    if (origenMaterial === 'sin_stock') return true;
    const enCam = disponibleEnCamioneta[p.id] || 0;
    const enBod = parseFloat(p.stock_actual) || 0;
    if (origenMaterial === 'bodega') return enBod > 0;
    if (origenMaterial === 'camioneta') return enCam > 0;
    return enBod > 0 || enCam > 0;
  };

  const antenasStock = productos
    .filter((p) => p.categoria === 'antena' && estaDisponibleEnOrigen(p))
    .sort(ordenarPorOrigen);
  const routersStock = productos
    .filter((p) => p.categoria === 'router' && estaDisponibleEnOrigen(p))
    .sort(ordenarPorOrigen);
  const cablesStock = productos
    .filter((p) => p.categoria === 'cable')
    .sort(ordenarPorOrigen);
  const conectoresStock = productos
    .filter((p) => p.categoria === 'conector')
    .sort(ordenarPorOrigen);

  const stockPreferidoRef = useRef({
    cablesStock,
    conectoresStock,
    disponibleEnCamioneta,
    cableProductoId,
    conectoresProductoId,
  });
  useEffect(() => {
    stockPreferidoRef.current = {
      cablesStock,
      conectoresStock,
      disponibleEnCamioneta,
      cableProductoId,
      conectoresProductoId,
    };
  });

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      const {
        cablesStock: cablesCur,
        conectoresStock: conectoresCur,
        disponibleEnCamioneta: dispCamCur,
        cableProductoId: cableIdCur,
        conectoresProductoId: conIdCur,
      } = stockPreferidoRef.current;
      const preferirCamioneta = origenMaterial !== 'bodega';
      const cableEnCam = preferirCamioneta
        ? cablesCur.find((p) => (dispCamCur[p.id] || 0) > 0)
        : null;
      const cablePreferido =
        cableEnCam ||
        cablesCur.find((p) => parseFloat(p.stock_actual || 0) > 0) ||
        cablesCur[0];
      if (cablePreferido && (!cableIdCur || cableEnCam || origenMaterial === 'bodega')) {
        const targetId = String(cablePreferido.id);
        if (cableIdCur !== targetId) {
          setCableProductoId(targetId);
        }
      }
      const conectorEnCam = preferirCamioneta
        ? conectoresCur.find((p) => (dispCamCur[p.id] || 0) > 0)
        : null;
      const conectorPreferido =
        conectorEnCam ||
        conectoresCur.find((p) => parseFloat(p.stock_actual || 0) > 0) ||
        conectoresCur[0];
      if (
        conectorPreferido &&
        (!conIdCur || conectorEnCam || origenMaterial === 'bodega')
      ) {
        const targetId = String(conectorPreferido.id);
        if (conIdCur !== targetId) {
          setConectoresProductoId(targetId);
        }
      }
    });
    return () => {
      activo = false;
    };
  }, [tecnicoId, origenMaterial, productos, vales, stockTecnicos]);

  useEffect(() => {
    api
      .get('/clientes/aux/catalogos')
      .then((res) => {
        if (res.data?.siguiente_ip) {
          setIpAsignada((prev) => prev || res.data.siguiente_ip);
        }
      })
      .catch(() => {});
    api
      .get('/routers')
      .then((res) => setRouters(res.data || []))
      .catch(() => {});
  }, []);

  // Precarga el plan, IP, sector y datos de red que ya tenga registrados el cliente elegido.
  const seleccionarCliente = (cli) => {
    setClienteSeleccionado(cli || null);
    if (!cli) {
      setClienteId('');
      return;
    }
    setClienteId(String(cli.id));
    if (cli.plan_id) setPlanId(String(cli.plan_id));
    if (cli.ip_asignada) setIpAsignada(String(cli.ip_asignada));
    if (cli.sector_id) setSectorId(String(cli.sector_id));
    setTipoConexion(cli.tipo_conexion || 'auto');
    if (cli.pppoe_usuario) setPppoeUsuario(cli.pppoe_usuario);
    if (cli.antena_ip) setAntenaIp(cli.antena_ip);
    if (cli.antena_mac) setAntenaMac(cli.antena_mac);
    if (cli.antena_user) setAntenaUser(cli.antena_user);
    if (cli.antena_modelo) setAntenaModeloManual(cli.antena_modelo);
    if (cli.router_modelo) setRouterModeloManual(cli.router_modelo);
    if (cli.router_user_custom) setRouterUserCustom(cli.router_user_custom);
    if (cli.wifi_ssid) setWifiSsid(cli.wifi_ssid);
    if (cli.latitud != null && cli.longitud != null) {
      setCoordenadas({ latitud: String(cli.latitud), longitud: String(cli.longitud) });
    }
  };

  useEffect(() => {
    let activo = true;
    const idStr = clienteInicialId ? String(clienteInicialId) : '';
    queueMicrotask(() => {
      if (!activo) return;
      setClienteId(idStr);
      if (!idStr) {
        setClienteSeleccionado(null);
      }
    });
    return () => {
      activo = false;
    };
  }, [clienteInicialId]);

  useEffect(() => {
    if (!origenInicial) return;
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      setOrigenMaterial(origenInicial);
      if (origenInicial === 'sin_stock') {
        setCableMetros('0');
        setConectoresCant('0');
      }
    });
    return () => {
      activo = false;
    };
  }, [origenInicial]);
  const planSeleccionado = planes.find((p) => String(p.id) === String(planId));
  const tecnicoSeleccionado = tecnicos.find((t) => String(t.id) === String(tecnicoId));
  const sectorSeleccionado = sectores.find((s) => String(s.id) === String(sectorId));
  const routerDeSector = routers.find(
    (r) => String(r.id) === String(sectorSeleccionado?.router_id)
  );
  const modoEfectivo = resolverModoEfectivoCliente(tipoConexion, routerDeSector);
  const esModoPppoe = modoEfectivo === 'pppoe';

  const antenaSeleccionada = productos.find((p) => String(p.id) === String(antenaProductoId));
  const routerSeleccionado = productos.find((p) => String(p.id) === String(routerProductoId));
  const cableSeleccionado = productos.find((p) => String(p.id) === String(cableProductoId));
  const conectorSeleccionado = productos.find(
    (p) => String(p.id) === String(conectoresProductoId)
  );

  const etiquetaStockEquipo = (prod) => {
    if (origenMaterial === 'sin_stock') return 'Sin descuento';
    const enCam = disponibleEnCamioneta[prod.id] || 0;
    const enBodega = parseFloat(prod.stock_actual) || 0;
    if (origenMaterial === 'bodega') return `Bodega: ${enBodega}`;
    if (origenMaterial === 'camioneta') return `En camioneta: ${enCam}`;
    return enCam > 0 ? `En camioneta: ${enCam} · Bodega: ${enBodega}` : `Bodega: ${enBodega}`;
  };

  // Ajusta de dónde se descontará el material (camioneta, bodega o sin descuento) y limpia equipos no disponibles.
  const cambiarOrigenMaterial = (nuevoOrigen) => {
    const anterior = origenMaterial;
    setOrigenMaterial(nuevoOrigen);
    if (nuevoOrigen === 'sin_stock') {
      setCableMetros('0');
      setConectoresCant('0');
      return;
    }
    if (anterior === 'sin_stock') {
      if (cableMetros === '0') setCableMetros('20');
      if (conectoresCant === '0') setConectoresCant('2');
    }
    const validarLista = (prodId, lista) => {
      if (!prodId) return '';
      const p = lista.find((x) => String(x.id) === String(prodId));
      if (!p) return prodId;
      const enCam = disponibleEnCamioneta[p.id] || 0;
      const enBod = parseFloat(p.stock_actual) || 0;
      if (nuevoOrigen === 'bodega' && enBod <= 0) return '';
      if (nuevoOrigen === 'camioneta' && enCam <= 0) return '';
      return prodId;
    };
    setAntenaProductoId((prev) => validarLista(prev, productos));
    setRouterProductoId((prev) => validarLista(prev, productos));
  };

  // Valida los datos obligatorios del paso actual antes de avanzar al siguiente.
  const avanzarPaso = () => {
    setErrorModal('');
    if (paso === 1 && !clienteId) {
      setErrorModal('Debes seleccionar un cliente para la instalación.');
      return;
    }
    if (
      paso === 2 &&
      !antenaProductoId &&
      !routerProductoId &&
      !antenaModeloManual.trim() &&
      !routerModeloManual.trim()
    ) {
      setErrorModal(
        'Selecciona o escribe al menos un equipo (Antena o Router) para vincular al cliente.'
      );
      return;
    }
    setPaso((p) => Math.min(4, p + 1));
  };

  const retrocederPaso = () => {
    setErrorModal('');
    setPaso((p) => Math.max(1, p - 1));
  };

  // Envía la orden de instalación completa al servidor para activar al cliente y descontar inventario.
  const completarInstalacion = async () => {
    setGuardando(true);
    setErrorModal('');

    const latNum =
      coordenadas.latitud !== '' && !isNaN(parseFloat(coordenadas.latitud))
        ? parseFloat(coordenadas.latitud)
        : null;
    const lonNum =
      coordenadas.longitud !== '' && !isNaN(parseFloat(coordenadas.longitud))
        ? parseFloat(coordenadas.longitud)
        : null;

    const payload = {
      cliente_id: parseInt(clienteId, 10),
      tecnico_id: tecnicoId ? parseInt(tecnicoId, 10) : null,
      fecha_programada: fechaProgramada,
      costo_mano_obra: parseFloat(costoManoObra) || 0,
      observaciones: observaciones.trim() || 'Instalación de servicio de internet',
      plan_id: planId ? parseInt(planId, 10) : null,
      antena_producto_id: antenaProductoId ? parseInt(antenaProductoId, 10) : null,
      antena_modelo_manual: !antenaProductoId ? antenaModeloManual.trim() || null : null,
      antena_serie: antenaSerie.trim() || null,
      antena_mac: antenaMac.trim() || null,
      antena_ip: antenaIp.trim() || null,
      antena_user: antenaUser.trim() || null,
      antena_pass: antenaPass.trim() || null,
      router_producto_id: routerProductoId ? parseInt(routerProductoId, 10) : null,
      router_modelo_manual: !routerProductoId ? routerModeloManual.trim() || null : null,
      router_serie: routerSerie.trim() || null,
      router_mac: routerMac.trim() || null,
      router_user_custom: routerUserCustom.trim() || null,
      router_pass_custom: routerPassCustom.trim() || null,
      wifi_ssid: wifiSsid.trim() || null,
      wifi_password: wifiPassword.trim() || null,
      latitud: latNum,
      longitud: lonNum,
      cable_producto_id:
        origenMaterial !== 'sin_stock' && cableProductoId && parseFloat(cableMetros) > 0
          ? parseInt(cableProductoId, 10)
          : null,
      cable_metros: origenMaterial !== 'sin_stock' ? parseFloat(cableMetros) || null : null,
      conectores_producto_id:
        origenMaterial !== 'sin_stock' && conectoresProductoId && parseFloat(conectoresCant) > 0
          ? parseInt(conectoresProductoId, 10)
          : null,
      conectores_cant: origenMaterial !== 'sin_stock' ? parseFloat(conectoresCant) || null : null,
      ip_asignada: ipAsignada.trim() || null,
      sector_id: sectorId ? parseInt(sectorId, 10) : null,
      tipo_conexion: tipoConexion,
      pppoe_usuario: pppoeUsuario.trim() || null,
      pppoe_password: pppoePassword.trim() || null,
      origen_material: origenMaterial,
    };

    try {
      const res = await api.post('/ordenes/instalacion', payload);
      onGuardado(res.data);
    } catch (err) {
      setErrorModal(err.response?.data?.detail || 'Error al completar la instalación.');
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Modal open={true} onClose={onClose} title="Nueva Instalación" size="xl" icon={Wrench}>
      <div className="space-y-5">
        <div className="grid grid-cols-4 gap-2 border-b border-ink-100 pb-3">
          {[
            { num: 1, label: 'Cliente y Cita' },
            { num: 2, label: 'Equipos y Material' },
            { num: 3, label: 'Red e IP' },
            { num: 4, label: 'Resumen y Alta' },
          ].map((s) => {
            const activo = paso === s.num;
            const completado = paso > s.num;
            return (
              <div
                key={s.num}
                className={`flex items-center gap-2 text-xs font-semibold pb-1 border-b-2 transition-all ${
                  activo
                    ? 'border-emerald-600 text-emerald-800'
                    : completado
                      ? 'border-ink-400 text-ink-700'
                      : 'border-transparent text-ink-500'
                }`}
              >
                <span
                  className={`grid h-5 w-5 place-items-center rounded-full text-[10px] font-semibold ${
                    activo
                      ? 'bg-emerald-600 text-white'
                      : completado
                        ? 'bg-ink-800 text-white'
                        : 'bg-ink-200 text-ink-600'
                  }`}
                >
                  {completado ? <Check className="w-3 h-3" /> : s.num}
                </span>
                <span className="truncate">{s.label}</span>
              </div>
            );
          })}
        </div>

        {errorModal && <AlertBanner type="error" message={errorModal} />}

        {paso === 1 && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="label">
                  Cliente a Instalar <span className="text-red-500">*</span>
                </label>
                <SelectorClienteAsync
                  soloInternet
                  required
                  autoFocus
                  value={clienteId}
                  onChange={(id) => {
                    setClienteId(id);
                    if (!id) setClienteSeleccionado(null);
                  }}
                  onSelectCliente={seleccionarCliente}
                  placeholder="Buscar cliente de internet por nombre, IP o teléfono…"
                />
                {clienteSeleccionado && (
                  <p className="text-[11px] text-ink-500 mt-1">
                    Dirección: {clienteSeleccionado.direccion}
                  </p>
                )}
              </div>

              <div>
                <label className="label">Plan de Internet Contratado</label>
                <select
                  value={planId}
                  onChange={(e) => setPlanId(e.target.value)}
                  className="input bg-white font-medium"
                >
                  <option value="">-- Seleccionar plan IFT --</option>
                  {planes.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.nombre} ({p.velocidad_bajada_mbps} Mbps - ${p.precio}/mes)
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">Técnico Responsable</label>
                <select
                  value={tecnicoId}
                  onChange={(e) => {
                    const nuevoTec = e.target.value;
                    setTecnicoId(nuevoTec);
                    if (!nuevoTec && origenMaterial === 'camioneta') {
                      setOrigenMaterial('auto');
                    }
                  }}
                  className="input bg-white"
                >
                  <option value="">-- Sin técnico asignado --</option>
                  {tecnicos.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.nombre_completo ||
                        `${t.nombre || ''} ${t.apellido || ''}`.trim()}{' '}
                      ({t.nombre_usuario})
                    </option>
                  ))}
                </select>
                {(stockCamionetaTecnico.length > 0 || valesActivosTecnico.length > 0) ? (
                  <div className="mt-2 p-2.5 bg-ink-50 border border-ink-200 rounded-lg text-xs text-ink-800 space-y-1.5">
                    {stockCamionetaTecnico.length > 0 && (
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="font-semibold block text-ink-900">
                            Stock en camioneta:
                          </span>
                          <span className="text-[11px] text-ink-600 block mt-0.5 tabular-nums">
                            {stockCamionetaTecnico
                              .map((s) => `${parseFloat(s.cantidad)} ${s.unidad_medida} ${s.nombre_producto}`)
                              .join(' · ')}
                          </span>
                        </div>
                        <span className="inline-block px-1.5 py-0.5 rounded text-[10px] font-medium bg-white text-ink-700 border border-ink-200 shrink-0">
                          Camioneta
                        </span>
                      </div>
                    )}
                    {valesActivosTecnico.map((vale) => {
                      const resumenItems = (vale.detalles || [])
                        .map((d) => {
                          const ent = parseFloat(d.cantidad_entregada) || 0;
                          const usa = parseFloat(d.cantidad_utilizada) || 0;
                          const disp = Math.max(0, ent - usa);
                          return `${disp}/${ent} disp. ${d.nombre_producto}`;
                        })
                        .join(' · ');
                      return (
                        <div key={vale.id} className="flex items-start justify-between gap-2">
                          <div>
                            <span className="font-semibold block text-ink-900">
                              Vale activo ({vale.folio}):
                            </span>
                            <span className="text-[11px] text-ink-600 block mt-0.5 tabular-nums">
                              {resumenItems || 'Sin artículos'}
                            </span>
                          </div>
                          <span className="inline-block px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-50 text-amber-800 border border-amber-200 shrink-0">
                            Vale
                          </span>
                        </div>
                      );
                    })}
                  </div>
                ) : tecnicoId ? (
                  <p className="text-[11px] text-ink-500 mt-1.5">
                    Sin material en camioneta: se descontará directo de bodega.
                  </p>
                ) : null}
              </div>

              <div>
                <label className="label">Fecha Programada de Instalación</label>
                <input
                  type="date"
                  value={fechaProgramada}
                  onChange={(e) => setFechaProgramada(e.target.value)}
                  className="input font-medium"
                />
              </div>

              <div>
                <label className="label">Costo Mano de Obra / Instalación ($)</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={costoManoObra}
                  onChange={(e) => setCostoManoObra(e.target.value)}
                  className="input tabular-nums"
                  placeholder="0.00"
                />
              </div>

              <div>
                <label className="label">Notas / Instrucciones de Acceso</label>
                <input
                  type="text"
                  value={observaciones}
                  onChange={(e) => setObservaciones(e.target.value)}
                  placeholder="Ej. Casa de 2 pisos, frente a la escuela"
                  className="input"
                />
              </div>
            </div>
          </div>
        )}

        {paso === 2 && (
          <div className="space-y-4 text-xs">
            <div className="p-3 bg-white rounded-lg border border-ink-200 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="label mb-0">Origen del material</label>
                <span className="text-[11px] text-ink-500">
                  {origenMaterial === 'auto'
                    ? 'Toma primero de camioneta y si falta completa desde bodega'
                    : origenMaterial === 'camioneta'
                      ? 'Exige inventario cargado al técnico'
                      : origenMaterial === 'sin_stock'
                        ? 'Solo vincula equipos al cliente (ideal para migraciones ya instaladas)'
                        : 'Descuenta directo de bodega sin tocar camionetas'}
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                {[
                  { id: 'auto', label: 'Automático (Camioneta → Bodega)' },
                  { id: 'camioneta', label: 'Solo Camioneta', disabled: !tecnicoId },
                  { id: 'bodega', label: 'Directo de Bodega' },
                  { id: 'sin_stock', label: 'Ya instalado (sin stock)' },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={opt.disabled}
                    onClick={() => cambiarOrigenMaterial(opt.id)}
                    className={`py-2 px-2.5 rounded-lg border text-xs font-medium transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
                      origenMaterial === opt.id
                        ? 'bg-brand-600 text-white border-brand-600'
                        : 'bg-ink-50 text-ink-700 border-ink-200 hover:border-ink-300'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="p-3.5 bg-ink-50 rounded-lg border border-ink-200 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-ink-800 flex items-center gap-1.5">
                  <Radio className="w-4 h-4 text-ink-600" />
                  Antena Receptora / CPE Exterior
                </span>
                <span className="text-[11px] text-ink-500">
                  {antenasStock.length} modelos disponibles
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <label className="label text-[10px]">Modelo de Antena</label>
                  <select
                    value={antenaProductoId}
                    onChange={(e) => setAntenaProductoId(e.target.value)}
                    className="input bg-white text-xs"
                  >
                    <option value="">-- Ninguna antena --</option>
                    {antenasStock.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.nombre} {a.modelo} ({etiquetaStockEquipo(a)})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label text-[10px]">Número de Serie</label>
                  <div className="flex items-center gap-1">
                    <input
                      type="text"
                      value={antenaSerie}
                      onChange={(e) => setAntenaSerie(e.target.value)}
                      placeholder="S/N de la antena"
                      className="input font-mono text-xs bg-white flex-1"
                    />
                    <button
                      type="button"
                      onClick={() => setCampoEscaneo('antena_serie')}
                      title="Escanear número de serie"
                      aria-label="Escanear número de serie de antena"
                      className="btn btn-secondary p-1.5 shrink-0"
                    >
                      <ScanBarcode className="w-3.5 h-3.5 text-ink-600" />
                    </button>
                  </div>
                </div>
                <div>
                  <label className="label text-[10px]">Dirección MAC</label>
                  <div className="flex items-center gap-1">
                    <input
                      type="text"
                      value={antenaMac}
                      onChange={(e) => setAntenaMac(e.target.value)}
                      placeholder="ej. 78:8A:20:..."
                      className="input font-mono text-xs bg-white flex-1"
                    />
                    <button
                      type="button"
                      onClick={() => setCampoEscaneo('antena_mac')}
                      title="Escanear dirección MAC"
                      aria-label="Escanear dirección MAC de antena"
                      className="btn btn-secondary p-1.5 shrink-0"
                    >
                      <ScanBarcode className="w-3.5 h-3.5 text-ink-600" />
                    </button>
                  </div>
                </div>
              </div>
              {origenMaterial === 'sin_stock' && !antenaProductoId && (
                <div>
                  <label className="label text-[10px]">
                    O escribir modelo manual (si no está en catálogo)
                  </label>
                  <input
                    type="text"
                    value={antenaModeloManual}
                    onChange={(e) => setAntenaModeloManual(e.target.value)}
                    placeholder="Ej. LiteBeam 5AC (equipo ya instalado)"
                    className="input text-xs bg-white"
                  />
                </div>
              )}
            </div>

            <div className="p-3.5 bg-ink-50 rounded-lg border border-ink-200 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-ink-800 flex items-center gap-1.5">
                  <Wifi className="w-4 h-4 text-ink-600" />
                  Router WiFi de Interior
                </span>
                <span className="text-[11px] text-ink-500">
                  {routersStock.length} modelos disponibles
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <label className="label text-[10px]">Modelo de Router</label>
                  <select
                    value={routerProductoId}
                    onChange={(e) => setRouterProductoId(e.target.value)}
                    className="input bg-white text-xs"
                  >
                    <option value="">-- Ningún router --</option>
                    {routersStock.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.nombre} {r.modelo} ({etiquetaStockEquipo(r)})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label text-[10px]">Número de Serie</label>
                  <div className="flex items-center gap-1">
                    <input
                      type="text"
                      value={routerSerie}
                      onChange={(e) => setRouterSerie(e.target.value)}
                      placeholder="S/N del router"
                      className="input font-mono text-xs bg-white flex-1"
                    />
                    <button
                      type="button"
                      onClick={() => setCampoEscaneo('router_serie')}
                      title="Escanear número de serie"
                      aria-label="Escanear número de serie de router"
                      className="btn btn-secondary p-1.5 shrink-0"
                    >
                      <ScanBarcode className="w-3.5 h-3.5 text-ink-600" />
                    </button>
                  </div>
                </div>
                <div>
                  <label className="label text-[10px]">Dirección MAC</label>
                  <div className="flex items-center gap-1">
                    <input
                      type="text"
                      value={routerMac}
                      onChange={(e) => setRouterMac(e.target.value)}
                      placeholder="ej. C4:71:54:..."
                      className="input font-mono text-xs bg-white flex-1"
                    />
                    <button
                      type="button"
                      onClick={() => setCampoEscaneo('router_mac')}
                      title="Escanear dirección MAC"
                      aria-label="Escanear dirección MAC de router"
                      className="btn btn-secondary p-1.5 shrink-0"
                    >
                      <ScanBarcode className="w-3.5 h-3.5 text-ink-600" />
                    </button>
                  </div>
                </div>
              </div>
              {origenMaterial === 'sin_stock' && !routerProductoId && (
                <div>
                  <label className="label text-[10px]">
                    O escribir modelo manual (si no está en catálogo)
                  </label>
                  <input
                    type="text"
                    value={routerModeloManual}
                    onChange={(e) => setRouterModeloManual(e.target.value)}
                    placeholder="Ej. TP-Link Archer C50 (propiedad del cliente)"
                    className="input text-xs bg-white"
                  />
                </div>
              )}
            </div>

            {origenMaterial !== 'sin_stock' && (
            <div className="p-3 bg-white rounded-lg border border-ink-200 grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">Metros de Cable UTP Consumidos</label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="0"
                    value={cableMetros}
                    onChange={(e) => setCableMetros(e.target.value)}
                    className="input w-28 tabular-nums font-semibold"
                  />
                  <span className="text-ink-500 text-xs">metros</span>
                </div>
                {cableSeleccionado && (
                  <p className="text-[11px] text-ink-500 mt-1 tabular-nums">
                    {cableSeleccionado.nombre} ({etiquetaStockEquipo(cableSeleccionado)})
                  </p>
                )}
              </div>
              <div>
                <label className="label">Conectores RJ45 Utilizados</label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="0"
                    value={conectoresCant}
                    onChange={(e) => setConectoresCant(e.target.value)}
                    className="input w-28 tabular-nums font-semibold"
                  />
                  <span className="text-ink-500 text-xs">piezas</span>
                </div>
                {conectorSeleccionado && (
                  <p className="text-[11px] text-ink-500 mt-1 tabular-nums">
                    {conectorSeleccionado.nombre} ({etiquetaStockEquipo(conectorSeleccionado)})
                  </p>
                )}
              </div>
            </div>
            )}
          </div>
        )}

        {paso === 3 && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="label">
                  {esModoPppoe ? 'IP Fija Remota (Opcional)' : 'Dirección IP Asignada'}{' '}
                  {!esModoPppoe && <span className="text-red-500">*</span>}
                </label>
                <input
                  type="text"
                  value={ipAsignada}
                  onChange={(e) => setIpAsignada(e.target.value)}
                  placeholder="ej. 192.168.88.50"
                  className="input font-mono font-semibold text-ink-900 bg-white"
                />
              </div>

              <div>
                <label className="label">Sector / Torre AP Emisora</label>
                <select
                  value={sectorId}
                  onChange={(e) => setSectorId(e.target.value)}
                  className="input bg-white"
                >
                  <option value="">-- Sin sector asignado / Directo al router --</option>
                  {sectores.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.nombre} ({s.ubicacion || 'Nodo'})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="p-3 bg-ink-50 rounded-lg border border-ink-200 space-y-3">
              <div>
                <label className="label font-semibold text-ink-800">
                  Método de Control en MikroTik
                </label>
                <select
                  value={tipoConexion}
                  onChange={(e) => setTipoConexion(e.target.value)}
                  className="input font-semibold bg-white"
                >
                  {MODOS_CONEXION_CLIENTE.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
                <p className="text-[11px] text-ink-500 mt-1">
                  {tipoConexion === 'auto'
                    ? routerDeSector
                      ? `Router ${routerDeSector.nombre}: ${etiquetaModoControl(routerDeSector.modo_control)}`
                      : 'Aplicará la configuración definida en el router MikroTik del sector.'
                    : `Modo manual para este cliente: ${etiquetaModoControl(tipoConexion)}`}
                </p>
              </div>

              {esModoPppoe && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <div>
                    <label className="label">Usuario PPPoE</label>
                    <input
                      type="text"
                      value={pppoeUsuario}
                      onChange={(e) => setPppoeUsuario(e.target.value)}
                      placeholder="ej. cliente_001"
                      className="input font-mono bg-white"
                    />
                  </div>
                  <div>
                    <label className="label">Contraseña PPPoE</label>
                    <input
                      type="text"
                      value={pppoePassword}
                      onChange={(e) => setPppoePassword(e.target.value)}
                      placeholder="••••••••"
                      className="input font-mono bg-white"
                    />
                  </div>
                </div>
              )}
            </div>

            <div className="p-3.5 bg-white rounded-lg border border-ink-200 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-1.5 border-b border-ink-100">
                <span className="font-semibold text-ink-900">
                  Ficha en domicilio (Wi-Fi, Antena y GPS — Opcional)
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      obtenerUbicacionNavegador({
                        setObteniendoGps,
                        setGpsMensaje,
                        onCoordenadas: (lat, lon) =>
                          setCoordenadas({ latitud: lat, longitud: lon }),
                      })
                    }
                    disabled={obteniendoGps}
                    className="btn btn-secondary py-1 px-2 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Compass className={`w-3.5 h-3.5 ${obteniendoGps ? 'animate-spin' : ''}`} />
                    <span>{obteniendoGps ? 'Buscando...' : 'GPS Actual'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => pegarCoordenadasDesdePortapapeles(setCoordenadas, setGpsMensaje)}
                    className="btn btn-secondary py-1 px-2 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    <span>Pegar Google Maps</span>
                  </button>
                </div>
              </div>

              {gpsMensaje && (
                <div className="p-2 bg-ink-50 border border-ink-200 rounded-lg text-[11px] text-ink-700 flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-ink-500 shrink-0" />
                  <span>{gpsMensaje}</span>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label text-[10px]">Nombre Wi-Fi (SSID)</label>
                  <input
                    type="text"
                    value={wifiSsid}
                    onChange={(e) => setWifiSsid(e.target.value)}
                    placeholder="Ej. TSEE_Familia_Perez"
                    className="input bg-white"
                  />
                </div>
                <div>
                  <label className="label text-[10px]">Contraseña Wi-Fi</label>
                  <input
                    type="text"
                    value={wifiPassword}
                    onChange={(e) => setWifiPassword(e.target.value)}
                    placeholder="Clave inalámbrica"
                    className="input bg-white"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <label className="label text-[10px]">IP Gestión Antena</label>
                  <input
                    type="text"
                    value={antenaIp}
                    onChange={(e) => setAntenaIp(e.target.value)}
                    placeholder="192.168.1.20"
                    className="input font-mono bg-white"
                  />
                </div>
                <div>
                  <label className="label text-[10px]">Usuario Antena</label>
                  <input
                    type="text"
                    value={antenaUser}
                    onChange={(e) => setAntenaUser(e.target.value)}
                    placeholder="ubnt / admin"
                    className="input bg-white"
                  />
                </div>
                <div>
                  <label className="label text-[10px]">Contraseña Antena</label>
                  <input
                    type="text"
                    value={antenaPass}
                    onChange={(e) => setAntenaPass(e.target.value)}
                    placeholder="Clave gestión"
                    className="input bg-white"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
                <div>
                  <label className="label text-[10px]">Usuario Admin Router</label>
                  <input
                    type="text"
                    value={routerUserCustom}
                    onChange={(e) => setRouterUserCustom(e.target.value)}
                    placeholder="soporte_tsee"
                    className="input bg-white"
                  />
                </div>
                <div>
                  <label className="label text-[10px]">Clave Admin Router</label>
                  <input
                    type="text"
                    value={routerPassCustom}
                    onChange={(e) => setRouterPassCustom(e.target.value)}
                    placeholder="Clave técnica"
                    className="input bg-white"
                  />
                </div>
                <div>
                  <label className="label text-[10px]">Latitud GPS</label>
                  <input
                    type="text"
                    value={coordenadas.latitud}
                    onChange={(e) =>
                      manejarCambioCoordenada(
                        'latitud',
                        e.target.value,
                        setCoordenadas,
                        setGpsMensaje
                      )
                    }
                    placeholder="17.6978000"
                    className="input font-mono bg-white"
                  />
                </div>
                <div>
                  <label className="label text-[10px]">Longitud GPS</label>
                  <input
                    type="text"
                    value={coordenadas.longitud}
                    onChange={(e) =>
                      manejarCambioCoordenada(
                        'longitud',
                        e.target.value,
                        setCoordenadas,
                        setGpsMensaje
                      )
                    }
                    placeholder="-97.4691000"
                    className="input font-mono bg-white"
                  />
                </div>
              </div>
            </div>
          </div>
        )}

        {paso === 4 && (
          <div className="space-y-4 text-xs">
            <div className="p-4 bg-ink-50 rounded-lg border border-ink-200 space-y-3">
              <h4 className="font-semibold text-ink-900 border-b border-ink-200 pb-2">
                Resumen de la Instalación
              </h4>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <span className="text-ink-500 block text-[11px]">Cliente:</span>
                  <span className="font-semibold text-ink-900">
                    {clienteSeleccionado?.nombre_completo}
                  </span>
                  <span className="text-ink-500 block text-[11px]">
                    {clienteSeleccionado?.direccion}
                  </span>
                </div>

                <div>
                  <span className="text-ink-500 block text-[11px]">Plan y Velocidad:</span>
                  <span className="font-semibold text-ink-900">
                    {planSeleccionado?.nombre || 'Sin plan especificado'}
                  </span>
                  {planSeleccionado && (
                    <span className="text-ink-500 block text-[11px]">
                      {planSeleccionado.velocidad_bajada_mbps} Mbps / ${planSeleccionado.precio}{' '}
                      MXN mes
                    </span>
                  )}
                </div>

                <div>
                  <span className="text-ink-500 block text-[11px]">Técnico y Fecha:</span>
                  <span className="font-medium text-ink-800">
                    {tecnicoSeleccionado
                      ? tecnicoSeleccionado.nombre_completo ||
                        `${tecnicoSeleccionado.nombre || ''} ${tecnicoSeleccionado.apellido || ''}`.trim()
                      : 'Sin técnico'}{' '}
                    &middot; {fechaProgramada}
                  </span>
                </div>

                <div>
                  <span className="text-ink-500 block text-[11px]">IP y Red:</span>
                  <span className="font-mono font-semibold text-ink-900">
                    {ipAsignada || 'Sin IP fija'}
                  </span>
                  <span className="text-ink-500 block text-[11px]">
                    Control: {tipoConexion === 'auto' ? `Según router (${etiquetaModoControl(modoEfectivo, true)})` : etiquetaTipoConexion(tipoConexion, true)}
                  </span>
                </div>
              </div>

              <div className="pt-2 border-t border-ink-200 space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-ink-500 text-[11px] font-semibold">
                    Equipos y Origen de Material:
                  </span>
                  <span className="text-[11px] font-medium text-ink-700">
                    Origen:{' '}
                    {origenMaterial === 'bodega'
                      ? 'Directo de bodega'
                      : origenMaterial === 'camioneta'
                        ? 'Camioneta del técnico'
                        : origenMaterial === 'sin_stock'
                          ? 'Ya instalado (sin descontar stock)'
                          : 'Automático (Camioneta → Bodega)'}
                  </span>
                </div>
                {(antenaSeleccionada || antenaModeloManual.trim()) && (
                  <p className="text-ink-700">
                    &bull; Antena:{' '}
                    <strong>{antenaSeleccionada?.nombre || antenaModeloManual.trim()}</strong> (S/N:{' '}
                    {antenaSerie || '—'}, MAC: {antenaMac || '—'})
                  </p>
                )}
                {(routerSeleccionado || routerModeloManual.trim()) && (
                  <p className="text-ink-700">
                    &bull; Router:{' '}
                    <strong>{routerSeleccionado?.nombre || routerModeloManual.trim()}</strong> (S/N:{' '}
                    {routerSerie || '—'}, MAC: {routerMac || '—'})
                  </p>
                )}
                {origenMaterial !== 'sin_stock' && cableMetros && parseFloat(cableMetros) > 0 && (
                  <p className="text-ink-700">
                    &bull; Consumibles: {cableMetros}m cable UTP &middot; {conectoresCant}{' '}
                    conectores RJ45
                  </p>
                )}
                {(wifiSsid || (coordenadas.latitud && coordenadas.longitud)) && (
                  <p className="text-ink-600 text-[11px]">
                    {wifiSsid ? `Wi-Fi: ${wifiSsid}` : ''}
                    {wifiSsid && coordenadas.latitud && coordenadas.longitud ? ' · ' : ''}
                    {coordenadas.latitud && coordenadas.longitud
                      ? `GPS: ${coordenadas.latitud}, ${coordenadas.longitud}`
                      : ''}
                  </p>
                )}
              </div>
            </div>

            <div className="p-3 bg-emerald-50 rounded-lg border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>
                {origenMaterial === 'sin_stock'
                  ? 'Al confirmar se vincularán los equipos y datos en la ficha del cliente sin descontar inventario.'
                  : 'Al confirmar se descontará el stock, se actualizará la ficha del cliente y se generará la hoja de entrega.'}
              </span>
            </div>
          </div>
        )}

        <div className="flex items-center justify-between pt-3 border-t border-ink-100">
          <div>
            {paso > 1 ? (
              <button
                type="button"
                onClick={retrocederPaso}
                disabled={guardando}
                className="btn btn-secondary text-xs flex items-center gap-1.5 cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Anterior</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onClose}
                disabled={guardando}
                className="btn btn-ghost text-xs"
              >
                Cancelar
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            {paso < 4 ? (
              <button
                type="button"
                onClick={avanzarPaso}
                className="btn btn-primary text-xs flex items-center gap-1.5 cursor-pointer bg-brand-600 hover:bg-brand-700"
              >
                <span>Siguiente</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            ) : (
              <button
                type="button"
                onClick={completarInstalacion}
                disabled={guardando}
                className="btn btn-primary text-xs flex items-center gap-2 cursor-pointer font-semibold px-4 shadow-xs"
              >
                {guardando ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Guardando instalación...</span>
                  </>
                ) : (
                  <>
                    <Check className="w-4 h-4" />
                    <span>Completar Instalación y Activar</span>
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </div>

      <EscanerCodigoBarras
        open={Boolean(campoEscaneo)}
        onClose={() => setCampoEscaneo(null)}
        titulo={
          campoEscaneo?.includes('mac') ? 'Escanear dirección MAC' : 'Escanear número de serie'
        }
        onDetectado={handleCodigoInstalacion}
      />
    </Modal>
  );
}
