// Configuración, ejecución y descarga de respaldos de routers MikroTik.
import React, { useState } from 'react';
import {
  HardDrive,
  CloudUpload,
  Download,
  Trash2,
  Loader2,
  Play,
} from 'lucide-react';
import { ActionButton, ToastNotification, ConfirmModal, EmptyState, SkeletonTableRows } from '../ui';
import { formatearFechaHora } from '../../utils/fechas';
import { useRespaldos } from '../respaldos/useRespaldos';
import ResumenRespaldos from '../respaldos/ResumenRespaldos';
import FormularioRespaldos from '../respaldos/FormularioRespaldos';
import { formatearTamano } from '../respaldos/utils';

const CONFIG_INICIAL = {
  habilitado: true,
  frecuencia: 'diario',
  hora_ejecucion: '02:30',
  dia_semana: 6,
  incluir_binario: true,
  incluir_sensibles: true,
  retencion_dias: 30,
  drive_habilitado: false,
  rclone_remote: 'gdrive',
  rclone_carpeta: 'Respaldos-MikroTik',
};

const TEXTOS = {
  errorCarga: 'No se pudo cargar la información de respaldos.',
  errorEjecutar: 'Error al ejecutar respaldo de routers.',
};

// Interpreta la respuesta del respaldo manual de routers.
async function ejecutarRespaldoMikrotik({ api, config, routerId }) {
  const routerObjetivo = routerId ? parseInt(routerId, 10) : null;
  const res = await api.post('/respaldos-mikrotik/ejecutar', {
    router_id: routerObjetivo,
  });
  const data = res.data;
  if (data.total_routers === 0) {
    return { type: 'warning', text: 'No hay routers activos registrados para respaldar.' };
  }
  if (data.errores > 0) {
    return {
      type: 'warning',
      text: `Respaldos: ${data.exitosos}/${data.total_routers} correctos, ${data.errores} con error.`,
    };
  }
  const extraDrive = config.drive_habilitado ? ` · ${data.subidos_drive} subidos a Drive` : '';
  return {
    type: 'success',
    text: `Respaldo completado (${data.exitosos}/${data.total_routers} routers${extraDrive}).`,
  };
}

