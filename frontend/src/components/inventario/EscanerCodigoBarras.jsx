// Lector de codigos de barras y QR usando la camara del dispositivo.
import React, { useEffect, useId, useRef, useState } from 'react';
import { Html5Qrcode } from 'html5-qrcode';
import { Camera, Loader2, ScanBarcode, Upload } from 'lucide-react';
import { Modal, AlertBanner } from '../ui';

// Modal que escanea códigos de barras y QR desde la cámara en vivo o desde una fotografía.
export default function EscanerCodigoBarras({
  open,
  onClose,
  onDetectado,
  titulo = 'Escanear código de barras',
}) {
  const rawId = useId().replace(/:/g, '');
  const readerId = `tsee-barcode-${rawId}`;
  const qrRef = useRef(null);
  const inputFileRef = useRef(null);
  const detectadoRef = useRef(false);

  const [iniciando, setIniciando] = useState(false);
  const [camaraActiva, setCamaraActiva] = useState(false);
  const [sinHttps, setSinHttps] = useState(false);
  const [errorCamara, setErrorCamara] = useState('');
  const [procesandoFoto, setProcesandoFoto] = useState(false);

  // Detiene la cámara y libera el lector de códigos de barras de forma segura.
  const detenerCamara = async () => {
    const inst = qrRef.current;
    if (!inst) return;
    try {
      if (inst.isScanning) {
        await inst.stop();
      }
    } catch {
      // ignorar error al detener si ya estaba cerrada
    }
    try {
      inst.clear();
    } catch {
      // ignorar
    }
    qrRef.current = null;
    setCamaraActiva(false);
  };

  const onDetectadoRef = useRef(onDetectado);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onDetectadoRef.current = onDetectado;
    onCloseRef.current = onClose;
  }, [onDetectado, onClose]);

  useEffect(() => {
    if (!open) return undefined;

    let cancelado = false;
    detectadoRef.current = false;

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

    const iniciar = async () => {
      setIniciando(true);
      try {
        const html5Qr = new Html5Qrcode(readerId);
        qrRef.current = html5Qr;
        await html5Qr.start(
          { facingMode: 'environment' },
          {
            fps: 10,
            qrbox: { width: 250, height: 140 },
            aspectRatio: 1.5,
          },
          async (decodedText) => {
            const codigo = String(decodedText || '').trim();
            if (!codigo || detectadoRef.current) return;
            detectadoRef.current = true;
            await detenerCamara();
            onDetectadoRef.current?.(codigo);
            onCloseRef.current?.();
          },
          () => {}
        );
        if (!cancelado) {
          setCamaraActiva(true);
        } else {
          await detenerCamara();
        }
      } catch (err) {
        if (!cancelado) {
          const msg = String(err?.message || err || '');
          if (msg.toLowerCase().includes('permission') || msg.toLowerCase().includes('notallowed')) {
            setErrorCamara('Permiso de cámara denegado. Puedes usar el botón de foto para leer el código.');
          } else {
            setErrorCamara('No se pudo abrir la cámara en vivo. Puedes tomar una foto del código.');
          }
        }
      } finally {
        if (!cancelado) setIniciando(false);
      }
    };

    const timer = setTimeout(iniciar, 80);
    return () => {
      cancelado = true;
      clearTimeout(timer);
      detenerCamara();
    };
  }, [open, readerId]);

  // Lee un código de barras o QR a partir de una imagen seleccionada por el usuario.
  const fotoCodigo = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    setProcesandoFoto(true);
    setErrorCamara('');
    try {
      await detenerCamara();
      const lector = new Html5Qrcode(readerId);
      const resultado = await lector.scanFile(file, false);
      try {
        lector.clear();
      } catch {
        // ignorar
      }
      const codigo = String(resultado || '').trim();
      if (codigo) {
        onDetectado?.(codigo);
        onClose?.();
      } else {
        setErrorCamara('No se detectó ningún código de barras en la foto.');
      }
    } catch {
      setErrorCamara('No se pudo leer un código de barras en esa foto. Acércate más y asegúrate de tener buena luz.');
    } finally {
      setProcesandoFoto(false);
    }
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
