// Captura de foto de producto desde camara o galeria con compresion.
import React, { useRef } from 'react';
import { Camera, Image as ImageIcon, Loader2 } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';
import { useCamaraEnVivo } from '../../hooks/useCamaraEnVivo';
import { capturarFrameVideo, comprimirImagenArchivo } from '../../utils/camara';

// Modal para tomar una foto en vivo con la cámara o elegirla desde la galería y analizar el producto.
export default function CamaraFotoProducto({ open, onClose, onFotoCapturada, analizando }) {
  const videoRef = useRef(null);
  const inputFileRef = useRef(null);

  const { iniciando, camaraLista, sinHttps, errorCamara, setErrorCamara, detenerStream } =
    useCamaraEnVivo({ open, videoRef });

  // Captura el cuadro actual del video, lo comprime y devuelve la imagen en base64.
  const capturarFrame = () => {
    const b64 = capturarFrameVideo(videoRef.current);
    if (!b64) return;
    detenerStream();
    onFotoCapturada?.(b64);
    onClose?.();
  };

  // Procesa una imagen elegida desde el dispositivo y la envía al formulario.
  const handleArchivo = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const b64 = await comprimirImagenArchivo(file);
      detenerStream();
      onFotoCapturada?.(b64);
      onClose?.();
    } catch (err) {
      setErrorCamara(err?.message || 'No se pudo procesar la imagen seleccionada.');
    }
  };

  if (!open) return null;

  return (
    <Modal
      open={true}
      onClose={() => {
        detenerStream();
        onClose?.();
      }}
      title="Foto de caja o etiqueta"
      size="md"
      icon={Camera}
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2 w-full">
          <button
            type="button"
            onClick={() => inputFileRef.current?.click()}
            disabled={analizando}
            className="btn btn-secondary text-xs flex items-center gap-1.5"
          >
            <ImageIcon className="w-3.5 h-3.5" />
            <span>Elegir de galería</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                detenerStream();
                onClose?.();
              }}
              className="btn btn-ghost text-xs"
            >
              Cancelar
            </button>
            {camaraLista && (
              <button
                type="button"
                onClick={capturarFrame}
                disabled={analizando}
                className="btn btn-primary text-xs flex items-center gap-1.5"
              >
                <Camera className="w-3.5 h-3.5" />
                <span>Capturar y analizar</span>
              </button>
            )}
          </div>
        </div>
      }
    >
      <div className="space-y-3 text-xs">
        <input
          ref={inputFileRef}
          type="file"
          accept="image/*"
          onChange={handleArchivo}
          className="hidden"
        />

        {sinHttps && (
          <AlertBanner
            type="warning"
            message="Estás entrando por HTTP (sin HTTPS). Para tomar foto en vivo sin que Android cierre la pestaña, activa HTTPS (por ejemplo con Tailscale HTTPS) o toma la foto antes y selecciónala con 'Elegir de galería'."
          />
        )}

        {errorCamara && <AlertBanner type="error" message={errorCamara} />}

        <div className="relative overflow-hidden rounded-lg border border-ink-200 bg-ink-900 min-h-[240px] flex items-center justify-center">
          <video
            ref={videoRef}
            playsInline
            autoPlay
            muted
            className={`w-full max-h-[360px] object-cover ${camaraLista ? 'block' : 'hidden'}`}
          />
          {iniciando && (
            <div className="flex flex-col items-center justify-center gap-2 text-white p-6">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span>Abriendo cámara...</span>
            </div>
          )}
          {!iniciando && !camaraLista && (
            <div className="flex flex-col items-center justify-center gap-2 text-center text-ink-300 p-6">
              <ImageIcon className="w-6 h-6 text-ink-400" />
              <p className="max-w-xs">
                Usa <strong>Elegir de galería</strong> para seleccionar una foto ya tomada de la caja o etiqueta del producto.
              </p>
            </div>
          )}
        </div>

        <p className="text-[11px] text-ink-500">
          Enfoca el frente de la caja o la etiqueta con marca, modelo y código de barras.
        </p>
      </div>
    </Modal>
  );
}
