// Modal para registrar o editar antenas principales, GPS y credenciales.
import React, { useState } from 'react';
import api from '../../services/api';
import {
  Radio,
  Eye,
  EyeOff,
  Loader2,
  MapPin,
  Compass,
  Copy,
} from 'lucide-react';
import { Modal, AlertBanner } from '../ui';
import {
  obtenerUbicacionNavegador,
  manejarCambioCoordenada,
  pegarCoordenadasDesdePortapapeles,
} from '../../utils/gps';

// Formulario modal para crear o editar una antena principal con sus datos de red y GPS.
export default function ModalAntena({ antena, routers = [], onClose, onGuardado }) {
  const [form, setForm] = useState({
    nombre: antena?.nombre || '',
    tipo_antena: antena?.tipo_antena || 'repetidor',
    usuario: antena?.usuario ?? (antena ? '' : 'ubnt'),
    password: antena?.password || '',
    ip_antena: antena?.ip_antena || '',
    mac: antena?.mac || '',
    ssid: antena?.ssid || '',
    canal: antena?.canal ?? (antena ? '' : '20 MHz'),
    frecuencia: antena?.frecuencia ?? (antena ? '' : '5800 MHz'),
    clave_precompartida: antena?.clave_precompartida || '',
    pais: antena?.pais || 'México',
    router_id: antena ? (antena.router_id ? String(antena.router_id) : '') : (routers[0] ? String(routers[0].id) : ''),
    ubicacion: antena?.ubicacion || '',
    latitud: antena?.latitud ?? '',
    longitud: antena?.longitud ?? '',
    descripcion: antena?.descripcion || '',
    activo: antena?.activo ?? true,
  });

  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');
  const [verPassword, setVerPassword] = useState(false);
  const [verClavePre, setVerClavePre] = useState(false);
  const [obteniendoGps, setObteniendoGps] = useState(false);
  const [gpsMensaje, setGpsMensaje] = useState('');

  const obtenerUbicacionGps = () =>
    obtenerUbicacionNavegador({
      setObteniendoGps,
      setGpsMensaje,
      onCoordenadas: (latitud, longitud) => setForm((prev) => ({ ...prev, latitud, longitud })),
    });

  const coordenadasChange = (campo, valor) =>
    manejarCambioCoordenada(campo, valor, setForm, setGpsMensaje);

  const pegarCoordenadasPortapapeles = () =>
    pegarCoordenadasDesdePortapapeles(setForm, setGpsMensaje);

  // Valida los campos obligatorios y guarda o actualiza la antena en el servidor.
  const enviarForm = async (e) => {
    e.preventDefault();
    if (!form.nombre.trim()) {
      setError('El nombre de la antena es obligatorio.');
      return;
    }

    setGuardando(true);
    setError('');

    try {
      const latNum = form.latitud !== '' && form.latitud !== null ? parseFloat(form.latitud) : null;
      const lonNum = form.longitud !== '' && form.longitud !== null ? parseFloat(form.longitud) : null;

      const payload = {
        nombre: form.nombre.trim(),
        tipo_antena: form.tipo_antena,
        usuario: form.usuario.trim() || null,
        password: form.password || null,
        ip_antena: form.ip_antena.trim() || null,
        mac: form.mac.trim() || null,
        ssid: form.ssid.trim() || null,
        canal: form.canal.trim() || null,
        frecuencia: form.frecuencia.trim() || null,
        clave_precompartida: form.clave_precompartida.trim() || null,
        pais: form.pais.trim() || 'México',
        router_id: form.router_id ? parseInt(form.router_id, 10) : null,
        ubicacion: form.ubicacion.trim() || null,
        latitud: !Number.isNaN(latNum) ? latNum : null,
        longitud: !Number.isNaN(lonNum) ? lonNum : null,
        descripcion: form.descripcion.trim() || null,
        activo: Boolean(form.activo),
      };

      if (antena) {
        await api.put(`/sectores/${antena.id}`, payload);
      } else {
        await api.post('/sectores', payload);
      }
      onGuardado();
    } catch (err) {
      setError(err.response?.data?.detail || 'Error al guardar la antena principal.');
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={antena ? `Editar Antena: ${antena.nombre}` : 'Registrar Antena Principal'}
      size="lg"
      icon={Radio}
      footer={
        <div className="flex items-center justify-end gap-2.5 w-full">
          <button
            type="button"
            onClick={onClose}
            disabled={guardando}
            className="btn btn-ghost text-xs"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={enviarForm}
            disabled={guardando}
            className="btn btn-primary text-xs min-w-[140px]"
          >
            {guardando ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Guardando...</span>
              </>
            ) : (
              <span>{antena ? 'Guardar Cambios' : 'Registrar Antena'}</span>
            )}
          </button>
        </div>
      }
    >
      {error && (
        <div className="mb-4">
          <AlertBanner type="error" message={error} />
        </div>
      )}

      <form onSubmit={enviarForm} className="space-y-4 text-xs">
        <div className="p-4 bg-ink-50/60 rounded-xl border border-ink-200/70 space-y-3.5">
          <div className="flex items-center justify-between pb-2 border-b border-ink-200/60">
            <h4 className="font-bold text-ink-900 text-xs tracking-tight">
              Identificación y Tipo de Antena
            </h4>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
            <div className="sm:col-span-2">
              <label className="label">
                Nombre de la Antena <span className="text-red-500">*</span>
              </label>
              <input
                className="input font-medium"
                placeholder="Ej. AP Torre Norte 5GHz / PtP Enlace Matriz"
                value={form.nombre}
                onChange={(e) => setForm({ ...form, nombre: e.target.value })}
                required
              />
            </div>

            <div>
              <label className="label">
                Tipo de Antena <span className="text-red-500">*</span>
              </label>
              <select
                className="input font-medium"
                value={form.tipo_antena}
                onChange={(e) => setForm({ ...form, tipo_antena: e.target.value })}
              >
                <option value="repetidor">Repetidor (AP Multipunto)</option>
                <option value="ptp">PtP (Punto a Punto)</option>
              </select>
            </div>

            <div>
              <label className="label">Router MikroTik Vinculado</label>
              <select
                className="input font-medium"
                value={form.router_id}
                onChange={(e) => setForm({ ...form, router_id: e.target.value })}
              >
                <option value="">Sin router asignado</option>
                {routers.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.nombre} ({r.host})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="label">País de Configuración</label>
              <input
                className="input"
                placeholder="Ej. México"
                value={form.pais}
                onChange={(e) => setForm({ ...form, pais: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Ubicación / Torre</label>
              <input
                className="input"
                placeholder="Ej. Torre Central Cerro"
                value={form.ubicacion}
                onChange={(e) => setForm({ ...form, ubicacion: e.target.value })}
              />
            </div>
          </div>
        </div>

        <div className="p-4 bg-ink-50/60 rounded-xl border border-ink-200/70 space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-2 border-b border-ink-200/60 gap-2">
            <div className="flex items-center gap-1.5 font-bold text-ink-900">
              <MapPin className="w-3.5 h-3.5 text-ink-500" />
              <span>Geolocalización GPS</span>
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={obtenerUbicacionGps}
                disabled={obteniendoGps}
                className="btn btn-secondary py-1 px-2 text-[11px] inline-flex items-center gap-1 cursor-pointer"
                title="Usa el GPS del navegador del dispositivo"
              >
                <Compass className={`w-3.5 h-3.5 text-brand-600 ${obteniendoGps ? 'animate-spin' : ''}`} />
                <span>{obteniendoGps ? 'Buscando...' : 'GPS Actual'}</span>
              </button>

              <button
                type="button"
                onClick={pegarCoordenadasPortapapeles}
                className="btn btn-ghost py-1 px-2 text-[11px] inline-flex items-center gap-1 border border-ink-200 bg-white cursor-pointer"
                title="Pega coordenadas copiadas de Google Maps"
              >
                <Copy className="w-3.5 h-3.5 text-brand-600" />
                <span>Pegar Google Maps</span>
              </button>
            </div>
          </div>

          {gpsMensaje && (
            <div className="p-2 bg-brand-50 border border-brand-200 rounded-lg text-[11px] text-brand-800 font-medium flex items-center gap-2">
              <MapPin className="w-3.5 h-3.5 text-brand-600 shrink-0" />
              <span>{gpsMensaje}</span>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Latitud Satelital</label>
              <input
                type="text"
                placeholder="17.6978000"
                value={form.latitud}
                onChange={(e) => coordenadasChange('latitud', e.target.value)}
                className="input font-mono text-xs bg-white"
              />
            </div>
            <div>
              <label className="label">Longitud Satelital</label>
              <input
                type="text"
                placeholder="-97.4691000"
                value={form.longitud}
                onChange={(e) => coordenadasChange('longitud', e.target.value)}
                className="input font-mono text-xs bg-white"
              />
            </div>
          </div>
        </div>

        <div className="p-4 bg-ink-50/60 rounded-xl border border-ink-200/70 space-y-3.5">
          <div className="flex items-center justify-between pb-2 border-b border-ink-200/60">
            <h4 className="font-bold text-ink-900 text-xs tracking-tight">
              Parámetros Inalámbricos (RF y Seguridad)
            </h4>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <div>
              <label className="label">SSID (Nombre de Red)</label>
              <input
                className="input"
                placeholder="Ej. TSEE_SECTOR_NORTE_5G"
                value={form.ssid}
                onChange={(e) => setForm({ ...form, ssid: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Frecuencia</label>
              <input
                className="input"
                placeholder="Ej. 5180 MHz / 5.8 GHz"
                value={form.frecuencia}
                onChange={(e) => setForm({ ...form, frecuencia: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Canal / Ancho de Canal</label>
              <input
                className="input"
                placeholder="Ej. 20 MHz / 40 MHz / Canal 36"
                value={form.canal}
                onChange={(e) => setForm({ ...form, canal: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Clave Precompartida (PSK)</label>
              <div className="relative">
                <input
                  type={verClavePre ? 'text' : 'password'}
                  className="input pr-8"
                  placeholder="Contraseña de la red inalámbrica"
                  value={form.clave_precompartida}
                  onChange={(e) => setForm({ ...form, clave_precompartida: e.target.value })}
                />
                <button
                  type="button"
                  tabIndex={-1}
                  onClick={() => setVerClavePre(!verClavePre)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-600"
                >
                  {verClavePre ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div className="p-4 bg-ink-50/60 rounded-xl border border-ink-200/70 space-y-3.5">
          <div className="flex items-center justify-between pb-2 border-b border-ink-200/60">
            <h4 className="font-bold text-ink-900 text-xs tracking-tight">
              Conectividad IP y Acceso al Equipo
            </h4>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <div>
              <label className="label">Dirección IP de Gestión</label>
              <input
                className="input font-mono"
                placeholder="Ej. 192.168.1.20"
                value={form.ip_antena}
                onChange={(e) => setForm({ ...form, ip_antena: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Dirección MAC</label>
              <input
                className="input font-mono"
                placeholder="Ej. DC:9F:DB:12:34:56"
                value={form.mac}
                onChange={(e) => setForm({ ...form, mac: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Usuario de Acceso</label>
              <input
                className="input"
                placeholder="Ej. ubnt / admin"
                value={form.usuario}
                onChange={(e) => setForm({ ...form, usuario: e.target.value })}
              />
            </div>

            <div>
              <label className="label">Contraseña de Acceso</label>
              <div className="relative">
                <input
                  type={verPassword ? 'text' : 'password'}
                  className="input pr-8"
                  placeholder="Contraseña de gestión web/SSH"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                />
                <button
                  type="button"
                  tabIndex={-1}
                  onClick={() => setVerPassword(!verPassword)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-600"
                >
                  {verPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between p-3 bg-ink-50/40 rounded-xl border border-ink-200/50">
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={form.activo}
              onChange={(e) => setForm({ ...form, activo: e.target.checked })}
              className="rounded border-ink-300 text-brand-600 focus:ring-brand-500"
            />
            <span className="font-medium text-ink-800">Antena en operación activa</span>
          </label>
        </div>
      </form>
    </Modal>
  );
}
