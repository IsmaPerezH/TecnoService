// Listado de órdenes de instalación e impresión de formatos 2 por hoja.
import React, { useState, useEffect, useRef } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Wrench, Search, Plus, Printer, Truck, ChevronDown } from 'lucide-react';
import api from '../services/api';
import {
  PageHeader,
  ActionButton,
  FilterPills,
  EmptyState,
  Skeleton,
  SkeletonTableRows,
  ToastNotification,
} from '../components/ui';
import ModalNuevaInstalacion from '../components/instalaciones/ModalNuevaInstalacion';
import { imprimirHojaServicio, imprimirFormatoOrdenBlanco } from '../utils/impresion';

// Muestra las instalaciones registradas y permite crear nuevas o imprimir formatos.
export default function Instalaciones() {
  const location = useLocation();
  const navigate = useNavigate();
  const [ordenes, setOrdenes] = useState([]);
  const [vales, setVales] = useState([]);
  const [stockTecnicos, setStockTecnicos] = useState([]);
  const [planes, setPlanes] = useState([]);
  const [tecnicos, setTecnicos] = useState([]);
  const [productos, setProductos] = useState([]);
  const [sectores, setSectores] = useState([]);
  const [buscar, setBuscar] = useState('');
  const [filtroEstado, setFiltroEstado] = useState('todos');
  const [pagina, setPagina] = useState(1);
  const [modalWizard, setModalWizard] = useState(false);
  const [clientePreseleccionado, setClientePreseleccionado] = useState('');
  const [origenPreseleccionado, setOrigenPreseleccionado] = useState('auto');
  const [exitoMensaje, setExitoMensaje] = useState('');
  const [cargando, setCargando] = useState(true);
  const [menuFormatosAbierto, setMenuFormatosAbierto] = useState(false);
  const refMenuFormatos = useRef(null);

  useEffect(() => {
    const cerrarSiFuera = (e) => {
      if (refMenuFormatos.current && !refMenuFormatos.current.contains(e.target)) {
        setMenuFormatosAbierto(false);
      }
    };
    document.addEventListener('mousedown', cerrarSiFuera);
    return () => document.removeEventListener('mousedown', cerrarSiFuera);
  }, []);

  // Carga órdenes, vales, stock de técnicos y catálogos para el asistente.
  const cargarDatos = async () => {
    setCargando(true);
    try {
      const [resOrd, resVal, resStockTec, resPlan, resTec, resProd, resSec] =
        await Promise.allSettled([
          api.get('/ordenes'),
          api.get('/inventario/vales'),
          api.get('/inventario/stock-tecnicos'),
          api.get('/planes'),
          api.get('/inventario/tecnicos'),
          api.get('/inventario/productos'),
          api.get('/sectores'),
        ]);

      if (resOrd.status === 'fulfilled') setOrdenes(resOrd.value.data || []);
      if (resVal.status === 'fulfilled') setVales(resVal.value.data || []);
      if (resStockTec.status === 'fulfilled') setStockTecnicos(resStockTec.value.data || []);
      if (resPlan.status === 'fulfilled') setPlanes(resPlan.value.data || []);
      if (resTec.status === 'fulfilled') setTecnicos(resTec.value.data || []);
      if (resProd.status === 'fulfilled') setProductos(resProd.value.data || []);
      if (resSec.status === 'fulfilled') setSectores(resSec.value.data || []);
    } catch (e) {
      console.error('Error al cargar datos de instalaciones:', e);
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarDatos();
    });
    return () => {
      activo = false;
    };
  }, []);

  useEffect(() => {
    if (!location.state?.clienteId) return;
    const clienteIdNav = String(location.state.clienteId);
    const origenNav = location.state.origenMaterial || 'auto';
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      setClientePreseleccionado(clienteIdNav);
      setOrigenPreseleccionado(origenNav);
      setModalWizard(true);
      navigate(location.pathname, { replace: true, state: null });
    });
    return () => {
      activo = false;
    };
  }, [location.state, location.pathname, navigate]);

  // Cierra el asistente tras guardar una instalación y recarga la lista.
  const instalacionGuardada = (orden) => {
    setModalWizard(false);
    setClientePreseleccionado('');
    setOrigenPreseleccionado('auto');
    setExitoMensaje(`¡Instalación "${orden.folio}" completada y cliente activado exitosamente!`);
    cargarDatos();
  };

  const ordenesFiltradas = ordenes.filter((o) => {
    if (filtroEstado !== 'todos' && o.estado !== filtroEstado) return false;
    if (!buscar.trim()) return true;
    const term = buscar.toLowerCase().trim();
    return (
      (o.folio && o.folio.toLowerCase().includes(term)) ||
      (o.nombre_cliente && o.nombre_cliente.toLowerCase().includes(term)) ||
      (o.nombre_tecnico && o.nombre_tecnico.toLowerCase().includes(term)) ||
      (o.ip_cliente && o.ip_cliente.includes(term))
    );
  });

  const FILAS_POR_PAGINA = 12;
  const totalPaginas = Math.max(1, Math.ceil(ordenesFiltradas.length / FILAS_POR_PAGINA));
  const indiceInicio = (pagina - 1) * FILAS_POR_PAGINA;
  const ordenesPaginadas = ordenesFiltradas.slice(indiceInicio, indiceInicio + FILAS_POR_PAGINA);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) setPagina(1);
    });
    return () => {
      activo = false;
    };
  }, [buscar, filtroEstado]);

  const accionesHeader = (
    <div className="flex flex-wrap items-center gap-3">
      <div ref={refMenuFormatos} className="relative">
        <button
          type="button"
          onClick={() => setMenuFormatosAbierto((prev) => !prev)}
          className="btn btn-secondary text-xs inline-flex items-center gap-1.5 cursor-pointer"
          title="Imprimir formatos de Orden de Servicio en blanco (2 por hoja Carta)"
        >
          <Printer className="w-3.5 h-3.5" />
          <span>Formatos en blanco</span>
          <ChevronDown className="w-3.5 h-3.5 text-ink-400" />
        </button>

        {menuFormatosAbierto && (
          <div className="absolute right-0 top-full mt-1.5 w-60 rounded-xl border border-ink-200 bg-white shadow-lg py-1 z-30 animate-scale-in">
            {[
              { id: 'general', label: 'Orden de servicio general' },
              { id: 'inalambrico', label: 'Instalación inalámbrica (Antena)' },
              { id: 'fibra', label: 'Instalación de fibra óptica' },
            ].map((op) => (
              <button
                key={op.id}
                type="button"
                onClick={() => {
                  setMenuFormatosAbierto(false);
                  imprimirFormatoOrdenBlanco(op.id);
                }}
                className="w-full text-left px-3.5 py-2 text-xs text-ink-700 hover:bg-ink-50 hover:text-ink-900 flex items-center gap-2 cursor-pointer"
              >
                <Printer className="w-3.5 h-3.5 text-ink-400 shrink-0" />
                <span>{op.label}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      <Link
        to="/inventario"
        state={{ tab: 'tecnicos' }}
        className="btn btn-secondary text-xs inline-flex items-center gap-1.5"
        title="Gestionar stock permanente en camioneta de técnicos"
      >
        <Truck className="w-3.5 h-3.5" />
        <span>Stock de Técnicos</span>
      </Link>
      <ActionButton variant="primary" icon={Plus} onClick={() => setModalWizard(true)}>
        Nueva Instalación
      </ActionButton>
    </div>
  );

  return (
    <div className="space-y-5">
      {exitoMensaje && (
        <ToastNotification
          type="success"
          message={exitoMensaje}
          onClose={() => setExitoMensaje('')}
        />
      )}

      <PageHeader title="Instalaciones" icon={Wrench} actions={accionesHeader} />

      <div className="card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 border-b border-ink-100 pb-3">
          <div className="relative flex-1 w-full sm:max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-500" />
            <input
              type="text"
              aria-label="Buscar orden de instalación"
              placeholder="Buscar por folio, cliente, IP o técnico..."
              value={buscar}
              onChange={(e) => setBuscar(e.target.value)}
              className="input pl-8 text-xs py-1.5 w-full"
            />
          </div>

          <FilterPills
            value={filtroEstado}
            onChange={setFiltroEstado}
            options={[
              { id: 'todos', label: 'Todas' },
              { id: 'pendiente', label: 'Pendientes', dot: 'bg-amber-500' },
              { id: 'completada', label: 'Completadas', dot: 'bg-emerald-600' },
            ]}
          />
        </div>

        {cargando ? (
          <div role="status" aria-label="Cargando instalaciones">
            <div className="md:hidden divide-y divide-ink-100 rounded-lg border border-ink-200 bg-white">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div key={idx} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-2">
                        <Skeleton className="h-3.5 w-20" />
                        <Skeleton className="h-3 w-20" />
                      </div>
                      <Skeleton className="h-4 w-40" />
                      <Skeleton className="h-3 w-48" />
                    </div>
                    <Skeleton className="h-5 w-20 rounded-md" />
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <Skeleton className="h-3 w-36" />
                    <Skeleton className="h-3 w-24" />
                  </div>
                  <div className="flex justify-end pt-2 border-t border-ink-100">
                    <Skeleton className="h-8 w-32 rounded-lg" />
                  </div>
                </div>
              ))}
            </div>

            <div className="hidden md:block overflow-x-auto rounded-lg border border-ink-200">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <tr>
                    <th scope="col" className="px-4 py-2.5">Folio / Fecha</th>
                    <th scope="col" className="px-4 py-2.5">Cliente</th>
                    <th scope="col" className="px-3 py-2.5">Plan / IP</th>
                    <th scope="col" className="px-3 py-2.5">Técnico</th>
                    <th scope="col" className="px-3 py-2.5">Equipos Instalados</th>
                    <th scope="col" className="px-3 py-2.5 text-center">Estado</th>
                    <th scope="col" className="px-4 py-2.5 text-right w-16">Acción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 bg-white">
                  <SkeletonTableRows
                    rows={6}
                    columns={[
                      { type: 'title-sub', tdClass: 'px-4 py-3' },
                      { type: 'title-sub', tdClass: 'px-4 py-3' },
                      { type: 'title-sub', tdClass: 'px-3 py-3' },
                      { type: 'text', width: 'w-24', tdClass: 'px-3 py-3' },
                      { type: 'badge', tdClass: 'px-3 py-3' },
                      { type: 'badge-center', align: 'center', tdClass: 'px-3 py-3' },
                      { type: 'actions-1', align: 'right', tdClass: 'px-4 py-3' },
                    ]}
                  />
                </tbody>
              </table>
            </div>
          </div>
        ) : ordenesPaginadas.length > 0 ? (
          <>
            {/* Vista móvil para técnicos en campo */}
            <div className="md:hidden divide-y divide-ink-100 rounded-lg border border-ink-200 bg-white">
              {ordenesPaginadas.map((ord) => (
                <div key={ord.id} className="p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-ink-900">{ord.folio}</span>
                        <span className="text-[11px] text-ink-500 tabular">
                          {ord.fecha_programada || ord.fecha_orden}
                        </span>
                      </div>
                      <p className="mt-1 font-semibold text-sm text-ink-900 truncate">
                        {ord.nombre_cliente || `Cliente #${ord.cliente_id}`}
                      </p>
                      <p className="text-[11px] text-ink-500 truncate">
                        {ord.direccion_cliente || '—'}
                      </p>
                    </div>

                    <span
                      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-semibold shrink-0 ${
                        ord.estado === 'completada'
                          ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                          : 'bg-amber-50 text-amber-800 border-amber-200'
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          ord.estado === 'completada' ? 'bg-emerald-600' : 'bg-amber-500'
                        }`}
                      />
                      <span>{ord.estado === 'completada' ? 'Completada' : 'Pendiente'}</span>
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-600 pt-1">
                    <span>
                      {ord.nombre_plan || 'Internet'} ·{' '}
                      <strong className="font-mono text-ink-900 tabular">
                        {ord.ip_cliente || 'Sin IP'}
                      </strong>
                    </span>
                    <span className="text-ink-500">Téc: {ord.nombre_tecnico || '—'}</span>
                  </div>

                  {ord.detalles && ord.detalles.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {ord.detalles.map((d) => (
                        <span
                          key={d.id}
                          className="inline-block px-1.5 py-0.5 bg-ink-100 text-ink-800 rounded text-[10px] font-medium truncate max-w-full"
                        >
                          {d.descripcion}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="flex justify-end pt-2 border-t border-ink-100">
                    <button
                      type="button"
                      onClick={() => imprimirHojaServicio(ord)}
                      className="btn btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Printer className="w-3.5 h-3.5" />
                      <span>Hoja de servicio</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block overflow-x-auto rounded-lg border border-ink-200">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <tr>
                    <th scope="col" className="px-4 py-2.5">
                      Folio / Fecha
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Cliente
                    </th>
                    <th scope="col" className="px-3 py-2.5">
                      Plan / IP
                    </th>
                    <th scope="col" className="px-3 py-2.5">
                      Técnico
                    </th>
                    <th scope="col" className="px-3 py-2.5">
                      Equipos Instalados
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-center">
                      Estado
                    </th>
                    <th scope="col" className="px-4 py-2.5 text-right w-16">
                      Acción
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 bg-white">
                  {ordenesPaginadas.map((ord) => (
                    <tr key={ord.id} className="hover:bg-ink-50/50 transition-colors">
                      <td className="px-4 py-3">
                        <span className="font-mono font-semibold text-ink-900 block">
                          {ord.folio}
                        </span>
                        <span className="text-[11px] text-ink-500">
                          {ord.fecha_programada || ord.fecha_orden}
                        </span>
                      </td>

                      <td className="px-4 py-3">
                        <p className="font-semibold text-ink-900 truncate max-w-[200px]">
                          {ord.nombre_cliente || `Cliente #${ord.cliente_id}`}
                        </p>
                        <p className="text-[11px] text-ink-500 truncate max-w-[200px]">
                          {ord.direccion_cliente || '—'}
                        </p>
                      </td>

                      <td className="px-3 py-3">
                        <span className="font-medium text-ink-800 block">
                          {ord.nombre_plan || 'Internet'}
                        </span>
                        <span className="font-mono text-[11px] text-ink-900 block">
                          {ord.ip_cliente || 'Sin IP'}
                        </span>
                      </td>

                      <td className="px-3 py-3 text-ink-700">{ord.nombre_tecnico || '—'}</td>

                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-1 max-w-[220px]">
                          {(ord.detalles || []).map((d) => (
                            <span
                              key={d.id}
                              className="inline-block px-1.5 py-0.5 bg-ink-100 text-ink-800 rounded text-[10px] font-medium truncate max-w-[190px]"
                              title={`${d.descripcion} ${d.numero_serie ? `(S/N: ${d.numero_serie})` : ''}`}
                            >
                              {d.descripcion}
                            </span>
                          ))}
                          {(!ord.detalles || ord.detalles.length === 0) && (
                            <span className="text-ink-500 text-[11px]">Sin detalle</span>
                          )}
                        </div>
                      </td>

                      <td className="px-3 py-3 text-center">
                        <span
                          className={`text-xs font-semibold ${
                            ord.estado === 'completada' ? 'text-emerald-700' : 'text-amber-700'
                          }`}
                        >
                          {ord.estado === 'completada' ? 'Completada' : 'Pendiente'}
                        </span>
                      </td>

                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => imprimirHojaServicio(ord)}
                          className="p-1.5 text-ink-500 hover:text-ink-900 hover:bg-ink-100 rounded-lg transition-colors cursor-pointer"
                          title="Imprimir Hoja de Servicio"
                        >
                          <Printer className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {totalPaginas > 1 && (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-t border-ink-100 pt-3 text-xs text-ink-500">
                <span className="tabular">
                  Mostrando {indiceInicio + 1} a{' '}
                  {Math.min(indiceInicio + FILAS_POR_PAGINA, ordenesFiltradas.length)} de{' '}
                  {ordenesFiltradas.length} órdenes
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={pagina === 1}
                    onClick={() => setPagina((p) => Math.max(1, p - 1))}
                    className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                  >
                    Anterior
                  </button>
                  <span className="tabular font-medium text-ink-700">
                    {pagina} / {totalPaginas}
                  </span>
                  <button
                    type="button"
                    disabled={pagina >= totalPaginas}
                    onClick={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                    className="btn btn-secondary py-1 px-2.5 text-xs disabled:opacity-40 cursor-pointer"
                  >
                    Siguiente
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
          <div className="py-12">
            <EmptyState
              icon={Wrench}
              title="No hay instalaciones registradas"
              description={
                buscar || filtroEstado !== 'todos'
                  ? 'Ninguna orden coincide con los filtros actuales.'
                  : 'Crea una orden para asignar equipos y activar el servicio.'
              }
              action={
                buscar || filtroEstado !== 'todos' ? (
                  <ActionButton
                    variant="secondary"
                    onClick={() => {
                      setBuscar('');
                      setFiltroEstado('todos');
                    }}
                  >
                    Limpiar filtros
                  </ActionButton>
                ) : (
                  <ActionButton variant="primary" icon={Plus} onClick={() => setModalWizard(true)}>
                    Nueva Instalación
                  </ActionButton>
                )
              }
            />
          </div>
        )}
      </div>

      {modalWizard && (
        <ModalNuevaInstalacion
          planes={planes}
          tecnicos={tecnicos}
          productos={productos}
          sectores={sectores}
          vales={vales}
          stockTecnicos={stockTecnicos}
          clienteInicialId={clientePreseleccionado}
          origenInicial={origenPreseleccionado}
          onClose={() => {
            setModalWizard(false);
            setClientePreseleccionado('');
            setOrigenPreseleccionado('auto');
          }}
          onGuardado={instalacionGuardada}
        />
      )}
    </div>
  );
}
