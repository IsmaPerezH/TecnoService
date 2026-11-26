import React from 'react';
import {
  RefreshCw,
  QrCode,
  KeyRound,
  Eye,
  EyeOff,
  Trash2,
  Plus,
  CheckCircle2,
} from 'lucide-react';
import { ActionButton, Badge, Modal } from '../ui';

export default function TabConfigWhatsApp({
  config,
  setConfig,
  estadoConector,
  verificandoEstado,
  onVerificarEstado,
  guardandoConfig,
  onGuardarConfig,
  mostrarApiKey,
  onToggleMostrarApiKey,
  geminiKeys,
  setGeminiKeys,
  mostrarGeminiKeys,
  setMostrarGeminiKeys,
  modalQrAbierto,
  onAbrirModalQr,
  onCerrarModalQr,
  qrData,
  generandoQr,
  onObtenerQr,
}) {
  return (
    <>
      <div className="space-y-6">
        <div className="card p-5 bg-white border border-ink-200 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-ink-100 pb-3">
            <div className="flex items-center gap-2.5">
              <div
                className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                  estadoConector?.conectado
                    ? 'bg-emerald-500'
                    : estadoConector?.estado === 'close'
                    ? 'bg-amber-500'
                    : 'bg-red-500'
                }`}
              />
              <h3 className="text-sm font-semibold text-ink-900">
                Estado del Conector de WhatsApp
              </h3>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Badge
                tone={
                  estadoConector?.conectado
                    ? 'emerald'
                    : estadoConector?.estado === 'close'
                    ? 'amber'
                    : 'red'
                }
              >
                {estadoConector?.conectado
                  ? 'En línea y vinculado'
                  : estadoConector?.estado === 'close'
                  ? 'Requiere vinculación (QR)'
                  : estadoConector?.estado || 'Desconectado'}
              </Badge>
              <button
                type="button"
                onClick={onVerificarEstado}
                disabled={verificandoEstado}
                className="btn btn-secondary text-xs flex items-center gap-1.5 py-1 px-2.5 cursor-pointer text-ink-600 hover:text-ink-900"
                title="Comprobar conexión en tiempo real"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${verificandoEstado ? 'animate-spin' : ''}`} />
                <span>Verificar</span>
              </button>
              <button
                type="button"
                onClick={onAbrirModalQr}
                className="btn btn-secondary text-xs flex items-center gap-1.5 py-1 px-2.5 cursor-pointer text-ink-600 hover:text-ink-900"
                title="Vincular o cambiar dispositivo"
              >
                <QrCode className="w-3.5 h-3.5" />
                <span>{estadoConector?.conectado ? 'Cambiar cuenta' : 'Vincular WhatsApp'}</span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded-lg border border-ink-200 bg-ink-50/50">
              <span className="text-[11px] text-ink-500 block mb-0.5">Conector WhatsApp</span>
              <span className="font-semibold text-ink-900">Evolution API</span>
            </div>
            <div className="p-3 rounded-lg border border-ink-200 bg-ink-50/50">
              <span className="text-[11px] text-ink-500 block mb-0.5">Instancia</span>
              <span className="font-mono font-semibold text-ink-900">
                {config.evolution_instance || '—'}
              </span>
            </div>
            <div className="p-3 rounded-lg border border-ink-200 bg-ink-50/50">
              <span className="text-[11px] text-ink-500 block mb-0.5">Servidor URL</span>
              <span className="font-mono text-ink-700 truncate block" title={config.evolution_url}>
                {config.evolution_url || '—'}
              </span>
            </div>
            <div className="p-3 rounded-lg border border-ink-200 bg-ink-50/50">
              <span className="text-[11px] text-ink-500 block mb-0.5">Teléfono de Soporte</span>
              <span className="font-mono font-semibold text-ink-900">
                {config.whatsapp_soporte || '—'}
              </span>
            </div>
          </div>
        </div>

        <form
          onSubmit={onGuardarConfig}
          className="card p-5 bg-white border border-ink-200 space-y-5"
        >
          <div className="flex items-center justify-between border-b border-ink-100 pb-3">
            <h3 className="text-sm font-semibold text-ink-900">Evolution API</h3>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 pt-1">
            <div>
              <label className="label">URL de Evolution API</label>
              <input
                type="text"
                className="input font-mono text-xs"
                value={config.evolution_url}
                onChange={(e) => setConfig({ ...config, evolution_url: e.target.value })}
                placeholder="http://localhost:8080"
                required
              />
            </div>
            <div>
              <label className="label">Instancia</label>
              <input
                type="text"
                className="input font-mono text-xs"
                value={config.evolution_instance}
                onChange={(e) => setConfig({ ...config, evolution_instance: e.target.value })}
                placeholder="tsee_instance"
                required
              />
            </div>
            <div>
              <label className="label">
                API Key {config.evolution_api_key_configurada && '(Guardada en servidor)'}
              </label>
              <div className="relative">
                <input
                  type={mostrarApiKey ? 'text' : 'password'}
                  className="input font-mono text-xs pr-8"
                  value={config.evolution_api_key}
                  onChange={(e) => setConfig({ ...config, evolution_api_key: e.target.value })}
                  placeholder={
                    config.evolution_api_key_configurada
                      ? '•••••••• (dejar vacío para conservar)'
                      : 'Ingresa la API Key'
                  }
                />
                <button
                  type="button"
                  onClick={onToggleMostrarApiKey}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 cursor-pointer"
                  tabIndex={-1}
                >
                  {mostrarApiKey ? (
                    <EyeOff className="w-3.5 h-3.5" />
                  ) : (
                    <Eye className="w-3.5 h-3.5" />
                  )}
                </button>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-2 border-t border-ink-100">
            <div>
              <label className="label">Teléfono de atención (10 dígitos)</label>
              <input
                type="text"
                className="input font-mono text-xs"
                value={config.whatsapp_soporte}
                onChange={(e) => setConfig({ ...config, whatsapp_soporte: e.target.value })}
                placeholder="9531281949"
              />
            </div>
            <div>
              <label className="label">Números admin para comandos WhatsApp</label>
              <input
                type="text"
                className="input font-mono text-xs"
                value={config.whatsapp_admin_numeros || ''}
                onChange={(e) =>
                  setConfig({ ...config, whatsapp_admin_numeros: e.target.value })
                }
                placeholder="9531281949, 9530000000"
              />
            </div>
          </div>

          <div className="flex justify-end pt-2 border-t border-ink-100">
            <ActionButton type="submit" variant="primary" disabled={guardandoConfig}>
              {guardandoConfig ? 'Guardando...' : 'Guardar configuración'}
            </ActionButton>
          </div>
        </form>

        <form
          onSubmit={onGuardarConfig}
          className="card p-5 bg-white border border-ink-200 space-y-4"
        >
          <div className="border-b border-ink-100 pb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-ink-400" />
              <h3 className="text-sm font-semibold text-ink-900">Google Gemini</h3>
            </div>
            <Badge tone={config.gemini_api_key_configurada ? 'emerald' : 'amber'}>
              {config.gemini_api_key_configurada ? 'Activa' : 'Sin clave'}
            </Badge>
          </div>

          <div className="space-y-3 pt-1">
            <label className="text-xs font-semibold text-ink-800 block">API Keys</label>

            {geminiKeys.map((keyVal, idx) => (
              <div key={idx} className="flex flex-wrap sm:flex-nowrap items-center gap-2">
                <div className="w-full sm:w-24 shrink-0">
                  <span className="text-[11px] font-medium text-ink-600">
                    {idx === 0 ? 'Principal' : `Respaldo ${idx}`}
                  </span>
                </div>

                <div className="relative flex-1">
                  <input
                    type={mostrarGeminiKeys[idx] ? 'text' : 'password'}
                    className="input font-mono text-xs pr-8 w-full"
                    value={keyVal}
                    onChange={(e) => {
                      const nuevaLista = [...geminiKeys];
                      nuevaLista[idx] = e.target.value;
                      setGeminiKeys(nuevaLista);
                    }}
                    placeholder={
                      config.gemini_api_key_configurada && !keyVal
                        ? '•••••••••••••••••••••••••••••••• (Guardada en servidor)'
                        : 'AIzaSy...'
                    }
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setMostrarGeminiKeys((prev) => ({ ...prev, [idx]: !prev[idx] }))
                    }
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 cursor-pointer"
                    tabIndex={-1}
                  >
                    {mostrarGeminiKeys[idx] ? (
                      <EyeOff className="w-3.5 h-3.5" />
                    ) : (
                      <Eye className="w-3.5 h-3.5" />
                    )}
                  </button>
                </div>

                {geminiKeys.length > 1 && (
                  <button
                    type="button"
                    onClick={() => {
                      const filtradas = geminiKeys.filter((_, i) => i !== idx);
                      setGeminiKeys(filtradas);
                    }}
                    className="btn btn-secondary p-2 text-ink-400 hover:text-red-600 hover:border-red-200 cursor-pointer"
                    title="Eliminar clave"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}

            <div className="pt-1">
              <button
                type="button"
                onClick={() => setGeminiKeys([...geminiKeys, ''])}
                className="btn btn-secondary text-xs flex items-center gap-1.5 py-1.5 px-3 cursor-pointer text-brand-700 border-brand-200 hover:bg-brand-50/50"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Agregar clave</span>
              </button>
            </div>
          </div>

          <div className="pt-2 border-t border-ink-100 max-w-md">
            <label className="label">Modelo</label>
            <select
              value={config.gemini_model || 'gemini-2.5-flash'}
              onChange={(e) => setConfig({ ...config, gemini_model: e.target.value })}
              className="input text-xs font-mono cursor-pointer"
            >
              <option value="gemini-2.5-flash">gemini-2.5-flash (Recomendado)</option>
              <option value="gemini-3-flash-preview">gemini-3-flash-preview</option>
              <option value="gemini-2.5-pro">gemini-2.5-pro</option>
              <option value="gemini-1.5-flash">gemini-1.5-flash</option>
            </select>
          </div>

          <div className="flex justify-end pt-2 border-t border-ink-100">
            <ActionButton type="submit" variant="primary" disabled={guardandoConfig}>
              {guardandoConfig ? 'Guardando...' : 'Guardar'}
            </ActionButton>
          </div>
        </form>
      </div>

      <Modal
        open={modalQrAbierto}
        onClose={onCerrarModalQr}
        title="Vincular WhatsApp"
        subtitle="Escanea el código QR con el celular que enviará los avisos."
        size="md"
        icon={QrCode}
        footer={
          <div className="flex flex-wrap items-center justify-between gap-2 w-full">
            <span className="text-xs text-ink-400">
              Instancia:{' '}
              <strong className="font-mono text-ink-600">{config.evolution_instance}</strong>
            </span>
            <div className="flex items-center gap-2">
              {qrData?.qr_base64 && (
                <button
                  type="button"
                  onClick={() => onObtenerQr(false)}
                  disabled={generandoQr}
                  className="btn btn-secondary text-xs flex items-center gap-1.5"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${generandoQr ? 'animate-spin' : ''}`} />
                  <span>{generandoQr ? 'Generando...' : 'Actualizar QR'}</span>
                </button>
              )}
              <button
                type="button"
                onClick={onCerrarModalQr}
                className="btn btn-primary text-xs"
              >
                Listo
              </button>
            </div>
          </div>
        }
      >
        <div className="space-y-4">
          {generandoQr ? (
            <div className="text-center space-y-2 p-10 border border-ink-100 rounded-xl bg-ink-50/30">
              <RefreshCw className="w-8 h-8 text-brand-600 animate-spin mx-auto" />
              <p className="text-xs text-ink-600 font-medium">
                Consultando servidor de WhatsApp...
              </p>
            </div>
          ) : qrData?.qr_base64 ? (
            <div className="space-y-4">
              <ol className="space-y-1.5 list-decimal list-inside text-xs text-ink-600 bg-ink-50/50 p-3 rounded-lg border border-ink-100">
                <li>Abre WhatsApp en tu teléfono celular.</li>
                <li>
                  Ve a <strong>Dispositivos vinculados</strong>.
                </li>
                <li>
                  Toca <strong>Vincular un dispositivo</strong> y escanea el código.
                </li>
              </ol>

              <div className="flex flex-col items-center justify-center p-4 rounded-xl border border-ink-200 bg-ink-50/30">
                <div className="p-3 bg-white border border-ink-200 rounded-lg shadow-sm">
                  <img
                    src={
                      qrData.qr_base64.startsWith('data:')
                        ? qrData.qr_base64
                        : `data:image/png;base64,${qrData.qr_base64}`
                    }
                    alt="Código QR WhatsApp"
                    className="w-52 h-52 object-contain"
                  />
                </div>
                <span className="text-[11px] text-ink-500 mt-2">
                  Escanea el código antes de que caduque
                </span>
              </div>
            </div>
          ) : qrData?.conectado ? (
            <div className="space-y-4">
              <div className="p-4 rounded-xl border border-emerald-200 bg-emerald-50/50 space-y-2">
                <div className="flex items-center gap-2.5 text-emerald-800">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                  <div>
                    <p className="text-xs font-semibold">WhatsApp ya se encuentra vinculado</p>
                    <p className="text-[11px] text-emerald-700 font-mono mt-0.5">
                      {qrData.phone
                        ? `Número conectado: +${qrData.phone}`
                        : `Instancia activa: ${config.evolution_instance}`}
                    </p>
                  </div>
                </div>
                <p className="text-xs text-ink-600 leading-relaxed pt-1 border-t border-emerald-100">
                  Esta instancia ya tiene una sesión activa de WhatsApp. Para vincular un número
                  diferente o generar un nuevo código QR, es necesario desvincular la sesión
                  actual.
                </p>
              </div>

              <div className="p-4 rounded-xl border border-ink-200 bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="text-xs text-ink-600">
                  <p className="font-semibold text-ink-900">¿Deseas cambiar a otro número?</p>
                  <p className="text-[11px] text-ink-500">
                    Se cerrará la sesión actual para generar un nuevo código QR.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onObtenerQr(true)}
                  disabled={generandoQr}
                  className="btn btn-secondary text-xs text-red-600 border-red-200 hover:bg-red-50 flex items-center justify-center gap-1.5 shrink-0 py-2 px-3.5 cursor-pointer font-medium"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${generandoQr ? 'animate-spin' : ''}`} />
                  <span>Desvincular y generar nuevo QR</span>
                </button>
              </div>
            </div>
          ) : (
            <div className="text-center space-y-3 p-8 border border-ink-200 rounded-xl bg-ink-50/30">
              <QrCode className="w-10 h-10 text-ink-300 mx-auto" />
              <p className="text-xs text-ink-600">
                {qrData?.mensaje ||
                  'Presiona el botón para generar el código QR de vinculación.'}
              </p>
              <button
                type="button"
                onClick={() => onObtenerQr(false)}
                disabled={generandoQr}
                className="btn btn-primary text-xs flex items-center gap-1.5 mx-auto py-2 px-4 cursor-pointer"
              >
                <QrCode className="w-4 h-4" />
                <span>Generar código QR</span>
              </button>
            </div>
          )}
        </div>
      </Modal>
    </>
  );
}
