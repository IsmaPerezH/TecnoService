import React from 'react';
import { Clock, HardDrive, CloudUpload, CheckCircle2, AlertTriangle } from 'lucide-react';
import { formatearFechaHora } from '../../utils/fechas';

// Tarjetas de resumen comunes: programación, copias locales y Google Drive.
export default function ResumenRespaldos({
  config,
  proximaEjecucion,
  rclone,
  driveListo,
  servidor,
}) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div className="card p-4 flex items-start gap-3">
        <Clock className="w-4 h-4 text-ink-400 mt-0.5 shrink-0" />
        <div className="min-w-0">
          <div className="text-[11px] font-medium text-ink-500">Programación automática</div>
          <div className="text-sm font-semibold text-ink-900 mt-0.5 tabular">
            {config.habilitado ? `Activo (${config.hora_ejecucion} hrs)` : 'Pausado'}
          </div>
          <div className="text-[11px] text-ink-500 mt-0.5 tabular truncate">
            {proximaEjecucion
              ? `Próximo: ${formatearFechaHora(proximaEjecucion)}`
              : 'Sin ejecución programada'}
          </div>
        </div>
      </div>

      <div className="card p-4 flex items-start gap-3">
        <HardDrive className="w-4 h-4 text-ink-400 mt-0.5 shrink-0" />
        <div className="min-w-0 flex-1">{servidor}</div>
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
  );
}
