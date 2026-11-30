import React, { useState, useMemo } from 'react';
import {
  Radio,
  Plus,
  Copy,
  Check,
  Eye,
  EyeOff,
  Edit,
  Trash2,
  MapPin,
} from 'lucide-react';
import { EmptyState, ToastNotification, ConfirmModal, SearchInput, FilterPills, SkeletonTableRows } from '../ui';
import ModalAntena from './ModalAntena';
import api from '../../services/api';

export default function TablaAntenas({
  antenas = [],
  routers = [],
  loading = false,
  onRecargar,
  modalAntena: modalAntenaProp,
  setModalAntena: setModalAntenaProp,
}) {
  const [busqueda, setBusqueda] = useState('');
  const [filtroTipo, setFiltroTipo] = useState('todos');
  const [modalAntenaLocal, setModalAntenaLocal] = useState(null);
  const modalAntena = modalAntenaProp !== undefined ? modalAntenaProp : modalAntenaLocal;
  const setModalAntena = setModalAntenaProp || setModalAntenaLocal;
  const [copiado, setCopiado] = useState(null);
  const [passwordsVisibles, setPasswordsVisibles] = useState({});
  const [clavesVisibles, setClavesVisibles] = useState({});
  const [eliminandoId, setEliminandoId] = useState(null);
  const [antenaAEliminar, setAntenaAEliminar] = useState(null);
  const [msg, setMsg] = useState(null);

  const copiarTexto = (txt, idKey) => {
    if (!txt) return;
    navigator.clipboard.writeText(txt);
    setCopiado(idKey);
    setTimeout(() => setCopiado(null), 2000);
  };

  const togglePassword = (id) => {
    setPasswordsVisibles((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const toggleClave = (id) => {
    setClavesVisibles((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleEliminar = (antena) => {
    setAntenaAEliminar(antena);
  };

  const confirmarEliminarAntena = async () => {
    if (!antenaAEliminar) return;
    setEliminandoId(antenaAEliminar.id);
    try {
      await api.delete(`/sectores/${antenaAEliminar.id}`);
      setAntenaAEliminar(null);
      setMsg({ type: 'success', text: `Antena "${antenaAEliminar.nombre}" eliminada correctamente.` });
      onRecargar();
    } catch (err) {
      setAntenaAEliminar(null);
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'Error al eliminar la antena.',
      });
    } finally {
      setEliminandoId(null);
    }
  };

  const antenasFiltradas = useMemo(() => {
    return antenas.filter((a) => {
      if (filtroTipo !== 'todos' && a.tipo_antena !== filtroTipo) return false;
      if (!busqueda) return true;
      const q = busqueda.toLowerCase();
      return (
        a.nombre?.toLowerCase().includes(q) ||
        a.ip_antena?.toLowerCase().includes(q) ||
        a.mac?.toLowerCase().includes(q) ||
        a.ssid?.toLowerCase().includes(q) ||
        a.pais?.toLowerCase().includes(q) ||
        a.router_nombre?.toLowerCase().includes(q)
      );
    });
  }, [antenas, busqueda, filtroTipo]);

  return (
    <div className="space-y-6">
      <div className="card overflow-hidden">
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 border-b border-ink-100 px-5 py-3.5">
          <SearchInput
            value={busqueda}
            onChange={setBusqueda}
            placeholder="Buscar por nombre, IP, MAC, SSID..."
          />

          <FilterPills
            value={filtroTipo}
            onChange={setFiltroTipo}
            options={[
              { id: 'todos', label: 'Todos' },
              { id: 'repetidor', label: 'Repetidores' },
              { id: 'ptp', label: 'PtP' },
            ]}
          />
        </div>

        {loading ? (
          <div role="status" aria-label="Cargando antenas principales" className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th className="px-5 py-3">Antena</th>
                  <th className="px-4 py-3">Tipo</th>
                  <th className="px-4 py-3">IP / MAC</th>
                  <th className="px-4 py-3">SSID / Radio</th>
                  <th className="px-4 py-3">Acceso Web/SSH</th>
                  <th className="px-4 py-3">Clave Enlace (PSK)</th>
                  <th className="px-4 py-3">País</th>
                  <th className="px-4 py-3">Router Asignado</th>
                  <th className="px-3 py-3 text-center">Clientes</th>
                  <th className="px-4 py-3 text-center">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                <SkeletonTableRows
                  rows={5}
                  columns={[
                    { type: 'title-sub', tdClass: 'px-5 py-3.5' },
                    { type: 'badge', tdClass: 'px-4 py-3.5' },
                    { type: 'title-sub', tdClass: 'px-4 py-3.5' },
                    { type: 'title-sub', tdClass: 'px-4 py-3.5' },
                    { type: 'mono', tdClass: 'px-4 py-3.5' },
                    { type: 'mono', tdClass: 'px-4 py-3.5' },
                    { type: 'text', width: 'w-16', tdClass: 'px-4 py-3.5' },
                    { type: 'text', width: 'w-28', tdClass: 'px-4 py-3.5' },
                    { type: 'mono-sm', align: 'center', tdClass: 'px-3 py-3.5' },
                    { type: 'actions-2', align: 'center', tdClass: 'px-4 py-3.5' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        ) : antenasFiltradas.length === 0 ? (
          <EmptyState
            icon={Radio}
            title="No se encontraron antenas"
            description="Registra una antena principal para vincular clientes y enlaces."
            action={
              <button
                onClick={() => setModalAntena('nueva')}
                className="btn btn-primary text-xs"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Registrar Antena</span>
              </button>
            }
          />
        ) : (
          <>
            {/* Vista móvil para técnicos en torre */}
            <div className="md:hidden divide-y divide-ink-100">
              {antenasFiltradas.map((a) => {
                const passVisible = passwordsVisibles[a.id];
                const claveVisible = clavesVisibles[a.id];

                return (
                  <div
                    key={a.id}
                    className={`p-4 space-y-2.5 text-xs ${!a.activo ? 'opacity-60 bg-ink-50/30' : ''}`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-semibold text-sm text-ink-900 truncate">{a.nombre}</p>
                        {a.latitud != null && a.longitud != null && (
                          <a
                            href={`https://www.google.com/maps?q=${a.latitud},${a.longitud}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="mt-0.5 inline-flex items-center gap-1 font-mono text-[10px] text-brand-600 hover:underline"
                          >
                            <MapPin className="h-3 w-3 shrink-0" />
                            <span>
                              {Number(a.latitud).toFixed(5)}, {Number(a.longitud).toFixed(5)}
                            </span>
                          </a>
                        )}
                      </div>
                      <span className="rounded-md border border-ink-200 bg-ink-50 px-2 py-0.5 text-[11px] font-medium text-ink-700 shrink-0">
                        {a.tipo_antena === 'ptp' ? 'PtP' : 'Repetidor'}
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-2 rounded-lg border border-ink-100 bg-ink-50/60 p-2.5 text-[11px]">
                      <div className="min-w-0">
                        <span className="text-[10px] text-ink-500 block">IP / MAC</span>
                        <div className="flex items-center gap-1.5 font-mono text-ink-900">
                          <span className="truncate">{a.ip_antena || '—'}</span>
                          {a.ip_antena && (
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.ip_antena, `m-ip-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600 shrink-0 cursor-pointer"
                              aria-label="Copiar IP"
                            >
                              {copiado === `m-ip-${a.id}` ? (
                                <Check className="h-3.5 w-3.5 text-emerald-600" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                            </button>
                          )}
                        </div>
                        {a.mac && (
                          <span className="font-mono text-[10px] text-ink-500 block truncate">
                            {a.mac}
                          </span>
                        )}
                      </div>

                      <div className="min-w-0">
                        <span className="text-[10px] text-ink-500 block">SSID / Radio</span>
                        <span className="font-mono font-semibold text-ink-900 block truncate">
                          {a.ssid || '—'}
                        </span>
                        <span className="font-mono text-[10px] text-ink-500 block truncate">
                          {[a.frecuencia, a.canal].filter(Boolean).join(' · ') || '—'}
                        </span>
                      </div>

                      <div className="min-w-0">
                        <span className="text-[10px] text-ink-500 block">Acceso Web/SSH</span>
                        <span className="font-mono text-ink-800 block truncate">
                          {a.usuario || '—'}
                        </span>
                        {a.password && (
                          <div className="flex items-center gap-1.5 font-mono text-[10px] text-ink-600">
                            <span className="truncate">{passVisible ? a.password : '••••••••'}</span>
                            <button
                              type="button"
                              onClick={() => togglePassword(a.id)}
                              className="text-ink-400 hover:text-ink-700 shrink-0 cursor-pointer"
                              aria-label="Ver contraseña"
                            >
                              {passVisible ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                            </button>
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.password, `m-pass-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600 shrink-0 cursor-pointer"
                              aria-label="Copiar contraseña"
                            >
                              {copiado === `m-pass-${a.id}` ? (
                                <Check className="h-3.5 w-3.5 text-emerald-600" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                            </button>
                          </div>
                        )}
                      </div>

                      <div className="min-w-0">
                        <span className="text-[10px] text-ink-500 block">Clave Enlace (PSK)</span>
                        {a.clave_precompartida ? (
                          <div className="flex items-center gap-1.5 font-mono text-ink-800 mt-0.5">
                            <span className="truncate">
                              {claveVisible ? a.clave_precompartida : '••••••••'}
                            </span>
                            <button
                              type="button"
                              onClick={() => toggleClave(a.id)}
                              className="text-ink-400 hover:text-ink-700 shrink-0 cursor-pointer"
                              aria-label="Ver clave enlace"
                            >
                              {claveVisible ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                            </button>
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.clave_precompartida, `m-psk-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600 shrink-0 cursor-pointer"
                              aria-label="Copiar clave enlace"
                            >
                              {copiado === `m-psk-${a.id}` ? (
                                <Check className="h-3.5 w-3.5 text-emerald-600" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                            </button>
                          </div>
                        ) : (
                          <span className="text-ink-400">—</span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-ink-100">
                      <span className="text-[11px] text-ink-600 truncate">
                        Router: <strong className="text-ink-900">{a.router_nombre || 'Sin asignar'}</strong>
                        {' · '}
                        <span className="font-mono tabular">{a.total_clientes ?? 0} cli</span>
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => setModalAntena(a)}
                          className="grid h-8 w-8 place-items-center rounded-lg border border-ink-200 bg-white text-ink-600 hover:text-brand-600 cursor-pointer"
                          title="Editar antena"
                        >
                          <Edit className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          disabled={eliminandoId === a.id}
                          onClick={() => handleEliminar(a)}
                          className="grid h-8 w-8 place-items-center rounded-lg border border-red-200 bg-white text-red-600 hover:bg-red-50 cursor-pointer disabled:opacity-50"
                          title="Eliminar antena"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th className="px-5 py-3">Antena</th>
                  <th className="px-4 py-3">Tipo</th>
                  <th className="px-4 py-3">IP / MAC</th>
                  <th className="px-4 py-3">SSID / Radio</th>
                  <th className="px-4 py-3">Acceso Web/SSH</th>
                  <th className="px-4 py-3">Clave Enlace (PSK)</th>
                  <th className="px-4 py-3">País</th>
                  <th className="px-4 py-3">Router Asignado</th>
                  <th className="px-3 py-3 text-center">Clientes</th>
                  <th className="px-4 py-3 text-center">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {antenasFiltradas.map((a) => {
                  const passVisible = passwordsVisibles[a.id];
                  const claveVisible = clavesVisibles[a.id];

                  return (
                    <tr
                      key={a.id}
                      className={`transition-colors hover:bg-ink-50/80 ${!a.activo ? 'opacity-60 bg-ink-50/30' : ''}`}
                    >
                      <td className="px-5 py-3.5">
                        <div className="font-bold text-ink-900">{a.nombre}</div>
                        {a.latitud != null && a.longitud != null && (
                          <a
                            href={`https://www.google.com/maps?q=${a.latitud},${a.longitud}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="mt-0.5 inline-flex items-center gap-1 font-mono text-[10px] text-brand-600 hover:text-brand-700 hover:underline"
                            title="Ver coordenadas en Google Maps"
                          >
                            <MapPin className="h-2.5 w-2.5 shrink-0" />
                            <span>
                              {Number(a.latitud).toFixed(5)}, {Number(a.longitud).toFixed(5)}
                            </span>
                          </a>
                        )}
                      </td>

                      <td className="px-4 py-3.5 text-ink-700 font-medium text-[12px]">
                        {a.tipo_antena === 'ptp' ? 'PtP' : 'Repetidor'}
                      </td>

                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-1.5 font-mono text-[11px] text-ink-800">
                          <span>{a.ip_antena || '—'}</span>
                          {a.ip_antena && (
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.ip_antena, `ip-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600 cursor-pointer"
                              title="Copiar IP"
                            >
                              {copiado === `ip-${a.id}` ? (
                                <Check className="h-3 w-3 text-emerald-600" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                            </button>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5 font-mono text-[10px] text-ink-400">
                          <span>{a.mac || '—'}</span>
                          {a.mac && (
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.mac, `mac-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600 cursor-pointer"
                              title="Copiar MAC"
                            >
                              {copiado === `mac-${a.id}` ? (
                                <Check className="h-2.5 w-2.5 text-emerald-600" />
                              ) : (
                                <Copy className="h-2.5 w-2.5" />
                              )}
                            </button>
                          )}
                        </div>
                      </td>

                      <td className="px-4 py-3.5">
                        <div className="font-mono text-[11px] font-semibold text-ink-900">
                          {a.ssid || '—'}
                        </div>
                        <div className="text-[10px] text-ink-500 font-mono">
                          {a.frecuencia || ''}
                          {a.frecuencia && a.canal ? ' · ' : ''}
                          {a.canal || ''}
                          {!a.frecuencia && !a.canal ? '—' : ''}
                        </div>
                      </td>

                      <td className="px-4 py-3.5">
                        <div className="font-mono text-[11px] text-ink-700">
                          {a.usuario ? `usr: ${a.usuario}` : '—'}
                        </div>
                        {a.password ? (
                          <div className="flex items-center gap-1 font-mono text-[10px] text-ink-500">
                            <span>{passVisible ? a.password : '••••••••'}</span>
                            <button
                              type="button"
                              onClick={() => togglePassword(a.id)}
                              className="text-ink-400 hover:text-ink-700"
                              title={passVisible ? 'Ocultar' : 'Mostrar'}
                            >
                              {passVisible ? (
                                <EyeOff className="h-3 w-3" />
                              ) : (
                                <Eye className="h-3 w-3" />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.password, `pass-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600"
                              title="Copiar contraseña"
                            >
                              {copiado === `pass-${a.id}` ? (
                                <Check className="h-3 w-3 text-emerald-600" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                            </button>
                          </div>
                        ) : (
                          <div className="text-[10px] text-ink-400">Sin pass</div>
                        )}
                      </td>

                      <td className="px-4 py-3.5">
                        {a.clave_precompartida ? (
                          <div className="flex items-center gap-1 font-mono text-[11px] text-ink-700">
                            <span>{claveVisible ? a.clave_precompartida : '••••••••'}</span>
                            <button
                              type="button"
                              onClick={() => toggleClave(a.id)}
                              className="text-ink-400 hover:text-ink-700"
                              title={claveVisible ? 'Ocultar' : 'Mostrar'}
                            >
                              {claveVisible ? (
                                <EyeOff className="h-3 w-3" />
                              ) : (
                                <Eye className="h-3 w-3" />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => copiarTexto(a.clave_precompartida, `psk-${a.id}`)}
                              className="text-ink-400 hover:text-brand-600"
                              title="Copiar clave"
                            >
                              {copiado === `psk-${a.id}` ? (
                                <Check className="h-3 w-3 text-emerald-600" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                            </button>
                          </div>
                        ) : (
                          <span className="text-ink-400 font-mono text-[11px]">—</span>
                        )}
                      </td>

                      <td className="px-4 py-3.5 text-ink-700 font-medium">
                        {a.pais || 'México'}
                      </td>

                      <td className="px-4 py-3.5">
                        <span className="text-ink-800 font-medium">
                          {a.router_nombre || 'Sin router'}
                        </span>
                      </td>

                      <td className="px-3 py-3.5 text-center font-bold text-ink-700 tabular">
                        {a.total_clientes || 0}
                      </td>

                      <td className="px-4 py-3.5 text-center">
                        <div className="flex items-center justify-center gap-1">
                          <button
                            type="button"
                            onClick={() => setModalAntena(a)}
                            className="p-1 text-ink-400 hover:text-brand-600 rounded transition-colors"
                            title="Editar antena"
                          >
                            <Edit className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleEliminar(a)}
                            disabled={eliminandoId === a.id}
                            className="p-1 text-ink-400 hover:text-red-600 rounded transition-colors"
                            title="Eliminar antena"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </>
        )}
      </div>

      {modalAntena && (
        <ModalAntena
          antena={modalAntena === 'nueva' ? null : modalAntena}
          routers={routers}
          onClose={() => setModalAntena(null)}
          onGuardado={() => {
            setModalAntena(null);
            onRecargar();
          }}
        />
      )}

      {msg && (
        <ToastNotification
          type={msg.type}
          message={msg.text}
          onClose={() => setMsg(null)}
        />
      )}

      <ConfirmModal
        open={Boolean(antenaAEliminar)}
        title="Eliminar antena"
        message={
          antenaAEliminar
            ? `¿Eliminar la antena "${antenaAEliminar.nombre}"? Esta acción no se puede deshacer.`
            : ''
        }
        confirmLabel="Eliminar"
        cancelLabel="Cancelar"
        tone="danger"
        loading={Boolean(eliminandoId)}
        onConfirm={confirmarEliminarAntena}
        onCancel={() => setAntenaAEliminar(null)}
      />
    </div>
  );
}