// Panel para programar respaldos .rsc y .backup de routers MikroTik, subir a Drive y descargarlos.
export default function TabRespaldosMikrotik({ routers = [], refrescarTrigger = 0 }) {
  const [filtroRouterId, setFiltroRouterId] = useState('');
  const {
    config,
    setConfig,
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
    endpoint: '/respaldos-mikrotik',
    configInicial: CONFIG_INICIAL,
    routerId: filtroRouterId,
    refrescarTrigger,
    textos: TEXTOS,
    onEjecutar: ejecutarRespaldoMikrotik,
    etiquetaSubida: (item) => item.router_nombre,
  });

  // Descarga el archivo .rsc o .backup de un respaldo al equipo del usuario.
  const handleDescargar = (item, tipo, nombreSugerido) => {
    descargarArchivo({
      url: `/respaldos-mikrotik/${item.id}/descargar/${tipo}`,
      filename: nombreSugerido || `respaldo_${item.router_nombre}.${tipo}`,
      key: `${item.id}-${tipo}`,
      errorMsg: `No se pudo descargar el archivo .${tipo}.`,
    });
  };

  return (
    <div className="space-y-5">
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
            <div className="text-[11px] font-medium text-ink-500">Copias locales</div>
            <div className="text-sm font-semibold text-ink-900 mt-0.5 tabular">
              Retención de {config.retencion_dias} días
            </div>
            <div className="text-[11px] font-mono text-ink-500 mt-0.5 truncate" title={directorioLocal}>
              {directorioLocal || 'backups/mikrotik'}
            </div>
          </>
        }
      />

      <FormularioRespaldos
        config={config}
        setConfig={setConfig}
        onSubmit={guardarConfig}
        onVerificarRclone={verificarRclone}
        guardandoConfig={guardandoConfig}
        verificandoRclone={verificandoRclone}
        rclone={rclone}
        driveListo={driveListo}
        titulo="Configuración de respaldos y Google Drive"
        etiquetaServidor="Respaldo al servidor (SSH / SFTP)"
        placeholderCarpeta="Respaldos-MikroTik"
        ayudaDrive={
          <div className="p-3 rounded-lg border border-ink-200 bg-white text-[11px] text-ink-600 space-y-1.5">
            <div className="font-semibold text-ink-800">
              Pasos únicos en el servidor Windows para vincular Drive:
            </div>
            <div>
              1. Instalar:{' '}
              <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">
                winget install Rclone.Rclone
              </code>
            </div>
            <div>
              2. Vincular cuenta:{' '}
              <code className="font-mono bg-ink-100 px-1 py-0.5 rounded">rclone config</code> (nuevo
              remoto <code className="font-mono">{config.rclone_remote || 'gdrive'}</code> tipo Google
              Drive)
            </div>
            <div>3. Activar <strong>Subir a Drive</strong> y pulsar <strong>Verificar rclone</strong>.</div>
          </div>
        }
      >
        <div className="flex flex-wrap gap-4 pt-1">
          <label className="inline-flex items-center gap-2 cursor-pointer text-ink-700">
            <input
              type="checkbox"
              checked={config.incluir_binario}
              onChange={(e) => setConfig({ ...config, incluir_binario: e.target.checked })}
              className="rounded border-ink-300 text-brand-600"
            />
            Incluir archivo binario (.backup)
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer text-ink-700">
            <input
              type="checkbox"
              checked={config.incluir_sensibles}
              onChange={(e) => setConfig({ ...config, incluir_sensibles: e.target.checked })}
              className="rounded border-ink-300 text-brand-600"
            />
            Incluir contraseñas en .rsc (show-sensitive)
          </label>
        </div>
      </FormularioRespaldos>

      {/* Historial de respaldos */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-ink-200 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3 w-full sm:w-auto">
            <h3 className="text-sm font-semibold text-ink-900">Historial de respaldos</h3>
            <select
              className="input py-1.5 text-xs w-full sm:w-52"
              value={filtroRouterId}
              onChange={(e) => setFiltroRouterId(e.target.value)}
            >
              <option value="">Todos los routers</option>
              {routers.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.nombre} ({r.host})
                </option>
              ))}
            </select>
          </div>

          <ActionButton
            variant="primary"
            icon={ejecutando ? Loader2 : Play}
            onClick={ejecutarRespaldo}
            disabled={ejecutando}
          >
            {filtroRouterId ? 'Respaldar router seleccionado' : 'Respaldar todos ahora'}
          </ActionButton>
        </div>

        {cargando ? (
          <div role="status" aria-label="Cargando historial de respaldos" className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-5 py-3">Fecha</th>
                  <th scope="col" className="px-5 py-3">Router</th>
                  <th scope="col" className="px-5 py-3">Origen</th>
                  <th scope="col" className="px-5 py-3">Estado</th>
                  <th scope="col" className="px-5 py-3">Archivos locales</th>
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
                    { type: 'actions-2', tdClass: 'px-5 py-3' },
                    { type: 'badge', tdClass: 'px-5 py-3' },
                    { type: 'actions-1', align: 'center', tdClass: 'px-5 py-3' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        ) : respaldos.length === 0 ? (
          <EmptyState
            icon={HardDrive}
            title="Sin respaldos registrados"
            description="Ejecuta un respaldo manual o espera al horario programado."
          />
        ) : (
          <>
            {/* Vista móvil */}
            <div className="md:hidden divide-y divide-ink-100">
              {respaldos.map((item) => (
                <div key={item.id} className="p-4 space-y-2.5 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-ink-900 truncate">{item.router_nombre}</div>
                      <div className="text-[11px] text-ink-500 flex flex-wrap items-center gap-x-2 mt-0.5 tabular">
                        <span className="font-mono">{item.router_host}</span>
                        <span>·</span>
                        <span>{formatearFechaHora(item.creado_en)}</span>
                        <span>·</span>
                        <span className="capitalize">{item.origen}</span>
                      </div>
                    </div>
                    {item.estado === 'ok' && (
                      <span className="font-semibold text-emerald-700 shrink-0">Correcto</span>
                    )}
                    {item.estado === 'parcial' && (
                      <span className="font-semibold text-amber-700 shrink-0">Parcial</span>
                    )}
                    {item.estado === 'error' && (
                      <span className="font-semibold text-red-700 shrink-0">Error</span>
                    )}
                  </div>

                  {item.error_detalle && (
                    <p className="text-[11px] text-red-600 line-clamp-2">{item.error_detalle}</p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-ink-100">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {item.archivo_rsc && (
                        <button
                          type="button"
                          onClick={() => handleDescargar(item, 'rsc', item.archivo_rsc)}
                          disabled={descargandoKey === `${item.id}-rsc`}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 text-[11px] tabular cursor-pointer"
                        >
                          <Download className="w-3 h-3" />
                          <span>.rsc</span>
                        </button>
                      )}
                      {item.archivo_backup && (
                        <button
                          type="button"
                          onClick={() => handleDescargar(item, 'backup', item.archivo_backup)}
                          disabled={descargandoKey === `${item.id}-backup`}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 text-[11px] tabular cursor-pointer"
                        >
                          <Download className="w-3 h-3" />
                          <span>.backup</span>
                        </button>
                      )}
                      {item.drive_estado === 'subido' ? (
                        <span className="text-[11px] font-semibold text-emerald-700 px-1.5">Drive OK</span>
                      ) : (
                        (item.archivo_rsc || item.archivo_backup) && (
                          <button
                            type="button"
                            onClick={() => subirDrive(item)}
                            disabled={subiendoId === item.id}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-ink-200 bg-white hover:bg-ink-50 text-[11px] text-ink-700 cursor-pointer"
                          >
                            {subiendoId === item.id ? (
                              <Loader2 className="w-3 h-3 animate-spin" />
                            ) : (
                              <CloudUpload className="w-3 h-3" />
                            )}
                            <span>{item.drive_estado === 'error' ? 'Reintentar' : 'Drive'}</span>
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
                  <th scope="col" className="px-5 py-3">Router</th>
                  <th scope="col" className="px-5 py-3">Origen</th>
                  <th scope="col" className="px-5 py-3">Estado</th>
                  <th scope="col" className="px-5 py-3">Archivos locales</th>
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
                      <div className="font-semibold text-ink-900 text-xs">{item.router_nombre}</div>
                      <div className="text-[11px] font-mono text-ink-500 tabular">{item.router_host}</div>
                    </td>
                    <td className="px-5 py-3 text-xs text-ink-600 capitalize">
                      {item.origen}
                    </td>
                    <td className="px-5 py-3 text-xs">
                      {item.estado === 'ok' && (
                        <span className="font-semibold text-emerald-700">Correcto</span>
                      )}
                      {item.estado === 'parcial' && (
                        <span className="font-semibold text-amber-700" title={item.error_detalle || ''}>
                          Parcial (.rsc)
                        </span>
                      )}
                      {item.estado === 'error' && (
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
                      <div className="flex flex-wrap items-center gap-1.5">
                        {item.archivo_rsc && (
                          <button
                            type="button"
                            onClick={() => handleDescargar(item, 'rsc', item.archivo_rsc)}
                            disabled={descargandoKey === `${item.id}-rsc`}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 text-[11px] tabular cursor-pointer"
                          >
                            <Download className="w-3 h-3" />
                            <span>.rsc</span>
                            <span className="text-ink-400">({formatearTamano(item.tamano_rsc_bytes, '')})</span>
                          </button>
                        )}
                        {item.archivo_backup && (
                          <button
                            type="button"
                            onClick={() => handleDescargar(item, 'backup', item.archivo_backup)}
                            disabled={descargandoKey === `${item.id}-backup`}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 text-[11px] tabular cursor-pointer"
                          >
                            <Download className="w-3 h-3" />
                            <span>.backup</span>
                            <span className="text-ink-400">({formatearTamano(item.tamano_backup_bytes, '')})</span>
                          </button>
                        )}
                        {!item.archivo_rsc && !item.archivo_backup && (
                          <span className="text-ink-400">—</span>
                        )}
                      </div>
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
                        {(item.archivo_rsc || item.archivo_backup) && item.drive_estado !== 'subido' && (
                          <button
                            type="button"
                            onClick={() => subirDrive(item)}
                            disabled={subiendoId === item.id}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-ink-200 bg-white hover:bg-ink-50 text-[11px] text-ink-700 cursor-pointer"
                            title="Subir ahora a Google Drive con rclone"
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

      <ConfirmModal
        open={Boolean(respaldoAEliminar)}
        title="Eliminar respaldo"
        message={
          respaldoAEliminar
            ? `¿Eliminar el respaldo local de "${respaldoAEliminar.router_nombre}"?`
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
