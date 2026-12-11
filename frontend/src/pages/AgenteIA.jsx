// Pantalla de WhatsApp y Avisos: cola de notificaciones y conexión con Evolution y Gemini.
import React, { useState, useEffect, useCallback } from 'react';
import { MessageSquare, Settings } from 'lucide-react';
import api from '../services/api';
import { PageHeader, PageTabs, ToastNotification } from '../components/ui';
import TabNotificacionesWhatsApp from '../components/agente/TabNotificacionesWhatsApp';
import TabConfigWhatsApp from '../components/agente/TabConfigWhatsApp';

// Administra la cola de avisos por WhatsApp y la configuración del conector.
export default function AgenteIA() {
  const [tabActiva, setTabActiva] = useState('notificaciones');
  const [toast, setToast] = useState(null);

  const [notificaciones, setNotificaciones] = useState([]);
  const [cargandoNotif, setCargandoNotif] = useState(true);
  const [buscarNotif, setBuscarNotif] = useState('');
  const [filtroEstadoNotif, setFiltroEstadoNotif] = useState('todas');
  const [despachandoCola, setDespachandoCola] = useState(false);

  const [modalEnviarAbierto, setModalEnviarAbierto] = useState(false);
  const [formEnvioManual, setFormEnvioManual] = useState({
    cliente_id: '',
    tipo: 'recordatorio_3d',
    mensaje: '',
  });
  const [enviandoManual, setEnviandoManual] = useState(false);

  const [config, setConfig] = useState({
    whatsapp_provider: 'evolution',
    evolution_url: 'http://localhost:8080',
    evolution_api_key: '',
    evolution_api_key_configurada: false,
    evolution_instance: 'tsee_instance',
    whatsapp_soporte: '9531281949',
    whatsapp_admin_numeros: '',
    ai_provider: 'gemini',
    gemini_api_key: '',
    gemini_api_key_configurada: false,
    gemini_model: 'gemini-3-flash-preview',
    sintesis_ia: 'auto',
  });
  const [estadoConector, setEstadoConector] = useState(null);
  const [guardandoConfig, setGuardandoConfig] = useState(false);
  const [qrData, setQrData] = useState(null);
  const [generandoQr, setGenerandoQr] = useState(false);
  const [mostrarApiKey, setMostrarApiKey] = useState(false);
  const [verificandoEstado, setVerificandoEstado] = useState(false);
  const [geminiKeys, setGeminiKeys] = useState(['']);
  const [mostrarGeminiKeys, setMostrarGeminiKeys] = useState({});
  const [modalQrAbierto, setModalQrAbierto] = useState(false);

  const mostrarToast = useCallback((type, message) => {
    setToast({ type, message });
  }, []);

  const cargarConfiguracion = useCallback(async () => {
    try {
      const res = await api.get('/agente/configuracion');
      setConfig((prev) => ({
        ...prev,
        ...res.data,
        evolution_api_key: '',
        gemini_api_key: '',
      }));
      const keysCount =
        res.data?.gemini_api_keys_count || (res.data?.gemini_api_key_configurada ? 1 : 1);
      setGeminiKeys(Array.from({ length: Math.max(1, keysCount) }, () => ''));
    } catch (err) {
      console.error('Error al cargar configuración de agente:', err);
    }
  }, []);

  const cargarEstadoWhatsApp = useCallback(async () => {
    try {
      const res = await api.get('/agente/whatsapp/estado');
      setEstadoConector(res.data);
    } catch {
      setEstadoConector({
        conectado: false,
        estado: 'error',
        detalle: 'No se pudo consultar el estado del conector.',
      });
    }
  }, []);

  const cargarNotificaciones = useCallback(async () => {
    setCargandoNotif(true);
    try {
      const res = await api.get('/agente/notificaciones?limite=150');
      setNotificaciones(res.data || []);
    } catch (err) {
      console.error('Error al listar notificaciones:', err);
    } finally {
      setCargandoNotif(false);
    }
  }, []);

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (!activo) return;
      cargarConfiguracion();
      cargarEstadoWhatsApp();
      cargarNotificaciones();
    });
    return () => {
      activo = false;
    };
  }, [cargarConfiguracion, cargarEstadoWhatsApp, cargarNotificaciones]);

  const cambiarTab = (tabId) => {
    setTabActiva(tabId);
    if (tabId === 'notificaciones') {
      cargarNotificaciones();
    } else if (tabId === 'configuracion') {
      cargarConfiguracion();
      cargarEstadoWhatsApp();
    }
  };

  const verificarEstado = async () => {
    setVerificandoEstado(true);
    try {
      const res = await api.get('/agente/whatsapp/estado');
      setEstadoConector(res.data);
      mostrarToast('info', res.data?.detalle || 'Estado de WhatsApp actualizado.');
    } catch {
      setEstadoConector({
        conectado: false,
        estado: 'error',
        detalle: 'No se pudo consultar el estado del conector.',
      });
      mostrarToast('error', 'No se pudo contactar al servidor de WhatsApp.');
    } finally {
      setVerificandoEstado(false);
    }
  };

  // Envía los avisos pendientes que siguen en cola.
  const despacharPendientes = async () => {
    if (despachandoCola) return;
    setDespachandoCola(true);
    try {
      const res = await api.post('/agente/notificaciones/despachar');
      const d = res.data;
      mostrarToast(
        d.enviadas > 0 ? 'success' : 'warning',
        `Cola procesada: ${d.enviadas} enviadas, ${d.fallidas} fallidas.`
      );
      cargarNotificaciones();
    } catch (err) {
      mostrarToast('error', err.response?.data?.detail || 'Error al despachar notificaciones.');
    } finally {
      setDespachandoCola(false);
    }
  };

  // Registra y envía un aviso manual a un cliente.
  const enviarNotificacionManual = async (e) => {
    e.preventDefault();
    if (enviandoManual) return;
    if (!formEnvioManual.cliente_id) {
      mostrarToast('error', 'Selecciona un cliente.');
      return;
    }
    setEnviandoManual(true);
    try {
      const res = await api.post('/agente/notificaciones/enviar', {
        cliente_id: parseInt(formEnvioManual.cliente_id, 10),
        tipo: formEnvioManual.tipo,
        mensaje: formEnvioManual.mensaje.trim() || null,
      });
      const est = res.data.estado;
      mostrarToast(
        est === 'enviada' ? 'success' : 'warning',
        `Notificación #${res.data.id} registrada (${est}).`
      );
      setModalEnviarAbierto(false);
      setFormEnvioManual({ cliente_id: '', tipo: 'recordatorio_3d', mensaje: '' });
      cargarNotificaciones();
    } catch (err) {
      mostrarToast('error', err.response?.data?.detail || 'No se pudo enviar la notificación.');
    } finally {
      setEnviandoManual(false);
    }
  };

  // Guarda los ajustes de WhatsApp y las claves de Gemini.
  const guardarConfig = async (e) => {
    e.preventDefault();
    if (guardandoConfig) return;
    setGuardandoConfig(true);
    try {
      const keysValidas = geminiKeys.map((k) => k.trim()).filter(Boolean);
      const datosAEnviar = { ...config };
      if (keysValidas.length > 0) {
        datosAEnviar.gemini_api_key = keysValidas.join('\n');
      }
      const res = await api.put('/agente/configuracion', datosAEnviar);
      setConfig((prev) => ({
        ...prev,
        ...res.data.configuracion,
        evolution_api_key: '',
        gemini_api_key: '',
      }));
      mostrarToast('success', 'Configuración guardada correctamente.');
      cargarEstadoWhatsApp();
    } catch (err) {
      mostrarToast('error', err.response?.data?.detail || 'Error al guardar la configuración.');
    } finally {
      setGuardandoConfig(false);
    }
  };

  // Solicita el código QR para vincular WhatsApp en Evolution.
  const obtenerQrEvolution = async (forzar = false) => {
    if (generandoQr) return;
    setGenerandoQr(true);
    setQrData(null);
    try {
      const res = await api.post('/agente/whatsapp/qr', null, {
        params: { forzar: Boolean(forzar) },
      });
      setQrData(res.data);
      if (!res.data.ok) {
        mostrarToast('warning', res.data.mensaje);
      }
      cargarEstadoWhatsApp();
    } catch (err) {
      mostrarToast('error', err.response?.data?.detail || 'No se pudo contactar a Evolution API.');
    } finally {
      setGenerandoQr(false);
    }
  };

  const notificacionesFiltradas = notificaciones.filter((n) => {
    if (filtroEstadoNotif !== 'todas' && n.estado !== filtroEstadoNotif) return false;
    if (!buscarNotif.trim()) return true;
    const q = buscarNotif.toLowerCase();
    return (
      (n.cliente_nombre || '').toLowerCase().includes(q) ||
      (n.cliente_telefono || '').toLowerCase().includes(q) ||
      (n.mensaje || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-5">
      {toast && (
        <ToastNotification
          type={toast.type}
          message={toast.message}
          onClose={() => setToast(null)}
        />
      )}

      <PageHeader icon={MessageSquare} title="WhatsApp y Avisos" />

      <PageTabs
        tabs={[
          { id: 'notificaciones', label: 'Notificaciones WhatsApp', icon: MessageSquare },
          { id: 'configuracion', label: 'Conexión y WhatsApp', icon: Settings },
        ]}
        activeTab={tabActiva}
        onTabChange={cambiarTab}
      />

      {tabActiva === 'notificaciones' && (
        <TabNotificacionesWhatsApp
          notificacionesFiltradas={notificacionesFiltradas}
          cargandoNotif={cargandoNotif}
          buscarNotif={buscarNotif}
          onBuscarChange={setBuscarNotif}
          filtroEstadoNotif={filtroEstadoNotif}
          onFiltroEstadoChange={setFiltroEstadoNotif}
          despachandoCola={despachandoCola}
          onDespacharPendientes={despacharPendientes}
          modalEnviarAbierto={modalEnviarAbierto}
          onAbrirModalEnviar={() => setModalEnviarAbierto(true)}
          onCerrarModalEnviar={() => setModalEnviarAbierto(false)}
          formEnvioManual={formEnvioManual}
          setFormEnvioManual={setFormEnvioManual}
          enviandoManual={enviandoManual}
          onEnviarManual={enviarNotificacionManual}
        />
      )}

      {tabActiva === 'configuracion' && (
        <TabConfigWhatsApp
          config={config}
          setConfig={setConfig}
          estadoConector={estadoConector}
          verificandoEstado={verificandoEstado}
          onVerificarEstado={verificarEstado}
          guardandoConfig={guardandoConfig}
          onGuardarConfig={guardarConfig}
          mostrarApiKey={mostrarApiKey}
          onToggleMostrarApiKey={() => setMostrarApiKey((v) => !v)}
          geminiKeys={geminiKeys}
          setGeminiKeys={setGeminiKeys}
          mostrarGeminiKeys={mostrarGeminiKeys}
          setMostrarGeminiKeys={setMostrarGeminiKeys}
          modalQrAbierto={modalQrAbierto}
          onAbrirModalQr={() => {
            setModalQrAbierto(true);
            obtenerQrEvolution();
          }}
          onCerrarModalQr={() => {
            setModalQrAbierto(false);
            cargarEstadoWhatsApp();
          }}
          qrData={qrData}
          generandoQr={generandoQr}
          onObtenerQr={obtenerQrEvolution}
        />
      )}
    </div>
  );
}
