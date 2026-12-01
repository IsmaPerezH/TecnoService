// Captura de foto de producto desde camara o galeria con compresion.
import React, { useEffect, useRef, useState } from 'react';
import { Camera, Image as ImageIcon, Loader2 } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';

// Redimensiona y comprime una imagen seleccionada a JPEG en base64 para enviarla al servidor.
function comprimirImagenArchivo(file, maxDim = 1280, quality = 0.82) {
  return new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(file);
    const img = new Image();
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error('El archivo no es una imagen válida.'));
    };
    img.onload = () => {
      try {
        let { width, height } = img;
        if (width > maxDim || height > maxDim) {
          if (width >= height) {
            height = Math.round((height * maxDim) / width);
            width = maxDim;
          } else {
            width = Math.round((width * maxDim) / height);
            height = maxDim;
          }
        }
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0, width, height);
        const dataUrl = canvas.toDataURL('image/jpeg', quality);
        resolve(dataUrl.split(',')[1]);
      } catch (err) {
        reject(err);
      } finally {
        URL.revokeObjectURL(objectUrl);
      }
    };
    img.src = objectUrl;
  });
}

// Modal para tomar una foto en vivo con la cámara o elegirla desde la galería y analizar el producto.
export default function CamaraFotoProducto({ open, onClose, onFotoCapturada, analizando }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const inputFileRef = useRef(null);

  const [iniciando, setIniciando] = useState(false);
  const [camaraLista, setCamaraLista] = useState(false);
  const [sinHttps, setSinHttps] = useState(false);
  const [errorCamara, setErrorCamara] = useState('');

  const detenerStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => {
        try {
          t.stop();
        } catch {
          // ignorar
        }
      });
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCamaraLista(false);
  };

  useEffect(() => {
    if (!open) return undefined;

    let cancelado = false;
    const esContextoSeguro =
      typeof window !== 'undefined' &&
      (window.isSecureContext ||
        window.location.hostname === 'localhost' ||
        window.location.hostname === '127.0.0.1');

    queueMicrotask(() => {
      if (cancelado) return;
      setErrorCamara('');
      setSinHttps(!esContextoSeguro || !navigator?.mediaDevices?.getUserMedia);
    });

    if (!esContextoSeguro || !navigator?.mediaDevices?.getUserMedia) {
      return () => {
        cancelado = true;
      };
    }

    const iniciarCamara = async () => {
      setIniciando(true);
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: 'environment' },
            width: { ideal: 1280 },
            height: { ideal: 960 },
          },
          audio: false,
        });
        if (cancelado) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setCamaraLista(true);
      } catch (err) {
        if (!cancelado) {
          const msg = String(err?.message || err || '').toLowerCase();
          if (msg.includes('permission') || msg.includes('notallowed')) {
            setErrorCamara('Permiso de cámara denegado. Puedes elegir una foto desde tu galería.');
          } else {
            setErrorCamara('No se pudo abrir la cámara en vivo. Puedes elegir una foto desde tu galería.');
          }
        }
      } finally {
        if (!cancelado) setIniciando(false);
      }
    };

    iniciarCamara();
    return () => {
      cancelado = true;
      detenerStream();
    };
  }, [open]);

  // Captura el cuadro actual del video, lo comprime y devuelve la imagen en base64.
  const capturarFrame = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return;

    const maxDim = 1280;
    let width = video.videoWidth;
    let height = video.videoHeight;
    if (width > maxDim || height > maxDim) {
      if (width >= height) {
        height = Math.round((height * maxDim) / width);
        width = maxDim;
      } else {
        width = Math.round((width * maxDim) / height);
        height = maxDim;
      }
    }
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    canvas.getContext('2d').drawImage(video, 0, 0, width, height);
    const b64 = canvas.toDataURL('image/jpeg', 0.84).split(',')[1];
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
