// Configuracion, ejecucion y descarga de respaldos de PostgreSQL y Drive.
import React, { useState, useEffect } from 'react';
import api from '../../services/api';
import {
  Database,
  HardDrive,
  CloudUpload,
  Download,
  RefreshCw,
  Trash2,
  Save,
  Play,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Loader2,
  ShieldCheck,
} from 'lucide-react';
import { PageHeader, ActionButton, ToastNotification, ConfirmModal, EmptyState, SkeletonTableRows } from '../ui';
import { formatearFechaHora } from '../../utils/fechas';

const DIAS_SEMANA = [
  { value: 0, label: 'Lunes' },
  { value: 1, label: 'Martes' },
  { value: 2, label: 'Miércoles' },
  { value: 3, label: 'Jueves' },
  { value: 4, label: 'Viernes' },
  { value: 5, label: 'Sábado' },
  { value: 6, label: 'Domingo' },
];

// Convierte un tamaño en bytes a texto legible en B, KB o MB.
function formatearTamano(bytes) {
  if (!bytes && bytes !== 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

// Panel para programar respaldos automáticos de PostgreSQL, subir a Drive y descargar copias.
export default function TabRespaldosBD({ embedded = false }) {
  const [config, setConfig] = useState({
    habilitado: true,
    frecuencia: 'diario',
    hora_ejecucion: '03:00',
    dia_semana: 6,
    comprimir: true,
    retencion_dias: 30,
    drive_habilitado: false,
    rclone_remote: 'gdrive',
    rclone_carpeta: 'Respaldos-BaseDatos',
  });
  const [herramienta, setHerramienta] = useState(null);
  const [rclone, setRclone] = useState(null);
  const [proximaEjecucion, setProximaEjecucion] = useState(null);
  const [directorioLocal, setDirectorioLocal] = useState('');
  const [respaldos, setRespaldos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [guardandoConfig, setGuardandoConfig] = useState(false);
  const [verificandoRclone, setVerificandoRclone] = useState(false);
  const [ejecutando, setEjecutando] = useState(false);
  const [subiendoId, setSubiendoId] = useState(null);
  const [descargandoId, setDescargandoId] = useState(null);
  const [respaldoAEliminar, setRespaldoAEliminar] = useState(null);
  const [eliminando, setEliminando] = useState(false);
  const [msg, setMsg] = useState(null);

  const cargarTodo = async () => {
    try {
      const [cfgRes, listRes] = await Promise.all([
        api.get('/respaldos-bd/config'),
        api.get('/respaldos-bd', { params: { limite: 50 } }),
      ]);
      if (cfgRes.data?.config) setConfig(cfgRes.data.config);
      setHerramienta(cfgRes.data?.herramienta || null);
      setRclone(cfgRes.data?.rclone || null);
      setProximaEjecucion(cfgRes.data?.proxima_ejecucion || null);
      setDirectorioLocal(cfgRes.data?.directorio_local || '');
      setRespaldos(listRes.data?.items || []);
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'No se pudo cargar la información de respaldos de base de datos.',
      });
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    let activo = true;
    Promise.all([
      api.get('/respaldos-bd/config'),
      api.get('/respaldos-bd', { params: { limite: 50 } }),
    ])
      .then(([cfgRes, listRes]) => {
        if (!activo) return;
        if (cfgRes.data?.config) setConfig(cfgRes.data.config);
        setHerramienta(cfgRes.data?.herramienta || null);
        setRclone(cfgRes.data?.rclone || null);
        setProximaEjecucion(cfgRes.data?.proxima_ejecucion || null);
        setDirectorioLocal(cfgRes.data?.directorio_local || '');
        setRespaldos(listRes.data?.items || []);
      })
      .catch((err) => {
        if (!activo) return;
        setMsg({
          type: 'error',
          text:
            err.response?.data?.detail ||
            'No se pudo cargar la información de respaldos de base de datos.',
        });
      })
      .finally(() => {
        if (activo) setCargando(false);
      });
    return () => {
      activo = false;
    };
  }, []);

  // Guarda la frecuencia, retención y opciones de Google Drive en el servidor.
  const guardarConfig = async (e) => {
    e.preventDefault();
    setGuardandoConfig(true);
    setMsg(null);
    try {
      const res = await api.put('/respaldos-bd/config', {
        ...config,
        dia_semana: parseInt(config.dia_semana, 10),
        retencion_dias: parseInt(config.retencion_dias, 10) || 30,
      });
      if (res.data?.config) setConfig(res.data.config);
      setHerramienta(res.data?.herramienta || null);
      setRclone(res.data?.rclone || null);
      setProximaEjecucion(res.data?.proxima_ejecucion || null);
      setMsg({ type: 'success', text: 'Configuración de respaldos de base de datos guardada.' });
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'No se pudo guardar la configuración.',
      });
    } finally {
      setGuardandoConfig(false);
    }
  };

  // Comprueba si rclone está instalado y conectado con el remoto de Google Drive.
  const verificarRclone = async () => {
    setVerificandoRclone(true);
    setMsg(null);
    try {
      const res = await api.get('/respaldos-bd/rclone-estado', {
        params: { remote: config.rclone_remote },
      });
      setRclone(res.data);
      if (res.data?.instalado && res.data?.remoto_configurado_ok) {
        setMsg({
          type: 'success',
          text: `rclone conectado correctamente con el remoto "${config.rclone_remote}".`,
        });
      } else if (res.data?.instalado) {
        setMsg({
          type: 'warning',
          text: res.data.detalle_error || 'rclone detectado, pero falta configurar el remoto de Google Drive.',
        });
      } else {
        setMsg({
          type: 'warning',
          text: res.data?.detalle_error || 'rclone no está instalado en el servidor.',
        });
      }
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'Error al verificar rclone.',
      });
    } finally {
      setVerificandoRclone(false);
    }
  };

  // Dispara un respaldo inmediato de la base de datos y actualiza el historial.
  const ejecutarRespaldo = async () => {
    setEjecutando(true);
    setMsg(null);
    try {
      const res = await api.post('/respaldos-bd/ejecutar');
      const rsp = res.data?.respaldo;
      if (rsp?.estado === 'error') {
        setMsg({
          type: 'error',
          text: rsp.error_detalle || 'No se pudo generar el respaldo de PostgreSQL.',
        });
      } else {
        const extraDrive =
          rsp?.drive_estado === 'subido'
            ? ' · subido a Google Drive'
            : rsp?.drive_estado === 'error'
              ? ' · fallo al subir a Drive'
              : '';
        setMsg({
          type: rsp?.drive_estado === 'error' ? 'warning' : 'success',
          text: `Respaldo ${rsp?.archivo || ''} generado (${formatearTamano(rsp?.tamano_bytes)}${extraDrive}).`,
        });
      }
      await cargarTodo();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'Error al ejecutar respaldo de base de datos.',
      });
    } finally {
      setEjecutando(false);
    }
  };

  // Sube o reintenta el envío de un respaldo local hacia Google Drive.
  const subirDrive = async (item) => {
    setSubiendoId(item.id);
    setMsg(null);
    try {
      await api.post(`/respaldos-bd/${item.id}/subir-drive`);
      setMsg({ type: 'success', text: `Respaldo ${item.archivo} subido a Google Drive.` });
      await cargarTodo();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'No se pudo subir el respaldo a Drive.',
      });
      await cargarTodo();
    } finally {
      setSubiendoId(null);
    }
  };

  // Descarga el archivo SQL o comprimido de un respaldo al equipo del usuario.
  const handleDescargar = async (item) => {
    setDescargandoId(item.id);
    try {
      const res = await api.get(`/respaldos-bd/${item.id}/descargar`, {
        responseType: 'blob',
      });
      const url = window.URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = item.archivo || `respaldo_${item.nombre_base}.sql.gz`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'No se pudo descargar el respaldo.',
      });
    } finally {
      setDescargandoId(null);
    }
  };

  // Borra el registro y el archivo local del respaldo seleccionado.
  const confirmarEliminar = async () => {
    if (!respaldoAEliminar) return;
    setEliminando(true);
    try {
      await api.delete(`/respaldos-bd/${respaldoAEliminar.id}`);
      setRespaldoAEliminar(null);
      setMsg({ type: 'success', text: 'Respaldo eliminado.' });
      await cargarTodo();
    } catch (err) {
      setRespaldoAEliminar(null);
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || 'No se pudo eliminar el respaldo.',
      });
    } finally {
      setEliminando(false);
    }
  };

  const driveListo = Boolean(rclone?.instalado && rclone?.remoto_configurado_ok);

  return (
    <div className="space-y-5">
      {!embedded && <PageHeader title="Respaldos BD" icon={Database} />}

      {msg && (
        <ToastNotification
          type={msg.type}
          message={msg.text}
          onClose={() => setMsg(null)}
        />
      )}

      {/* Resumen operativo */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="card p-4 flex items-start gap-3">
          <Clock className="w-4 h-4 text-ink-400 mt-0.5 shrink-0" />
          <div className="min-w-0">
            <div className="text-[11px] font-medium text-ink-500">Programación automática</div>
            <div className="text-sm font-semibold text-ink-900 mt-0.5 tabular">
              {config.habilitado ? `Activo (${config.hora_ejecucion} hrs)` : 'Pausado'}
            </div>
            <div className="text-[11px] text-ink-500 mt-0.5 tabular truncate">
              {proximaEjecucion ? `Próximo: ${formatearFechaHora(proximaEjecucion)}` : 'Sin ejecución programada'}
            </div>
          </div>
        </div>

        <div className="card p-4 flex items-start gap-3">
          <HardDrive className="w-4 h-4 text-ink-400 mt-0.5 shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="text-[11px] font-medium text-ink-500">Motor y copias locales</div>
            <div className="flex items-center gap-1.5 mt-0.5">
              {herramienta?.disponible ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                  <span className="text-sm font-semibold text-ink-900 truncate">
                    {herramienta.metodo === 'docker_pg_dump'
                      ? `Docker (${herramienta.contenedor_docker})`
                      : 'pg_dump nativo'}
                  </span>
                </>
              ) : (
                <>
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                  <span className="text-sm font-semibold text-ink-900 truncate">
                    Motor no disponible
                  </span>
                </>
              )}
            </div>
            <div className="text-[11px] font-mono text-ink-500 mt-0.5 truncate" title={directorioLocal}>
              {directorioLocal || 'backups/base_datos'} &middot; {config.retencion_dias} días
            </div>
          </div>
        </div>

        <div className="card p-4 flex items-start gap-3">
          <CloudUpload className="w-4 h-4 text-ink-400 mt-0.5 shrink-0" />
          <div className="min-w-0 flex-1">
            <div className="text-[11px] font-medium text-ink-500">Google Drive (rclone)</div>
            <div className="flex items-center gap-1.5 mt-0.5">
              {driveListo ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                  <span className="text-sm font-semibold text-ink-900 truncate">
                    Listo ({config.rclone_remote}:)
                  </span>
                </>
              ) : (
                <>
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                  <span className="text-sm font-semibold text-ink-900 truncate">
                    {rclone?.instalado ? 'Falta configurar remoto' : 'rclone no detectado'}
                  </span>
                </>
              )}
            </div>
            <div className="text-[11px] text-ink-500 mt-0.5 truncate">
              {config.drive_habilitado
                ? `Subida automática a ${config.rclone_carpeta || 'raíz'}`
                : 'Subida automática desactivada'}
            </div>
          </div>
        </div>
      </div>

      {herramienta && !herramienta.disponible && (
        <div className="p-3.5 rounded-lg border border-amber-200 bg-amber-50 text-xs text-amber-900">
          <strong className="font-semibold">Atención:</strong> {herramienta.detalle}
        </div>
      )}

      {/* Configuración */}
      <form onSubmit={guardarConfig} className="card p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-ink-200">
          <h3 className="text-sm font-semibold text-ink-900">
            Configuración de respaldos PostgreSQL y Google Drive
          </h3>
          <div className="flex items-center gap-2">
            <ActionButton
              variant="secondary"
              icon={verificandoRclone ? Loader2 : RefreshCw}
              onClick={verificarRclone}
              disabled={verificandoRclone}
            >
              Verificar rclone
            </ActionButton>
            <ActionButton
              type="submit"
              variant="primary"
              icon={guardandoConfig ? Loader2 : Save}
              disabled={guardandoConfig}
            >
              Guardar configuración
            </ActionButton>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-ink-100 text-xs">
          <div className="space-y-3.5 pb-5 lg:pb-0 lg:pr-6">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-ink-900">Respaldo en servidor local</span>
              <label className="inline-flex items-center gap-2 cursor-pointer text-ink-700 font-medium">
                <input
                  type="checkbox"
                  checked={config.habilitado}
                  onChange={(e) => setConfig({ ...config, habilitado: e.target.checked })}
                  className="rounded border-ink-300 text-brand-600"
                />
                Automático activo
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="label">Frecuencia</label>
                <select
                  className="input bg-white"
                  value={config.frecuencia}
                  onChange={(e) => setConfig({ ...config, frecuencia: e.target.value })}
                >
                  <option value="diario">Diario</option>
                  <option value="cada_12h">Cada 12 horas</option>
                  <option value="semanal">Semanal</option>
                </select>
              </div>
              <div>
                <label className="label">Hora (24 h)</label>
                <input
                  type="time"
                  className="input bg-white tabular"
                  value={config.hora_ejecucion}
                  onChange={(e) => setConfig({ ...config, hora_ejecucion: e.target.value })}
                />
              </div>
              {config.frecuencia === 'semanal' ? (
                <div>
                  <label className="label">Día semanal</label>
                  <select
                    className="input bg-white"
                    value={config.dia_semana}
                    onChange={(e) =>
                      setConfig({ ...config, dia_semana: parseInt(e.target.value, 10) })
                    }
                  >
                    {DIAS_SEMANA.map((d) => (
                      <option key={d.value} value={d.value}>
                        {d.label}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div>
                  <label className="label">Retención (días)</label>
                  <input
                    type="number"
                    min={1}
                    max={365}
                    className="input bg-white tabular"
                    value={config.retencion_dias}
                    onChange={(e) => setConfig({ ...config, retencion_dias: e.target.value })}
                  />
                </div>
              )}
            </div>

            {config.frecuencia === 'semanal' && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="label">Retención (días)</label>
                  <input
                    type="number"
                    min={1}
                    max={365}
                    className="input bg-white tabular"
                    value={config.retencion_dias}
                    onChange={(e) => setConfig({ ...config, retencion_dias: e.target.value })}
                  />
                </div>
              </div>
            )}

            <div className="pt-1">
              <label className="inline-flex items-center gap-2 cursor-pointer text-ink-700">
                <input
                  type="checkbox"
                  checked={config.comprimir}
                  onChange={(e) => setConfig({ ...config, comprimir: e.target.checked })}
                  className="rounded border-ink-300 text-brand-600"
                />
                Comprimir respaldo (.sql.gz)
              </label>
            </div>
          </div>

          <div className="space-y-3.5 pt-5 lg:pt-0 lg:pl-6">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-ink-900">
                Envío automático a Google Drive (rclone)
              </span>
              <label className="inline-flex items-center gap-2 cursor-pointer text-ink-700 font-medium">
                <input
                  type="checkbox"
                  checked={config.drive_habilitado}
                  onChange={(e) => setConfig({ ...config, drive_habilitado: e.target.checked })}
                  className="rounded border-ink-300 text-brand-600"
                />
                Subir a Drive
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="label">Nombre del remoto rclone</label>
                <input
                  className="input bg-white font-mono"
                  placeholder="gdrive"
                  value={config.rclone_remote}
                  onChange={(e) => setConfig({ ...config, rclone_remote: e.target.value })}
                />
                {rclone?.remotos?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 mt-1.5">
                    {rclone.remotos.map((rem) => (
                      <button
                        key={rem}
                        type="button"
                        onClick={() => setConfig({ ...config, rclone_remote: rem })}
                        className={`px-2 py-0.5 rounded border text-[11px] font-mono cursor-pointer ${
                          config.rclone_remote === rem
                            ? 'border-brand-500 bg-brand-50 text-brand-700'
                            : 'border-ink-200 bg-white text-ink-600 hover:bg-ink-100'
                        }`}
                      >
                        {rem}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <label className="label">Carpeta destino en Google Drive</label>
                <input
                  className="input bg-white font-mono"
                  placeholder="Respaldos-BaseDatos"
                  value={config.rclone_carpeta}
                  onChange={(e) => setConfig({ ...config, rclone_carpeta: e.target.value })}
                />
              </div>
            </div>

            {!driveListo && (
              <div className="p-3 rounded-lg border border-ink-200 bg-white text-[11px] text-ink-600 space-y-1">
                <div className="font-semibold text-ink-800">
                  Configuración única en el servidor Windows:
                </div>
                <div>
                  Instala <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">winget install Rclone.Rclone</code> y ejecuta <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">rclone config</code> para vincular tu cuenta de Google Drive.
                </div>
              </div>
            )}
          </div>
        </div>
      </form>

      {/* Historial de respaldos */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-ink-200 flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-semibold text-ink-900">
            Historial de respaldos de base de datos
          </h3>

          <ActionButton
            variant="primary"
            icon={ejecutando ? Loader2 : Play}
            onClick={ejecutarRespaldo}
            disabled={ejecutando}
          >
            {ejecutando ? 'Generando respaldo...' : 'Generar respaldo ahora'}
          </ActionButton>
        </div>

        {cargando ? (
          <div role="status" aria-label="Cargando historial de respaldos" className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-5 py-3">Fecha</th>
                  <th scope="col" className="px-5 py-3">Base / Método</th>
                  <th scope="col" className="px-5 py-3">Origen</th>
                  <th scope="col" className="px-5 py-3">Estado</th>
                  <th scope="col" className="px-5 py-3">Archivo SQL</th>
                  <th scope="col" className="px-5 py-3">Google Drive</th>
                  <th scope="col" className="px-5 py-3 text-center">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                <SkeletonTableRows
                  rows={4}
                  columns={[
                    { type: 'mono', tdClass: 'px-5 py-3' },
                    { type: 'title-sub', tdClass: 'px-5 py-3' },
                    { type: 'text', width: 'w-20', tdClass: 'px-5 py-3' },
                    { type: 'badge', tdClass: 'px-5 py-3' },
                    { type: 'text', width: 'w-44', tdClass: 'px-5 py-3' },
                    { type: 'badge', tdClass: 'px-5 py-3' },
                    { type: 'actions-1', align: 'center', tdClass: 'px-5 py-3' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        ) : respaldos.length === 0 ? (
          <EmptyState
            icon={Database}
            title="Sin respaldos registrados"
            description="Genera un respaldo manual o espera al horario automático programado."
          />
        ) : (
          <>
            {/* Vista móvil */}
            <div className="md:hidden divide-y divide-ink-100">
              {respaldos.map((item) => (
                <div key={item.id} className="p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-ink-900 truncate">{item.nombre_base}</div>
                      <div className="text-[11px] text-ink-500 flex flex-wrap items-center gap-x-2 mt-0.5 tabular">
                        <span>{formatearFechaHora(item.creado_en)}</span>
                        <span>·</span>
                        <span className="font-mono">{item.metodo}</span>
                        <span>·</span>
                        <span className="capitalize">{item.origen}</span>
                      </div>
                    </div>
                    {item.estado === 'ok' ? (
                      <span className="font-semibold text-emerald-700 shrink-0">Correcto</span>
                    ) : (
                      <span className="font-semibold text-red-700 shrink-0">Error</span>
                    )}
                  </div>

                  {item.error_detalle && (
                    <p className="text-[11px] text-red-600 line-clamp-2">{item.error_detalle}</p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-ink-100">
                    <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                      {item.archivo && (
                        <button
                          type="button"
                          onClick={() => handleDescargar(item)}
                          disabled={descargandoId === item.id}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 text-[11px] font-mono tabular cursor-pointer"
                        >
                          <Download className="w-3 h-3 shrink-0" />
                          <span>SQL ({formatearTamano(item.tamano_bytes)})</span>
                        </button>
                      )}
                      {item.drive_estado === 'subido' ? (
                        <span className="text-[11px] font-semibold text-emerald-700 px-1.5">Drive OK</span>
                      ) : (
                        item.archivo && (
                          <button
                            type="button"
                            onClick={() => subirDrive(item)}
                            disabled={subiendoId === item.id}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-ink-200 bg-white hover:bg-ink-50 text-[11px] text-ink-700 cursor-pointer"
                          >
                            {subiendoId === item.id ? (
                              <Loader2 className="w-3 h-3 animate-spin" />
                            ) : (
                              <CloudUpload className="w-3 h-3" />
                            )}
                            <span>{item.drive_estado === 'error' ? 'Reintentar Drive' : 'Subir Drive'}</span>
                          </button>
                        )
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => setRespaldoAEliminar(item)}
                      title="Eliminar respaldo"
                      className="rounded-lg p-1.5 border border-red-200 text-red-600 hover:bg-red-50 cursor-pointer shrink-0"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-5 py-3">Fecha</th>
                  <th scope="col" className="px-5 py-3">Base / Método</th>
                  <th scope="col" className="px-5 py-3">Origen</th>
                  <th scope="col" className="px-5 py-3">Estado</th>
                  <th scope="col" className="px-5 py-3">Archivo SQL</th>
                  <th scope="col" className="px-5 py-3">Google Drive</th>
                  <th scope="col" className="px-5 py-3 text-center">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {respaldos.map((item) => (
                  <tr key={item.id} className="hover:bg-ink-50/70">
                    <td className="px-5 py-3 text-xs text-ink-700 tabular whitespace-nowrap">
                      {formatearFechaHora(item.creado_en)}
                    </td>
                    <td className="px-5 py-3">
                      <div className="font-semibold text-ink-900 text-xs">{item.nombre_base}</div>
                      <div className="text-[11px] font-mono text-ink-500">{item.metodo}</div>
                    </td>
                    <td className="px-5 py-3 text-xs text-ink-600 capitalize">{item.origen}</td>
                    <td className="px-5 py-3 text-xs">
                      {item.estado === 'ok' ? (
                        <span className="font-semibold text-emerald-700">Correcto</span>
                      ) : (
                        <span className="font-semibold text-red-700" title={item.error_detalle || ''}>
                          Error
                        </span>
                      )}
                      {item.error_detalle && (
                        <div className="text-[11px] text-ink-500 max-w-xs truncate" title={item.error_detalle}>
                          {item.error_detalle}
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-3 text-xs">
                      {item.archivo ? (
                        <button
                          type="button"
                          onClick={() => handleDescargar(item)}
                          disabled={descargandoId === item.id}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 text-[11px] font-mono tabular cursor-pointer"
                          title={item.sha256 ? `SHA-256: ${item.sha256}` : item.archivo}
                        >
                          <Download className="w-3 h-3 shrink-0" />
                          <span className="truncate max-w-[190px]">{item.archivo}</span>
                          <span className="text-ink-400">({formatearTamano(item.tamano_bytes)})</span>
                        </button>
                      ) : (
                        <span className="text-ink-400">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-xs">
                      <div className="flex items-center gap-2">
                        {item.drive_estado === 'subido' && (
                          <span className="text-emerald-700 font-semibold" title={item.drive_destino || ''}>
                            Subido
                          </span>
                        )}
                        {item.drive_estado === 'error' && (
                          <span className="text-red-700 font-semibold" title={item.drive_error || ''}>
                            Error
                          </span>
                        )}
                        {item.drive_estado === 'omitido' && (
                          <span className="text-ink-500">Local</span>
                        )}
                        {item.archivo && item.drive_estado !== 'subido' && (
                          <button
                            type="button"
                            onClick={() => subirDrive(item)}
                            disabled={subiendoId === item.id}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-ink-200 bg-white hover:bg-ink-50 text-[11px] text-ink-700 cursor-pointer"
                          >
                            {subiendoId === item.id ? (
                              <Loader2 className="w-3 h-3 animate-spin" />
                            ) : (
                              <CloudUpload className="w-3 h-3" />
                            )}
                            <span>{item.drive_estado === 'error' ? 'Reintentar' : 'Subir'}</span>
                          </button>
                        )}
                      </div>
                      {item.drive_error && (
                        <div className="text-[11px] text-red-600 max-w-xs truncate" title={item.drive_error}>
                          {item.drive_error}
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-3 text-center">
                      <button
                        type="button"
                        onClick={() => setRespaldoAEliminar(item)}
                        title="Eliminar respaldo"
                        className="rounded-lg p-1.5 text-ink-500 hover:bg-red-50 hover:text-red-700 transition-colors cursor-pointer"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </div>

      {/* Nota operativa de recuperación */}
      <div className="card p-4 text-xs text-ink-600 flex items-start gap-3">
        <ShieldCheck className="w-4 h-4 text-ink-400 mt-0.5 shrink-0" />
        <div className="space-y-1">
          <div className="font-semibold text-ink-900">Importante al restaurar en otro equipo</div>
          <p>
            Guarda una copia segura de tu archivo <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">backend/.env</code> (en especial{' '}
            <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">ENCRYPTION_KEY</code> y{' '}
            <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">SECRET_KEY</code>) para poder descifrar las claves de routers y PPPoE tras una restauración.
          </p>
        </div>
      </div>

      <ConfirmModal
        open={Boolean(respaldoAEliminar)}
        title="Eliminar respaldo"
        message={
          respaldoAEliminar
            ? `¿Eliminar el respaldo "${respaldoAEliminar.archivo || `#${respaldoAEliminar.id}`}"?`
            : ''
        }
        confirmLabel="Eliminar"
        cancelLabel="Cancelar"
        tone="danger"
        loading={eliminando}
        onConfirm={confirmarEliminar}
        onCancel={() => setRespaldoAEliminar(null)}
      />
    </div>
  );
}
