// Detecta si el navegador puede abrir la camara y expone el estado de error compartido.
import { useEffect, useState } from 'react';
import { esContextoCamaraSeguro, tieneApiCamara } from '../utils/camara';

// Mantiene el aviso de HTTPS y el error de camara para los modales de captura.
export function useContextoCamara(open) {
  const [sinHttps, setSinHttps] = useState(false);
  const [errorCamara, setErrorCamara] = useState('');
  const esSeguro = esContextoCamaraSeguro() && tieneApiCamara();

  useEffect(() => {
    if (!open) return undefined;
    let cancelado = false;
    queueMicrotask(() => {
      if (cancelado) return;
      setErrorCamara('');
      setSinHttps(!esSeguro);
    });
    return () => {
      cancelado = true;
    };
  }, [open, esSeguro]);

  return { esSeguro, sinHttps, errorCamara, setErrorCamara };
}
