import React, { useState, useEffect } from 'react';
import api from '../services/api';
import {
  Wifi,
  Plus,
  Edit,
  CheckCircle,
  XCircle,
  Loader2,
} from 'lucide-react';
import {
  PageHeader,
  Modal,
  AlertBanner,
  DataTableContainer,
  EmptyState,
  Badge,
  Th,
  ToastNotification,
  Skeleton,
  SkeletonTableRows,
} from '../components/ui';

const PLAN_INICIAL = {
  id: null,
  nombre: '',
  descripcion: '',
  tecnologia: 'inalambrico',
  velocidad_bajada_mbps: 10,
  velocidad_subida_mbps: 5,
  limit_at_bajada_mbps: 5,
  limit_at_subida_mbps: 2,
  burst_limit_bajada_mbps: '',
  burst_limit_subida_mbps: '',
  burst_threshold_mbps: '',
  burst_time_segundos: '',
  prioridad: 8,
  precio: 350.0,
  activo: true,
};

export default function Planes({ embedded = false, onPlanActualizado = null }) {
  const [planes, setPlanes] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [buscar, setBuscar] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [toast, setToast] = useState(null);
  const [modalAbierto, setModalAbierto] = useState(false);
  const [errorModal, setErrorModal] = useState('');
  const [formPlan, setFormPlan] = useState(PLAN_INICIAL);

  const mostrarToast = (type, title, message) => {
    setToast({ type, title, message });
    setTimeout(() => setToast(null), 4000);
  };

  const cargarPlanes = () => {
    api
      .get('/planes?activo=all')
      .then((res) => setPlanes(res.data || []))
      .catch(() =>
        api
          .get('/planes')
          .then((res) => setPlanes(res.data || []))
          .catch(() => {})
      )
      .finally(() => setCargando(false));
  };

  useEffect(() => {
    cargarPlanes();
  }, []);

  const abrirModalNuevo = () => {
    setErrorModal('');
    setFormPlan(PLAN_INICIAL);
    setModalAbierto(true);
  };

  const abrirModalEditar = (p) => {
    setErrorModal('');
    setFormPlan({
      id: p.id,
      nombre: p.nombre || '',
      descripcion: p.descripcion || '',
      tecnologia: p.tecnologia || 'inalambrico',
      velocidad_bajada_mbps: p.velocidad_bajada_mbps ?? 10,
      velocidad_subida_mbps: p.velocidad_subida_mbps ?? 5,
      limit_at_bajada_mbps: p.limit_at_bajada_mbps ?? 1,
      limit_at_subida_mbps: p.limit_at_subida_mbps ?? 1,
      burst_limit_bajada_mbps: p.burst_limit_bajada_mbps ?? '',
      burst_limit_subida_mbps: p.burst_limit_subida_mbps ?? '',
      burst_threshold_mbps: p.burst_threshold_mbps ?? '',
      burst_time_segundos: p.burst_time_segundos ?? '',
      prioridad: p.prioridad ?? 8,
      precio: p.precio ?? 0,
      activo: p.activo !== false,
    });
    setModalAbierto(true);
  };

  const handleGuardarPlan = async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    setGuardando(true);
    setErrorModal('');

    const bajada = parseInt(formPlan.velocidad_bajada_mbps, 10) || 1;
    const subida = parseInt(formPlan.velocidad_subida_mbps, 10) || 1;
    const limitBajada = parseInt(formPlan.limit_at_bajada_mbps, 10) || 1;
    const limitSubida = parseInt(formPlan.limit_at_subida_mbps, 10) || 1;

    if (limitBajada > bajada || limitSubida > subida) {
      setErrorModal('La velocidad garantizada (Limit-At) no puede ser mayor a la velocidad máxima del plan.');
      setGuardando(false);
      return;
    }

    const payload = {
      nombre: formPlan.nombre.trim(),
      descripcion: formPlan.descripcion.trim() || null,
      tecnologia: formPlan.tecnologia,
      velocidad_bajada_mbps: bajada,
      velocidad_subida_mbps: subida,
      limit_at_bajada_mbps: limitBajada,
      limit_at_subida_mbps: limitSubida,
      burst_limit_bajada_mbps: formPlan.burst_limit_bajada_mbps !== '' ? parseInt(formPlan.burst_limit_bajada_mbps, 10) : null,
      burst_limit_subida_mbps: formPlan.burst_limit_subida_mbps !== '' ? parseInt(formPlan.burst_limit_subida_mbps, 10) : null,
      burst_threshold_mbps: formPlan.burst_threshold_mbps !== '' ? parseInt(formPlan.burst_threshold_mbps, 10) : null,
      burst_time_segundos: formPlan.burst_time_segundos !== '' ? parseInt(formPlan.burst_time_segundos, 10) : null,
      prioridad: parseInt(formPlan.prioridad, 10) || 8,
      precio: parseFloat(formPlan.precio) || 0,
      activo: Boolean(formPlan.activo),
    };

    try {
      if (formPlan.id) {
        await api.patch(`/planes/${formPlan.id}`, payload);
        mostrarToast('success', 'Plan Actualizado', `El plan "${payload.nombre}" fue actualizado.`);
      } else {
        await api.post('/planes', payload);
        mostrarToast('success', 'Plan Creado', `El plan "${payload.nombre}" fue registrado.`);
      }
      setModalAbierto(false);
      cargarPlanes();
      onPlanActualizado?.();
    } catch (err) {
      const detail = err.response?.data?.detail;
      let msg = 'Error al guardar el plan de internet.';
      if (typeof detail === 'string') {
        msg = detail;
      } else if (Array.isArray(detail)) {
        msg = detail.map((d) => d.msg || `${d.loc?.slice(1).join('.')}: ${d.type}`).join(', ');
      } else if (err.message) {
        msg = err.message;
      }
      setErrorModal(msg);
    } finally {
      setGuardando(false);
    }
  };

  const toggleEstadoPlan = async (plan) => {
    try {
      const nuevoEstado = !plan.activo;
      await api.patch(`/planes/${plan.id}`, { activo: nuevoEstado });
      mostrarToast(
        'success',
        nuevoEstado ? 'Plan Activado' : 'Plan Desactivado',
        `El plan "${plan.nombre}" fue ${nuevoEstado ? 'activado' : 'desactivado'}.`
      );
      cargarPlanes();
      onPlanActualizado?.();
    } catch (err) {
      mostrarToast('error', 'Error', err.response?.data?.detail || 'No se pudo actualizar el estado.');
    }
  };

  const filtrados = planes.filter(
    (p) =>
      p.nombre?.toLowerCase().includes(buscar.toLowerCase()) ||
      p.tecnologia?.toLowerCase().includes(buscar.toLowerCase())
  );

  return (
    <div className="space-y-5">
      {!embedded ? (
        <PageHeader
          title="Planes"
          icon={Wifi}
          actions={
            <button onClick={abrirModalNuevo} className="btn btn-primary">
              <Plus className="h-3.5 w-3.5" />
              <span>Nuevo Plan</span>
            </button>
          }
        />
      ) : (
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-ink-900">Planes de Internet</h2>
          <button onClick={abrirModalNuevo} className="btn btn-primary text-xs cursor-pointer">
            <Plus className="h-3.5 w-3.5" />
            <span>Nuevo Plan</span>
          </button>
        </div>
      )}

      <DataTableContainer
        search={buscar}
        onSearchChange={setBuscar}
        searchPlaceholder="Buscar plan por nombre o tecnología..."
        count={filtrados.length}
        countLabel="planes"
        loading={cargando}
        skeleton={
          <div role="status" aria-label="Cargando planes">
            <div className="md:hidden divide-y divide-ink-100">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div key={idx} className="p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1.5">
                      <Skeleton className="h-4 w-36" />
                      <Skeleton className="h-3 w-44" />
                    </div>
                    <Skeleton className="h-5 w-16 rounded-md" />
                  </div>
                  <div className="flex items-center justify-between">
                    <Skeleton className="h-3.5 w-32" />
                    <Skeleton className="h-4 w-24" />
                  </div>
                  <div className="flex items-center justify-between pt-2 border-t border-ink-100">
                    <Skeleton className="h-5 w-24 rounded-md" />
                    <div className="flex items-center gap-2">
                      <Skeleton className="h-8 w-8 rounded-lg" />
                      <Skeleton className="h-8 w-8 rounded-lg" />
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-ink-50/70 border-b border-ink-200">
                    <Th>Nombre del Plan</Th>
                    <Th>Velocidad (Bajada / Subida)</Th>
                    <Th>Prioridad</Th>
                    <Th>Tecnología</Th>
                    <Th>Tarifa Mensual</Th>
                    <Th>Estado</Th>
                    <Th align="right">Acciones</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  <SkeletonTableRows
                    rows={5}
                    columns={[
                      { type: 'title-sub', tdClass: 'px-5 py-3' },
                      { type: 'mono', tdClass: 'px-5 py-3' },
                      { type: 'mono-sm', tdClass: 'px-5 py-3' },
                      { type: 'badge', tdClass: 'px-5 py-3' },
                      { type: 'mono', tdClass: 'px-5 py-3' },
                      { type: 'badge', tdClass: 'px-5 py-3' },
                      { type: 'actions-2', align: 'right', tdClass: 'px-5 py-3' },
                    ]}
                  />
                </tbody>
              </table>
            </div>
          </div>
        }
        empty={
          filtrados.length === 0 ? (
            <EmptyState
              icon={Wifi}
              title="No se encontraron planes"
              description={
                buscar
                  ? 'Ningún plan coincide con el término de búsqueda.'
                  : 'Registra el primer plan de internet para asignarlo a tus clientes.'
              }
              action={
                buscar ? (
                  <button
                    type="button"
                    onClick={() => setBuscar('')}
                    className="btn btn-secondary text-xs cursor-pointer"
                  >
                    Limpiar búsqueda
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={abrirModalNuevo}
                    className="btn btn-primary text-xs cursor-pointer"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>Nuevo Plan</span>
                  </button>
                )
              }
            />
          ) : null
        }
      >
        {/* Vista móvil compacta */}
        <div className="md:hidden divide-y divide-ink-100">
          {filtrados.map((p) => (
            <div key={p.id} className="p-4 space-y-2.5 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-sm text-ink-900 truncate">{p.nombre}</p>
                  {p.descripcion && (
                    <p className="text-[11px] text-ink-500 truncate mt-0.5">{p.descripcion}</p>
                  )}
                </div>
                <Badge tone={p.activo ? 'ok' : 'bad'}>
                  {p.activo ? 'Activo' : 'Inactivo'}
                </Badge>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-mono font-bold text-brand-700 tabular">
                  ↓ {p.velocidad_bajada_mbps}M / ↑ {p.velocidad_subida_mbps}M · P{p.prioridad ?? 8}
                </span>
                <span className="font-mono tabular font-semibold text-sm text-ink-900">
                  ${parseFloat(p.precio || 0).toFixed(2)} MXN
                </span>
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-ink-100">
                <Badge
                  tone={
                    p.tecnologia === 'fibra_optica' || p.tecnologia === 'fibra'
                      ? 'brand'
                      : 'ink'
                  }
                >
                  {p.tecnologia === 'fibra_optica' || p.tecnologia === 'fibra'
                    ? 'Fibra óptica'
                    : 'Inalámbrico'}
                </Badge>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => abrirModalEditar(p)}
                    className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 text-ink-600 hover:text-brand-600 cursor-pointer"
                    title="Editar plan"
                  >
                    <Edit className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleEstadoPlan(p)}
                    className={`grid h-8 w-8 place-items-center rounded-lg border border-ink-200 cursor-pointer ${
                      p.activo ? 'text-ink-600 hover:text-amber-600' : 'text-emerald-600 hover:text-emerald-700'
                    }`}
                    title={p.activo ? 'Desactivar plan' : 'Activar plan'}
                  >
                    {p.activo ? <XCircle className="w-4 h-4" /> : <CheckCircle className="w-4 h-4" />}
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Vista escritorio */}
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-ink-50/70 border-b border-ink-200">
                <Th>Nombre del Plan</Th>
                <Th>Velocidad (Bajada / Subida)</Th>
                <Th>Prioridad</Th>
                <Th>Tecnología</Th>
                <Th>Tarifa Mensual</Th>
                <Th>Estado</Th>
                <Th align="right">Acciones</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {filtrados.map((p) => (
                <tr key={p.id} className="hover:bg-ink-50/70">
                  <td className="px-5 py-3">
                    <div className="font-semibold text-ink-900">{p.nombre}</div>
                    {p.descripcion && (
                      <div className="text-[11px] text-ink-500">{p.descripcion}</div>
                    )}
                  </td>
                  <td className="px-5 py-3 font-mono font-bold text-brand-700">
                    {p.velocidad_bajada_mbps}M / {p.velocidad_subida_mbps}M
                  </td>
                  <td className="px-5 py-3 font-mono text-xs text-ink-700">
                    P{p.prioridad ?? 8}
                  </td>
                  <td className="px-5 py-3">
                    <Badge
                      tone={
                        p.tecnologia === 'fibra_optica' || p.tecnologia === 'fibra'
                          ? 'brand'
                          : 'ink'
                      }
                    >
                      {p.tecnologia === 'fibra_optica' || p.tecnologia === 'fibra'
                        ? 'Fibra óptica'
                        : 'Inalámbrico'}
                    </Badge>
                  </td>
                  <td className="px-5 py-3 font-mono tabular font-semibold text-ink-900">
                    ${parseFloat(p.precio || 0).toFixed(2)} MXN
                  </td>
                  <td className="px-5 py-3">
                    <Badge tone={p.activo ? 'ok' : 'bad'}>
                      {p.activo ? 'Activo' : 'Inactivo'}
                    </Badge>
                  </td>
                  <td className="px-5 py-3 text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => abrirModalEditar(p)}
                        className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 text-ink-500 hover:text-brand-600 hover:bg-brand-50 cursor-pointer transition-colors"
                        title="Editar plan"
                      >
                        <Edit className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleEstadoPlan(p)}
                        className={`grid h-8 w-8 place-items-center rounded-lg border border-ink-200 cursor-pointer transition-colors ${
                          p.activo
                            ? 'text-ink-500 hover:text-amber-600 hover:bg-amber-50'
                            : 'text-emerald-600 hover:text-emerald-700 hover:bg-emerald-50'
                        }`}
                        title={p.activo ? 'Desactivar plan' : 'Activar plan'}
                      >
                        {p.activo ? <XCircle className="w-3.5 h-3.5" /> : <CheckCircle className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DataTableContainer>

      {modalAbierto && (
        <Modal
          open={true}
          onClose={() => setModalAbierto(false)}
          title={formPlan.id ? 'Editar Plan de Internet' : 'Nuevo Plan de Internet'}
          size="lg"
          icon={Wifi}
          footer={
            <div className="flex items-center justify-end gap-3 w-full">
              <button
                type="button"
                onClick={() => setModalAbierto(false)}
                disabled={guardando}
                className="btn btn-ghost text-xs"
              >
                Cancelar
              </button>
              <button
                type="submit"
                form="form-plan-modal"
                disabled={guardando}
                className="btn btn-primary text-xs min-w-[120px] cursor-pointer"
              >
                {guardando ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <span>Guardar Plan</span>}
              </button>
            </div>
          }
        >
          {errorModal && (
            <div className="mb-4">
              <AlertBanner type="error" message={errorModal} />
            </div>
          )}

          <form id="form-plan-modal" onSubmit={handleGuardarPlan} className="space-y-4 text-xs">
            <div className="p-4 bg-white rounded-lg border border-ink-200 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label">Nombre del Plan *</label>
                  <input
                    type="text"
                    required
                    placeholder="Ej. Plan Residencial 6 Mbps"
                    value={formPlan.nombre}
                    onChange={(e) => setFormPlan({ ...formPlan, nombre: e.target.value })}
                    className="input font-medium"
                  />
                </div>
                <div>
                  <label className="label">Descripción (para recibo)</label>
                  <input
                    type="text"
                    placeholder="Ej. Internet banda ancha 6M/3M"
                    value={formPlan.descripcion}
                    onChange={(e) => setFormPlan({ ...formPlan, descripcion: e.target.value })}
                    className="input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="label">Tecnología *</label>
                  <select
                    value={formPlan.tecnologia}
                    onChange={(e) => setFormPlan({ ...formPlan, tecnologia: e.target.value })}
                    className="input font-medium"
                  >
                    <option value="inalambrico">Inalámbrico (WISP)</option>
                    <option value="fibra_optica">Fibra óptica (FTTH)</option>
                  </select>
                </div>

                <div>
                  <label className="label">Tarifa Mensual (MXN) *</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    required
                    value={formPlan.precio}
                    onChange={(e) => setFormPlan({ ...formPlan, precio: e.target.value })}
                    className="input font-mono font-bold text-ink-900"
                  />
                </div>

                <div>
                  <label className="label">Prioridad MikroTik (1 a 8) *</label>
                  <select
                    value={formPlan.prioridad}
                    onChange={(e) => setFormPlan({ ...formPlan, prioridad: e.target.value })}
                    className="input font-mono"
                  >
                    {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                      <option key={n} value={n}>
                        Prioridad {n} {n === 1 ? '(Alta)' : n === 8 ? '(Baja/Normal)' : ''}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="border-t border-ink-100 pt-3">
                <div className="text-[11px] font-semibold text-ink-600 mb-2">
                  Velocidad Máxima (max-limit) y Garantizada (limit-at)
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div>
                    <label className="label">Max Bajada (Mbps) *</label>
                    <input
                      type="number"
                      min="1"
                      required
                      value={formPlan.velocidad_bajada_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, velocidad_bajada_mbps: e.target.value })}
                      className="input font-mono font-bold text-brand-700"
                    />
                  </div>
                  <div>
                    <label className="label">Max Subida (Mbps) *</label>
                    <input
                      type="number"
                      min="1"
                      required
                      value={formPlan.velocidad_subida_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, velocidad_subida_mbps: e.target.value })}
                      className="input font-mono font-bold text-brand-700"
                    />
                  </div>
                  <div>
                    <label className="label">Limit-At Bajada (Mbps) *</label>
                    <input
                      type="number"
                      min="1"
                      required
                      value={formPlan.limit_at_bajada_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, limit_at_bajada_mbps: e.target.value })}
                      className="input font-mono"
                    />
                  </div>
                  <div>
                    <label className="label">Limit-At Subida (Mbps) *</label>
                    <input
                      type="number"
                      min="1"
                      required
                      value={formPlan.limit_at_subida_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, limit_at_subida_mbps: e.target.value })}
                      className="input font-mono"
                    />
                  </div>
                </div>
              </div>

              <div className="border-t border-ink-100 pt-3">
                <div className="text-[11px] font-semibold text-ink-600 mb-2">
                  Ráfaga Opcional (Burst Limit, Umbral y Tiempo)
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div>
                    <label className="label">Burst Bajada (Mbps)</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Opcional"
                      value={formPlan.burst_limit_bajada_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, burst_limit_bajada_mbps: e.target.value })}
                      className="input font-mono"
                    />
                  </div>
                  <div>
                    <label className="label">Burst Subida (Mbps)</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Opcional"
                      value={formPlan.burst_limit_subida_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, burst_limit_subida_mbps: e.target.value })}
                      className="input font-mono"
                    />
                  </div>
                  <div>
                    <label className="label">Burst Threshold (Mbps)</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Opcional"
                      value={formPlan.burst_threshold_mbps}
                      onChange={(e) => setFormPlan({ ...formPlan, burst_threshold_mbps: e.target.value })}
                      className="input font-mono"
                    />
                  </div>
                  <div>
                    <label className="label">Burst Time (seg)</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Ej. 16"
                      value={formPlan.burst_time_segundos}
                      onChange={(e) => setFormPlan({ ...formPlan, burst_time_segundos: e.target.value })}
                      className="input font-mono"
                    />
                  </div>
                </div>
              </div>
            </div>
          </form>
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
