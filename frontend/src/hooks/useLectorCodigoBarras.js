// Administra el lector Html5Qrcode para escanear codigos desde video o desde una foto.
import { useCallback, useEffect, useRef, useState } from 'react';
import { Html5Qrcode } from 'html5-qrcode';
import { esErrorPermisoCamara } from '../utils/camara';
import { useContextoCamara } from './useContextoCamara';

// Inicia y detiene el lector de codigos de barras segun el estado del modal.
export function useLectorCodigoBarras({
  open,
  readerId,
  onDetectado,
  onClose,
  mensajePermiso = 'Permiso de cámara denegado. Puedes usar el botón de foto para leer el código.',
  mensajeError = 'No se pudo abrir la cámara en vivo. Puedes tomar una foto del código.',
}) {
  const qrRef = useRef(null);
  const detectadoRef = useRef(false);
  const { esSeguro, sinHttps, errorCamara, setErrorCamara } = useContextoCamara(open);
  const [iniciando, setIniciando] = useState(false);
  const [camaraActiva, setCamaraActiva] = useState(false);
  const [procesandoFoto, setProcesandoFoto] = useState(false);

  const onDetectadoRef = useRef(onDetectado);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onDetectadoRef.current = onDetectado;
    onCloseRef.current = onClose;
  }, [onDetectado, onClose]);

  // Detiene la cámara y libera el lector de códigos de barras de forma segura.
  const detenerCamara = useCallback(async () => {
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
  }, []);

  useEffect(() => {
    if (!open || !esSeguro) return undefined;

    let cancelado = false;
    detectadoRef.current = false;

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
          setErrorCamara(esErrorPermisoCamara(err) ? mensajePermiso : mensajeError);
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
  }, [
    open,
    esSeguro,
    readerId,
    detenerCamara,
    mensajePermiso,
    mensajeError,
    setErrorCamara,
  ]);

  // Lee un código de barras o QR a partir de una imagen seleccionada por el usuario.
  const leerDesdeFoto = async (file) => {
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
        onDetectadoRef.current?.(codigo);
        onCloseRef.current?.();
        return true;
      }
      setErrorCamara('No se detectó ningún código de barras en la foto.');
      return false;
    } catch {
      setErrorCamara(
        'No se pudo leer un código de barras en esa foto. Acércate más y asegúrate de tener buena luz.'
      );
      return false;
    } finally {
      setProcesandoFoto(false);
    }
  };

  return {
    iniciando,
    camaraActiva,
    sinHttps,
    errorCamara,
    procesandoFoto,
    detenerCamara,
    leerDesdeFoto,
  };
}
