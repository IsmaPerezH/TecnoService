// Lector de codigos de barras y QR usando la camara del dispositivo.
import React, { useId, useRef } from 'react';
import { Camera, Loader2, ScanBarcode, Upload } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';
import { useLectorCodigoBarras } from '../../hooks/useLectorCodigoBarras';

// Modal que escanea códigos de barras y QR desde la cámara en vivo o desde una fotografía.
export default function EscanerCodigoBarras({
  open,
  onClose,
  onDetectado,
  titulo = 'Escanear código de barras',
}) {
  const rawId = useId().replace(/:/g, '');
  const readerId = `tsee-barcode-${rawId}`;
  const inputFileRef = useRef(null);

  const {
    iniciando,
    camaraActiva,
    sinHttps,
    errorCamara,
    procesandoFoto,
    detenerCamara,
    leerDesdeFoto,
  } = useLectorCodigoBarras({ open, readerId, onDetectado, onClose });

  // Lee un código de barras o QR a partir de una imagen seleccionada por el usuario.
  const fotoCodigo = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    await leerDesdeFoto(file);
  };

  if (!open) return null;

  return (
    <Modal
      open={true}
      onClose={async () => {
        await detenerCamara();
        onClose?.();
      }}
      title={titulo}
      size="md"
      icon={ScanBarcode}
      footer={
        <div className="flex items-center justify-between gap-2 w-full">
          <button
            type="button"
            onClick={() => inputFileRef.current?.click()}
            disabled={procesandoFoto}
            className="btn btn-secondary text-xs flex items-center gap-1.5"
          >
            {procesandoFoto ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Camera className="w-3.5 h-3.5" />
            )}
            <span>{procesandoFoto ? 'Leyendo...' : 'Leer desde foto'}</span>
          </button>
          <button
            type="button"
            onClick={async () => {
              await detenerCamara();
              onClose?.();
            }}
            className="btn btn-ghost text-xs"
          >
            Cerrar
          </button>
        </div>
      }
    >
      <div className="space-y-3 text-xs">
        <input
          ref={inputFileRef}
          type="file"
          accept="image/*"
          onChange={fotoCodigo}
          className="hidden"
        />

        {sinHttps && (
          <AlertBanner
            type="warning"
            message="El navegador requiere HTTPS para abrir video en vivo desde una IP local. Usa el botón 'Leer desde foto' para escanear el código con la cámara del celular."
          />
        )}

        {errorCamara && <AlertBanner type="error" message={errorCamara} />}

        <div className="relative overflow-hidden rounded-lg border border-ink-200 bg-ink-900 min-h-[220px] flex items-center justify-center">
          <div id={readerId} className="w-full" />
          {iniciando && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-ink-900/80 text-white">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span>Iniciando cámara...</span>
            </div>
          )}
          {!iniciando && !camaraActiva && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-4 text-center text-ink-200">
              <Upload className="w-6 h-6 text-ink-400" />
              <p className="max-w-xs text-ink-300">
                Toma una foto nítida al código de barras o QR del producto para rellenar el campo automáticamente.
              </p>
            </div>
          )}
        </div>

        <p className="text-[11px] text-ink-500">
          Compatible con códigos EAN-13, UPC, Code-128, Code-39 y QR.
        </p>
      </div>
    </Modal>
  );
}
