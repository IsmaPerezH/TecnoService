import React, { useEffect, useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, Loader2, RefreshCw, Trash2 } from 'lucide-react';
import api from '../../services/api';
import { AlertBanner, Badge, ConfirmModal } from '../ui';

export default function TabDiagnosticoIps({ onNotificar }) {
  const [auditoria, setAuditoria] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [limpiando, setLimpiando] = useState(false);
  const [confirmarLimpieza, setConfirmarLimpieza] = useState(false);
  const [error, setError] = useState('');

  const [hostPing, setHostPing] = useState('');
  const [probandoPing, setProbandoPing] = useState(false);
  const [resPing, setResPing] = useState(null);

  const cargarAuditoria = async () => {
    setCargando(true);
    setError('');
    try {
      const res = await api.get('/monitoreo/auditoria-ips');
      setAuditoria(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudo consultar la auditoría de IPs.');
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarAuditoria();
    });
    return () => {
      activo = false;
    };
  }, []);

  const ejecutarLimpieza = async () => {
    if (limpiando) return;
    setLimpiando(true);
    setError('');
    try {
      const res = await api.post('/monitoreo/limpiar-ips-invalidas');
      const total = res.data?.limpiados || 0;
      setConfirmarLimpieza(false);
      onNotificar?.(
        'success',
        'Limpieza completada',
        total > 0
          ? `Se limpiaron ${total} registro(s) con IP inválida.`
          : 'No había registros pendientes por limpiar.'
      );
      await cargarAuditoria();
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al limpiar IPs inválidas.');
      setConfirmarLimpieza(false);
    } finally {
      setLimpiando(false);
    }
  };

  const probarHost = async (e) => {
    e.preventDefault();
    const target = hostPing.trim();
    if (probandoPing || !target) return;
    setProbandoPing(true);
    setResPing(null);
    try {
      const res = await api.get('/monitoreo/diagnostico-rapido', { params: { host: target } });
      setResPing(res.data);
    } catch (err) {
      setResPing({
        host: target,
        valida: false,
        motivo_invalida: err.response?.data?.detail || 'No se pudo ejecutar el diagnóstico.',
        en_linea: false,
        latencia_ms: null,
      });
    } finally {
      setProbandoPing(false);
    }
  };

  const resumen = auditoria?.resumen;
  const entorno = auditoria?.entorno;
  const invalidas = auditoria?.invalidas || [];
  const duplicadas = auditoria?.duplicadas || [];

  return (
    <div className="space-y-5 text-xs">
      {error && <AlertBanner type="error" message={error} />}

      <div className="card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-ink-900">Diagnóstico rápido (Ping)</h3>
            <p className="text-[11px] text-ink-500">
              Verifica formato válido y conectividad ICMP desde el servidor ({entorno?.sistema_operativo || 'servidor'}).
            </p>
          </div>
          {entorno && !entorno.ping_disponible && (
            <Badge tone="warn">Sin binario ping en servidor</Badge>
          )}
        </div>

        <form onSubmit={probarHost} className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={hostPing}
            onChange={(e) => setHostPing(e.target.value)}
            placeholder="Ej. 192.168.10.1 o 8.8.8.8"
            className="input font-mono flex-1 min-w-[200px]"
          />
          <button
            type="submit"
            disabled={probandoPing || !hostPing.trim()}
            className="btn btn-primary text-xs flex items-center gap-1.5"
          >
            {probandoPing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Activity className="w-3.5 h-3.5" />}
            <span>Probar</span>
          </button>
        </form>

        {resPing && (
          <div className="p-3 rounded-lg border border-ink-200 bg-ink-50 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="font-mono font-semibold text-ink-900">{resPing.host}</span>
              {!resPing.valida ? (
                <Badge tone="bad">IP inválida</Badge>
              ) : resPing.en_linea ? (
                <Badge tone="ok">En línea</Badge>
              ) : (
                <Badge tone="bad">Sin respuesta</Badge>
              )}
            </div>
            <span className="text-[11px] text-ink-600 font-mono tabular">
              {!resPing.valida
                ? resPing.motivo_invalida
                : resPing.en_linea
                  ? `Latencia: ${resPing.latencia_ms ?? 1} ms`
                  : 'Sin respuesta ICMP (revisa red local o VPN)'}
            </span>
          </div>
        )}
      </div>

      <div className="card p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-ink-900">Auditoría y limpieza de IPs</h3>
            <p className="text-[11px] text-ink-500">
              Detecta direcciones de red (.0), broadcast (.255), loopback o duplicadas en clientes, antenas y routers.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={cargarAuditoria}
              disabled={cargando}
              className="btn btn-secondary text-xs flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${cargando ? 'animate-spin' : ''}`} />
              <span>Analizar</span>
            </button>
            {resumen?.limpiables > 0 && (
              <button
                type="button"
                onClick={() => setConfirmarLimpieza(true)}
                disabled={limpiando}
                className="btn btn-primary bg-red-600 hover:bg-red-700 text-xs flex items-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Limpiar {resumen.limpiables} IP(s)</span>
              </button>
            )}
          </div>
        </div>

        {cargando ? (
          <div className="py-8 text-center text-ink-500">Analizando direcciones IP registradas...</div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-lg border border-ink-200 bg-white">
                <span className="text-[11px] text-ink-500 block">Clientes revisados</span>
                <span className="text-base font-semibold text-ink-900 tabular">{resumen?.clientes_revisados ?? 0}</span>
              </div>
              <div className="p-3 rounded-lg border border-ink-200 bg-white">
                <span className="text-[11px] text-ink-500 block">Sectores / Routers</span>
                <span className="text-base font-semibold text-ink-900 tabular">
                  {resumen?.sectores_revisados ?? 0} / {resumen?.routers_revisados ?? 0}
                </span>
              </div>
              <div className="p-3 rounded-lg border border-ink-200 bg-white">
                <span className="text-[11px] text-ink-500 block">IPs inválidas</span>
                <span className={`text-base font-semibold tabular ${invalidas.length > 0 ? 'text-red-600' : 'text-emerald-700'}`}>
                  {invalidas.length}
                </span>
              </div>
              <div className="p-3 rounded-lg border border-ink-200 bg-white">
                <span className="text-[11px] text-ink-500 block">IPs duplicadas</span>
                <span className={`text-base font-semibold tabular ${duplicadas.length > 0 ? 'text-amber-700' : 'text-emerald-700'}`}>
                  {duplicadas.length}
                </span>
              </div>
            </div>

            {invalidas.length === 0 && duplicadas.length === 0 ? (
              <div className="p-4 rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-800 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>Todas las direcciones IP registradas son válidas y no presentan duplicados.</span>
              </div>
            ) : (
              <div className="space-y-4">
                {invalidas.length > 0 && (
                  <div className="overflow-x-auto rounded-lg border border-ink-200">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-ink-50 border-b border-ink-200 text-[12px] font-medium text-ink-500">
                        <tr>
                          <th className="px-4 py-2.5">Tipo</th>
                          <th className="px-4 py-2.5">Registro</th>
                          <th className="px-4 py-2.5">Campo</th>
                          <th className="px-4 py-2.5">IP registrada</th>
                          <th className="px-4 py-2.5">Motivo</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-ink-100 bg-white">
                        {invalidas.map((it, idx) => (
                          <tr key={`${it.entidad}-${it.id}-${it.campo}-${idx}`}>
                            <td className="px-4 py-2.5 capitalize text-ink-700">{it.entidad}</td>
                            <td className="px-4 py-2.5 font-medium text-ink-900">{it.nombre}</td>
                            <td className="px-4 py-2.5 font-mono text-ink-600">{it.campo}</td>
                            <td className="px-4 py-2.5 font-mono text-red-700 font-semibold">{it.ip}</td>
                            <td className="px-4 py-2.5 text-ink-600">{it.motivo}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {duplicadas.length > 0 && (
                  <div className="p-3 rounded-lg border border-amber-200 bg-amber-50 space-y-2">
                    <div className="flex items-center gap-1.5 font-semibold text-amber-900">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      <span>IPs duplicadas detectadas (requieren revisión manual)</span>
                    </div>
                    <ul className="space-y-1 text-amber-900">
                      {duplicadas.map((dup) => (
                        <li key={`${dup.entidad}-${dup.ip}`}>
                          <span className="font-mono font-semibold">{dup.ip}</span> ({dup.entidad}):{' '}
                          {dup.registros.map((r) => `${r.nombre} (#${r.id})`).join(', ')}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>

      <ConfirmModal
        open={confirmarLimpieza}
        title="Limpiar IPs inválidas"
        message={`Se dejarán vacías ${resumen?.limpiables || 0} dirección(es) IP inválidas en clientes y sectores para evitar errores de monitoreo. Los routers requieren edición manual.`}
        confirmLabel="Limpiar ahora"
        cancelLabel="Cancelar"
        tone="danger"
        loading={limpiando}
        onConfirm={ejecutarLimpieza}
        onCancel={() => setConfirmarLimpieza(false)}
      />
    </div>
  );
}
