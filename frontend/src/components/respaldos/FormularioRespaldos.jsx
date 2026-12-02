import React from 'react';
import { RefreshCw, Save, Loader2 } from 'lucide-react';
import { ActionButton } from '../ui';
import { DIAS_SEMANA } from './utils';

// Formulario común de programación, retención y destino en Google Drive.
export default function FormularioRespaldos({
  config,
  setConfig,
  onSubmit,
  onVerificarRclone,
  guardandoConfig,
  verificandoRclone,
  rclone,
  driveListo,
  titulo,
  etiquetaServidor,
  placeholderCarpeta,
  children,
  ayudaDrive,
}) {
  return (
    <form onSubmit={onSubmit} className="card p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-ink-200">
        <h3 className="text-sm font-semibold text-ink-900">{titulo}</h3>
        <div className="flex items-center gap-2">
          <ActionButton
            variant="secondary"
            icon={verificandoRclone ? Loader2 : RefreshCw}
            onClick={onVerificarRclone}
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
            <span className="font-semibold text-ink-900">{etiquetaServidor}</span>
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

          {children}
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
                placeholder={placeholderCarpeta}
                value={config.rclone_carpeta}
                onChange={(e) => setConfig({ ...config, rclone_carpeta: e.target.value })}
              />
            </div>
          </div>

          {!driveListo && ayudaDrive}
        </div>
      </div>
    </form>
  );
}
