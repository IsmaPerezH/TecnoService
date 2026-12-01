// Extracción y validación de coordenadas GPS desde texto o ubicación del navegador.
// Separa un texto "latitud, longitud" en sus dos valores.
export const extraerParCoordenadas = (texto) => {
  if (!texto || !String(texto).includes(',')) return null;
  const partes = String(texto)
    .split(',')
    .map((p) => p.trim());
  if (partes.length >= 2 && partes[0] && partes[1]) {
    return { latitud: partes[0], longitud: partes[1] };
  }
  return null;
};

// Pide la ubicación GPS actual al navegador y actualiza los campos del formulario.
export const obtenerUbicacionNavegador = ({ setObteniendoGps, setGpsMensaje, onCoordenadas }) => {
  const notificar = (msg) => {
    setGpsMensaje(msg);
    setTimeout(() => setGpsMensaje(''), 4000);
  };

  if (!navigator.geolocation) {
    setGpsMensaje('Tu navegador no soporta geolocalización GPS.');
    return;
  }
  setObteniendoGps(true);
  setGpsMensaje('Obteniendo coordenadas satelitales en tiempo real...');
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude.toFixed(7);
      const lon = pos.coords.longitude.toFixed(7);
      onCoordenadas(lat, lon);
      setObteniendoGps(false);
      notificar(`GPS capturado: ${lat}, ${lon}`);
    },
    () => {
      setObteniendoGps(false);
      notificar('No se pudo obtener la ubicación GPS del dispositivo.');
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
  );
};

// Detecta si se pegó un par de coordenadas completo en un solo campo y llena ambos.
export const manejarCambioCoordenada = (campo, valor, setEstado, setGpsMensaje) => {
  const par = extraerParCoordenadas(valor);
  if (par) {
    setEstado((prev) => ({ ...prev, latitud: par.latitud, longitud: par.longitud }));
    setGpsMensaje(`Coordenadas asignadas: Lat ${par.latitud}, Lon ${par.longitud}`);
    setTimeout(() => setGpsMensaje(''), 4000);
    return;
  }
  setEstado((prev) => ({ ...prev, [campo]: valor }));
};

// Lee coordenadas desde el portapapeles o pide pegarlas manualmente si no hay permiso.
export const pegarCoordenadasDesdePortapapeles = async (setEstado, setGpsMensaje) => {
  const notificar = (msg) => {
    setGpsMensaje(msg);
    setTimeout(() => setGpsMensaje(''), 4000);
  };

  try {
    const texto = await navigator.clipboard.readText();
    const par = extraerParCoordenadas(texto);
    if (par) {
      setEstado((prev) => ({ ...prev, latitud: par.latitud, longitud: par.longitud }));
      notificar(`Coordenadas pegadas: ${par.latitud}, ${par.longitud}`);
      return;
    }
    notificar('Copia primero las coordenadas de Google Maps en formato: latitud, longitud');
  } catch {
    const manual = prompt('Pega aquí las coordenadas de Google Maps (ej. 17.6978, -97.4691):');
    const par = extraerParCoordenadas(manual);
    if (par) {
      setEstado((prev) => ({ ...prev, latitud: par.latitud, longitud: par.longitud }));
      notificar(`Coordenadas asignadas: ${par.latitud}, ${par.longitud}`);
    }
  }
};
