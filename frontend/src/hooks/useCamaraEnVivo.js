// Administra el stream de video en vivo de la camara trasera y su ciclo de vida.
import { useCallback, useEffect, useRef, useState } from 'react';
import { esErrorPermisoCamara } from '../utils/camara';
import { useContextoCamara } from './useContextoCamara';

// Abre la camara al mostrar el modal y libera el stream al cerrarlo o desmontarlo.
export function useCamaraEnVivo({
  open,
  videoRef,
  mensajePermiso = 'Permiso de cámara denegado. Puedes elegir una foto desde tu galería.',
  mensajeError = 'No se pudo abrir la cámara en vivo. Puedes elegir una foto desde tu galería.',
}) {
  const streamRef = useRef(null);
  const { esSeguro, sinHttps, errorCamara, setErrorCamara } = useContextoCamara(open);
  const [iniciando, setIniciando] = useState(false);
  const [camaraLista, setCamaraLista] = useState(false);

  const detenerStream = useCallback(() => {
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
  }, [videoRef]);

  useEffect(() => {
    if (!open || !esSeguro) return undefined;

    let cancelado = false;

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
          setErrorCamara(esErrorPermisoCamara(err) ? mensajePermiso : mensajeError);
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
  }, [open, esSeguro, detenerStream, videoRef, mensajePermiso, mensajeError, setErrorCamara]);

  return { iniciando, camaraLista, sinHttps, errorCamara, setErrorCamara, detenerStream };
}
