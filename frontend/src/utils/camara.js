// Utilidades compartidas para abrir la camara, comprimir imagenes y capturar cuadros de video.

// Indica si el navegador permite abrir la camara en el contexto actual.
export function esContextoCamaraSeguro() {
  if (typeof window === 'undefined') return false;
  return Boolean(
    window.isSecureContext ||
      window.location.hostname === 'localhost' ||
      window.location.hostname === '127.0.0.1'
  );
}

// Indica si el navegador expone la API de camara en este dispositivo.
export function tieneApiCamara() {
  return typeof navigator !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia);
}

// Detecta si el error de la camara corresponde a un permiso denegado.
export function esErrorPermisoCamara(err) {
  const msg = String(err?.message || err || '').toLowerCase();
  return msg.includes('permission') || msg.includes('notallowed');
}

// Redimensiona y comprime una imagen seleccionada a JPEG en base64 para enviarla al servidor.
export function comprimirImagenArchivo(file, maxDim = 1280, quality = 0.82) {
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

// Captura el cuadro actual de un video y lo devuelve comprimido en base64.
export function capturarFrameVideo(video, maxDim = 1280, quality = 0.84) {
  if (!video || !video.videoWidth || !video.videoHeight) return null;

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
  return canvas.toDataURL('image/jpeg', quality).split(',')[1];
}
