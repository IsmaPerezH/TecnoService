// Configuración, ejecución y descarga de respaldos de PostgreSQL y Drive.
import React from 'react';
import {
  Database,
  CloudUpload,
  Download,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  Play,
  ShieldCheck,
} from 'lucide-react';
import { PageHeader, ActionButton, ToastNotification, ConfirmModal, EmptyState, SkeletonTableRows } from '../ui';
import { formatearFechaHora } from '../../utils/fechas';
import { useRespaldos } from '../respaldos/useRespaldos';
import ResumenRespaldos from '../respaldos/ResumenRespaldos';
import FormularioRespaldos from '../respaldos/FormularioRespaldos';
import { formatearTamano } from '../respaldos/utils';

const CONFIG_INICIAL = {
  habilitado: true,
  frecuencia: 'diario',
  hora_ejecucion: '03:00',
  dia_semana: 6,
  comprimir: true,
  retencion_dias: 30,
  drive_habilitado: false,
  rclone_remote: 'gdrive',
  rclone_carpeta: 'Respaldos-BaseDatos',
};

const TEXTOS = {
  errorCarga: 'No se pudo cargar la información de respaldos de base de datos.',
  exitoConfig: 'Configuración de respaldos de base de datos guardada.',
  errorEjecutar: 'Error al ejecutar respaldo de base de datos.',
};

// Interpreta la respuesta del respaldo manual de PostgreSQL.
async function ejecutarRespaldoBD({ api }) {
  const res = await api.post('/respaldos-bd/ejecutar');
  const rsp = res.data?.respaldo;
  if (rsp?.estado === 'error') {
    return {
      type: 'error',
      text: rsp.error_detalle || 'No se pudo generar el respaldo de PostgreSQL.',
    };
  }
  const extraDrive =
    rsp?.drive_estado === 'subido'
      ? ' · subido a Google Drive'
      : rsp?.drive_estado === 'error'
        ? ' · fallo al subir a Drive'
        : '';
  return {
    type: rsp?.drive_estado === 'error' ? 'warning' : 'success',
    text: `Respaldo ${rsp?.archivo || ''} generado (${formatearTamano(rsp?.tamano_bytes)}${extraDrive}).`,
  };
}

// Panel para programar respaldos automáticos de PostgreSQL, subir a Drive y descargar copias.
export default function TabRespaldosBD({ embedded = false }) {
  const {
    config,
    setConfig,
    herramienta,
    rclone,
    proximaEjecucion,
    directorioLocal,
    respaldos,
    cargando,
    guardandoConfig,
    verificandoRclone,
    ejecutando,
    subiendoId,
    descargandoKey,
    respaldoAEliminar,
    setRespaldoAEliminar,
    eliminando,
    msg,
    setMsg,
    guardarConfig,
    verificarRclone,
    ejecutarRespaldo,
    subirDrive,
    descargarArchivo,
    confirmarEliminar,
    driveListo,
  } = useRespaldos({
    endpoint: '/respaldos-bd',
    configInicial: CONFIG_INICIAL,
    textos: TEXTOS,
    onEjecutar: ejecutarRespaldoBD,
    etiquetaSubida: (item) => item.archivo,
  });

  // Descarga el archivo SQL o comprimido de un respaldo al equipo del usuario.
  const handleDescargar = (item) => {
    descargarArchivo({
      url: `/respaldos-bd/${item.id}/descargar`,
      filename: item.archivo || `respaldo_${item.nombre_base}.sql.gz`,
      key: item.id,
      errorMsg: 'No se pudo descargar el respaldo.',
    });
  };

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

      <ResumenRespaldos
        config={config}
        proximaEjecucion={proximaEjecucion}
        rclone={rclone}
        driveListo={driveListo}
        servidor={
          <>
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
          </>
        }
      />

      {herramienta && !herramienta.disponible && (
        <div className="p-3.5 rounded-lg border border-amber-200 bg-amber-50 text-xs text-amber-900">
          <strong className="font-semibold">Atención:</strong> {herramienta.detalle}
        </div>
      )}

      <FormularioRespaldos
        config={config}
        setConfig={setConfig}
        onSubmit={guardarConfig}
        onVerificarRclone={verificarRclone}
        guardandoConfig={guardandoConfig}
        verificandoRclone={verificandoRclone}
        rclone={rclone}
        driveListo={driveListo}
        titulo="Configuración de respaldos PostgreSQL y Google Drive"
        etiquetaServidor="Respaldo en servidor local"
        placeholderCarpeta="Respaldos-BaseDatos"
        ayudaDrive={
          <div className="p-3 rounded-lg border border-ink-200 bg-white text-[11px] text-ink-600 space-y-1">
            <div className="font-semibold text-ink-800">
              Configuración única en el servidor Windows:
            </div>
            <div>
              Instala{' '}
              <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">
                winget install Rclone.Rclone
              </code>{' '}
              y ejecuta{' '}
              <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">rclone config</code>{' '}
              para vincular tu cuenta de Google Drive.
            </div>
          </div>
        }
      >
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
      </FormularioRespaldos>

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
                          disabled={descargandoKey === item.id}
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
                          disabled={descargandoKey === item.id}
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
