import { useCallback, useEffect, useState } from 'react';
import api from '../../services/api';

const TEXTOS_BASE = {
  errorCarga: 'No se pudo cargar la información de respaldos.',
  exitoConfig: 'Configuración de respaldos guardada.',
  errorConfig: 'No se pudo guardar la configuración.',
  errorRclone: 'Error al verificar rclone.',
  errorEjecutar: 'Error al ejecutar el respaldo.',
  errorSubir: 'No se pudo subir el respaldo a Drive.',
  errorDescargar: 'No se pudo descargar el respaldo.',
  errorEliminar: 'No se pudo eliminar el respaldo.',
  exitoEliminar: 'Respaldo eliminado.',
  exitoSubida: (etiqueta) => `Respaldo ${etiqueta} subido a Google Drive.`,
};

/**
 * Estado y acciones compartidas por los respaldos de base de datos y MikroTik.
 * Cada pestaña aporta su endpoint, configuración inicial y la acción de ejecución.
 */
export function useRespaldos({
  endpoint,
  configInicial,
  routerId = '',
  refrescarTrigger = 0,
  textos = {},
  onEjecutar,
  etiquetaSubida = (item) => item.archivo || `#${item.id}`,
}) {
  const t = { ...TEXTOS_BASE, ...textos };
  const [config, setConfig] = useState(configInicial);
  const [herramienta, setHerramienta] = useState(null);
  const [rclone, setRclone] = useState(null);
  const [proximaEjecucion, setProximaEjecucion] = useState(null);
  const [directorioLocal, setDirectorioLocal] = useState('');
  const [respaldos, setRespaldos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [guardandoConfig, setGuardandoConfig] = useState(false);
  const [verificandoRclone, setVerificandoRclone] = useState(false);
  const [ejecutando, setEjecutando] = useState(false);
  const [subiendoId, setSubiendoId] = useState(null);
  const [descargandoKey, setDescargandoKey] = useState('');
  const [respaldoAEliminar, setRespaldoAEliminar] = useState(null);
  const [eliminando, setEliminando] = useState(false);
  const [msg, setMsg] = useState(null);

  const fetchDatos = useCallback(async () => {
    const params = routerId ? { router_id: routerId, limite: 50 } : { limite: 50 };
    const [cfgRes, listRes] = await Promise.all([
      api.get(`${endpoint}/config`),
      api.get(endpoint, { params }),
    ]);
    return { cfg: cfgRes.data, lista: listRes.data };
  }, [endpoint, routerId]);

  const aplicarDatos = useCallback((cfg, lista) => {
    if (cfg?.config) setConfig(cfg.config);
    setHerramienta(cfg?.herramienta || null);
    setRclone(cfg?.rclone || null);
    setProximaEjecucion(cfg?.proxima_ejecucion || null);
    setDirectorioLocal(cfg?.directorio_local || '');
    setRespaldos(lista?.items || []);
  }, []);

  useEffect(() => {
    let activo = true;
    fetchDatos()
      .then(({ cfg, lista }) => {
        if (activo) aplicarDatos(cfg, lista);
      })
      .catch((err) => {
        if (activo) {
          setMsg({
            type: 'error',
            text: err.response?.data?.detail || t.errorCarga,
          });
        }
      })
      .finally(() => {
        if (activo) setCargando(false);
      });
    return () => {
      activo = false;
    };
  }, [fetchDatos, aplicarDatos, t.errorCarga, refrescarTrigger]);

  const cargarTodo = useCallback(async () => {
    try {
      const { cfg, lista } = await fetchDatos();
      aplicarDatos(cfg, lista);
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || t.errorCarga,
      });
    } finally {
      setCargando(false);
    }
  }, [fetchDatos, aplicarDatos, t.errorCarga]);

  // Guarda la frecuencia, retención y opciones de Google Drive en el servidor.
  const guardarConfig = async (e) => {
    e.preventDefault();
    if (guardandoConfig) return;
    setGuardandoConfig(true);
    setMsg(null);
    try {
      const res = await api.put(`${endpoint}/config`, {
        ...config,
        dia_semana: parseInt(config.dia_semana, 10),
        retencion_dias: parseInt(config.retencion_dias, 10) || 30,
      });
      if (res.data?.config) setConfig(res.data.config);
      setHerramienta(res.data?.herramienta || null);
      setRclone(res.data?.rclone || null);
      setProximaEjecucion(res.data?.proxima_ejecucion || null);
      setMsg({ type: 'success', text: t.exitoConfig });
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || t.errorConfig,
      });
    } finally {
      setGuardandoConfig(false);
    }
  };

  // Comprueba si rclone está instalado y conectado con el remoto de Google Drive.
  const verificarRclone = async () => {
    if (verificandoRclone) return;
    setVerificandoRclone(true);
    setMsg(null);
    try {
      const res = await api.get(`${endpoint}/rclone-estado`, {
        params: { remote: config.rclone_remote },
      });
      setRclone(res.data);
      if (res.data?.instalado && res.data?.remoto_configurado_ok) {
        setMsg({
          type: 'success',
          text: `rclone conectado correctamente con el remoto "${config.rclone_remote}".`,
        });
      } else if (res.data?.instalado) {
        setMsg({
          type: 'warning',
          text: res.data.detalle_error || 'rclone detectado, pero falta configurar el remoto de Google Drive.',
        });
      } else {
        setMsg({
          type: 'warning',
          text: res.data?.detalle_error || 'rclone no está instalado en el servidor.',
        });
      }
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || t.errorRclone,
      });
    } finally {
      setVerificandoRclone(false);
    }
  };

  // Dispara el respaldo inmediato; la pestaña define cómo interpretar la respuesta.
  const ejecutarRespaldo = async () => {
    if (ejecutando) return;
    setEjecutando(true);
    setMsg(null);
    try {
      const resultado = await onEjecutar({ api, config, routerId });
      if (resultado) setMsg(resultado);
      await cargarTodo();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || t.errorEjecutar,
      });
    } finally {
      setEjecutando(false);
    }
  };

  // Sube o reintenta el envío de un respaldo local hacia Google Drive.
  const subirDrive = async (item) => {
    if (subiendoId !== null) return;
    setSubiendoId(item.id);
    setMsg(null);
    try {
      await api.post(`${endpoint}/${item.id}/subir-drive`);
      setMsg({ type: 'success', text: t.exitoSubida(etiquetaSubida(item)) });
      await cargarTodo();
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || t.errorSubir,
      });
      await cargarTodo();
    } finally {
      setSubiendoId(null);
    }
  };

  // Descarga un archivo binario y lo entrega al navegador.
  const descargarArchivo = async ({ url, filename, key, errorMsg }) => {
    setDescargandoKey(key);
    try {
      const res = await api.get(url, { responseType: 'blob' });
      const blobUrl = window.URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(blobUrl);
    } catch (err) {
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || errorMsg || t.errorDescargar,
      });
    } finally {
      setDescargandoKey('');
    }
  };

  // Borra el registro y los archivos locales del respaldo seleccionado.
  const confirmarEliminar = async () => {
    if (!respaldoAEliminar || eliminando) return;
    setEliminando(true);
    try {
      await api.delete(`${endpoint}/${respaldoAEliminar.id}`);
      setRespaldoAEliminar(null);
      setMsg({ type: 'success', text: t.exitoEliminar });
      await cargarTodo();
    } catch (err) {
      setRespaldoAEliminar(null);
      setMsg({
        type: 'error',
        text: err.response?.data?.detail || t.errorEliminar,
      });
    } finally {
      setEliminando(false);
    }
  };

  const driveListo = Boolean(rclone?.instalado && rclone?.remoto_configurado_ok);

  return {
    config,
    setConfig,
    herramienta,
    rclone,
    proximaEjecucion,
    directorioLocal,
    respaldos,
    cargando,
    guardandoConfig,
    verificandoRclone,
    ejecutando,
    subiendoId,
    descargandoKey,
    respaldoAEliminar,
    setRespaldoAEliminar,
    eliminando,
    msg,
    setMsg,
    cargarTodo,
    guardarConfig,
    verificarRclone,
    ejecutarRespaldo,
    subirDrive,
    descargarArchivo,
    confirmarEliminar,
    driveListo,
  };
}
