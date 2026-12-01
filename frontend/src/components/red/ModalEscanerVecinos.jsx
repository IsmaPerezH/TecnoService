// Escaner MNDP/LLDP para detectar routers y antenas vecinas en la red.
import React, { useState, useEffect, useCallback } from 'react';
import {
  Radar,
  RefreshCw,
  CheckCircle2,
  Plus,
  Router as RouterIcon,
  Radio,
  Loader2,
} from 'lucide-react';
import { Modal, AlertBanner, EmptyState, SkeletonTable } from '../ui';
import api from '../../services/api';

// Modal que consulta los equipos vecinos de un MikroTik y permite registrarlos como AP o router.
export default function ModalEscanerVecinos({
  open,
  onClose,
  routers = [],
  routerInicialId = null,
  onEquipoRegistrado,
}) {
  const routersReales = routers.filter((r) => !r.esVirtual);
  const [routerId, setRouterId] = useState(() => routerInicialId || routersReales[0]?.id || '');
  const [escaneando, setEscaneando] = useState(false);
  const [vecinos, setVecinos] = useState([]);
  const [error, setError] = useState('');
  const [mensajeOk, setMensajeOk] = useState('');
  const [registrandoClave, setRegistrandoClave] = useState(null);
  const [formRouterIdx, setFormRouterIdx] = useState(null);
  const [credencialesRouter, setCredencialesRouter] = useState({
    usuario: 'admin',
    password: '',
    puerto: 8728,
  });

  useEffect(() => {
    if (!open) return;
    let activo = true;
    const idValido =
      routersReales.find((r) => r.id === routerInicialId)?.id ||
      routersReales[0]?.id ||
      '';
    queueMicrotask(() => {
      if (!activo) return;
      setRouterId(idValido);
      setMensajeOk('');
      setError('');
      setFormRouterIdx(null);
    });
    return () => {
      activo = false;
    };
  }, [open, routerInicialId, routersReales]);

  // Solicita al backend la lista de equipos vecinos detectados por el router elegido.
  const ejecutarEscaneo = useCallback(async (idObjetivo) => {
    const id = idObjetivo || routerId;
    if (!id) return;
    setEscaneando(true);
    setError('');
    setVecinos([]);
    try {
      const res = await api.get(`/routers/${id}/vecinos`);
      setVecinos(res.data?.vecinos || []);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          'No se pudo escanear la tabla de vecinos (MNDP/LLDP) en el router seleccionado.'
      );
    } finally {
      setEscaneando(false);
    }
  }, [routerId]);

  useEffect(() => {
    if (!open || !routerId) return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) ejecutarEscaneo(routerId);
    });
    return () => {
      activo = false;
    };
  }, [open, routerId, ejecutarEscaneo]);

  // Da de alta un equipo vecino detectado como antena o punto de acceso del router actual.
  const registrarComoSector = async (vecino, idx) => {
    const clave = `sec-${idx}`;
    setRegistrandoClave(clave);
    setError('');
    setMensajeOk('');
    try {
      await api.post('/sectores', {
        nombre: vecino.identity || `AP ${vecino.ip || idx + 1}`,
        tipo_antena: 'emisor',
        ip_antena: vecino.ip || null,
        mac: vecino.mac || null,
        router_id: Number(routerId) || null,
        descripcion: `Detectado vía MNDP en interfaz ${vecino.interfaz || 'N/A'} (${vecino.plataforma})`,
        activo: true,
      });
      setMensajeOk(`AP "${vecino.identity}" vinculado al router correctamente.`);
      await ejecutarEscaneo(routerId);
      onEquipoRegistrado?.();
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo registrar el punto de acceso.');
    } finally {
      setRegistrandoClave(null);
    }
  };

  // Registra un equipo vecino MikroTik como router con sus credenciales de acceso API.
  const registrarComoRouter = async (vecino, idx) => {
    if (!vecino.ip) {
      setError('El equipo detectado no reportó dirección IPv4. Asígnale una IP en WinBox primero.');
      return;
    }
    const clave = `rtr-${idx}`;
    setRegistrandoClave(clave);
    setError('');
    setMensajeOk('');
    try {
      await api.post('/routers', {
        nombre: vecino.identity || `MikroTik ${vecino.ip}`,
        host: vecino.ip,
        puerto: Number(credencialesRouter.puerto) || 8728,
        usuario: credencialesRouter.usuario.trim() || 'admin',
        password: credencialesRouter.password,
        modelo_hardware: vecino.modelo || vecino.plataforma || 'MikroTik RouterOS',
        descripcion: `Detectado vía MNDP desde interfaz ${vecino.interfaz || 'N/A'}`,
      });
      setMensajeOk(`Router "${vecino.identity}" registrado correctamente.`);
      setFormRouterIdx(null);
      setCredencialesRouter({ usuario: 'admin', password: '', puerto: 8728 });
      await ejecutarEscaneo(routerId);
      onEquipoRegistrado?.();
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo registrar el router MikroTik.');
    } finally {
      setRegistrandoClave(null);
    }
  };

  const renderFormCredenciales = (v, idx) => (
    <div className="flex flex-wrap items-end gap-3 text-xs pt-1">
      <div>
        <label htmlFor={`escaner-user-${idx}`} className="block text-[11px] font-medium text-ink-600 mb-1">
          Usuario API
        </label>
        <input
          id={`escaner-user-${idx}`}
          type="text"
          className="input py-1.5 px-2.5 text-xs w-32 bg-white"
          value={credencialesRouter.usuario}
          onChange={(e) =>
            setCredencialesRouter({
              ...credencialesRouter,
              usuario: e.target.value,
            })
          }
        />
      </div>
      <div>
        <label htmlFor={`escaner-pass-${idx}`} className="block text-[11px] font-medium text-ink-600 mb-1">
          Contraseña API
        </label>
        <input
          id={`escaner-pass-${idx}`}
          type="password"
          className="input py-1.5 px-2.5 text-xs w-36 bg-white"
          placeholder="Opcional"
          value={credencialesRouter.password}
          onChange={(e) =>
            setCredencialesRouter({
              ...credencialesRouter,
              password: e.target.value,
            })
          }
        />
      </div>
      <div>
        <label htmlFor={`escaner-port-${idx}`} className="block text-[11px] font-medium text-ink-600 mb-1">
          Puerto API
        </label>
        <input
          id={`escaner-port-${idx}`}
          type="number"
          className="input py-1.5 px-2.5 text-xs w-24 font-mono tabular bg-white"
          value={credencialesRouter.puerto}
          onChange={(e) =>
            setCredencialesRouter({
              ...credencialesRouter,
              puerto: e.target.value,
            })
          }
        />
      </div>
      <button
        type="button"
        onClick={() => registrarComoRouter(v, idx)}
        disabled={registrandoClave !== null}
        className="btn btn-primary py-1.5 px-3 text-xs inline-flex items-center gap-1.5 cursor-pointer"
      >
        {registrandoClave === `rtr-${idx}` ? (
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
        ) : (
          <Plus className="w-3.5 h-3.5" />
        )}
        <span>Guardar Router</span>
      </button>
    </div>
  );

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Escanear equipos en la red (MNDP / LLDP)"
      size="xl"
      icon={Radar}
      footer={
        <div className="flex items-center justify-between gap-3 w-full">
          <span className="text-[11px] text-ink-500">
            Lee la tabla de vecinos físicos (/ip/neighbor) directamente del router MikroTik.
          </span>
          <button type="button" onClick={onClose} className="btn btn-secondary text-xs cursor-pointer">
            Cerrar
          </button>
        </div>
      }
    >
      <div className="space-y-4">
        {/* Barra superior: Selector de router origen + botón escanear */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-lg bg-ink-50/70 border border-ink-200">
          <div className="flex items-center gap-2.5 flex-1">
            <label htmlFor="escaner-router-origen" className="text-xs font-medium text-ink-700 whitespace-nowrap">
              Escanear desde:
            </label>
            {routersReales.length > 0 ? (
              <select
                id="escaner-router-origen"
                value={routerId}
                onChange={(e) => setRouterId(Number(e.target.value))}
                className="input py-1.5 text-xs max-w-xs bg-white"
                disabled={escaneando}
              >
                {routersReales.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.nombre} ({r.host})
                  </option>
                ))}
              </select>
            ) : (
              <span className="text-xs text-ink-500">No hay routers registrados</span>
            )}
          </div>

          <button
            type="button"
            onClick={() => ejecutarEscaneo(routerId)}
            disabled={escaneando || !routerId}
            className="btn btn-primary text-xs inline-flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${escaneando ? 'animate-spin' : ''}`} />
            <span>{escaneando ? 'Escaneando...' : 'Escanear ahora'}</span>
          </button>
        </div>

        {error && <AlertBanner type="error" message={error} onDismiss={() => setError('')} />}
        {mensajeOk && (
          <AlertBanner type="success" message={mensajeOk} onDismiss={() => setMensajeOk('')} />
        )}

        {/* Resultados */}
        {escaneando ? (
          <div className="rounded-lg border border-ink-200 overflow-hidden">
            <SkeletonTable rows={4} cols={4} showHeader={true} mobileCards={true} />
          </div>
        ) : vecinos.length === 0 ? (
          <div className="rounded-lg border border-ink-200 bg-white">
            <EmptyState
              icon={Radar}
              title="Sin equipos vecinos detectados"
              description="Verifica que MNDP / LLDP esté activo en las interfaces de tus antenas y routers."
              action={
                routerId && (
                  <button
                    type="button"
                    onClick={() => ejecutarEscaneo(routerId)}
                    className="btn btn-secondary text-xs cursor-pointer"
                  >
                    Reintentar escaneo
                  </button>
                )
              }
            />
          </div>
        ) : (
          <div className="border border-ink-200 rounded-lg overflow-hidden bg-white">
            {/* Vista móvil para técnicos en campo */}
            <div className="md:hidden divide-y divide-ink-100">
              {vecinos.map((v, idx) => (
                <div key={`${v.ip}-${v.mac}-${idx}`} className="p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold text-sm text-ink-900 truncate">{v.identity}</p>
                      <p className="text-[11px] text-ink-500 truncate">
                        {v.plataforma}
                        {v.modelo ? ` · ${v.modelo}` : ''}
                      </p>
                    </div>
                    <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-ink-100 text-ink-700 shrink-0">
                      {v.interfaz || '—'}
                    </span>
                  </div>

                  <div className="flex items-center justify-between font-mono text-[11px] text-ink-700 tabular">
                    <span>{v.ip || 'Sin IP'}</span>
                    <span className="text-ink-400">{v.mac || '—'}</span>
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-ink-100">
                    {v.ya_registrado ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium">
                        <CheckCircle2 className="w-3 h-3" />
                        {v.registrado_como === 'router' ? 'Router registrado' : 'AP registrado'}
                      </span>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => registrarComoSector(v, idx)}
                          disabled={registrandoClave !== null}
                          className="btn btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5 cursor-pointer"
                        >
                          {registrandoClave === `sec-${idx}` ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Radio className="w-3.5 h-3.5 text-ink-500" />
                          )}
                          <span>+ Vincular AP</span>
                        </button>
                        {v.es_mikrotik && (
                          <button
                            type="button"
                            onClick={() => setFormRouterIdx(formRouterIdx === idx ? null : idx)}
                            disabled={registrandoClave !== null}
                            className="btn btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5 cursor-pointer"
                          >
                            <RouterIcon className="w-3.5 h-3.5 text-ink-500" />
                            <span>+ Router</span>
                          </button>
                        )}
                      </>
                    )}
                  </div>

                  {formRouterIdx === idx && (
                    <div className="p-3 rounded-lg bg-ink-50 border border-ink-200">
                      {renderFormCredenciales(v, idx)}
                    </div>
                  )}
                </div>
              ))}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-ink-50 border-b border-ink-200 text-[12px] font-medium text-ink-500">
                    <th className="py-2.5 px-4">Equipo / Modelo</th>
                    <th className="py-2.5 px-3">IP / MAC</th>
                    <th className="py-2.5 px-3">Interfaz</th>
                    <th className="py-2.5 px-4 text-right">Acción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 text-xs">
                  {vecinos.map((v, idx) => (
                    <React.Fragment key={`${v.ip}-${v.mac}-${idx}`}>
                      <tr className="hover:bg-ink-50/50">
                        <td className="py-2.5 px-4">
                          <div className="font-semibold text-ink-900">{v.identity}</div>
                          <div className="text-[11px] text-ink-500">
                            {v.plataforma}
                            {v.modelo ? ` · ${v.modelo}` : ''}
                          </div>
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[11px] text-ink-700 tabular">
                          <div>{v.ip || 'Sin IP'}</div>
                          <div className="text-ink-400">{v.mac || '—'}</div>
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[11px] text-ink-600">
                          {v.interfaz || '—'}
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          {v.ya_registrado ? (
                            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium">
                              <CheckCircle2 className="w-3 h-3" />
                              {v.registrado_como === 'router' ? 'Router registrado' : 'AP registrado'}
                            </span>
                          ) : (
                            <div className="inline-flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => registrarComoSector(v, idx)}
                                disabled={registrandoClave !== null}
                                className="btn btn-secondary py-1 px-2.5 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                                title="Vincular como Antena / Punto de Acceso"
                              >
                                {registrandoClave === `sec-${idx}` ? (
                                  <Loader2 className="w-3 h-3 animate-spin" />
                                ) : (
                                  <Radio className="w-3 h-3 text-ink-500" />
                                )}
                                <span>+ AP</span>
                              </button>
                              {v.es_mikrotik && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setFormRouterIdx(formRouterIdx === idx ? null : idx)
                                  }
                                  disabled={registrandoClave !== null}
                                  className="btn btn-secondary py-1 px-2.5 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                                  title="Registrar como Router MikroTik"
                                >
                                  <RouterIcon className="w-3 h-3 text-ink-500" />
                                  <span>+ Router</span>
                                </button>
                              )}
                            </div>
                          )}
                        </td>
                      </tr>

                      {formRouterIdx === idx && (
                        <tr className="bg-ink-50/80">
                          <td colSpan={4} className="p-3.5 border-t border-ink-200">
                            {renderFormCredenciales(v, idx)}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
