// Edición de datos personales y cambio de contraseña del usuario conectado.
import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import api, { setSessionToken } from '../services/api';
import {
  User,
  Mail,
  Lock,
  Calendar,
  Clock,
  KeyRound,
  Shield,
  Edit2,
  Eye,
  EyeOff,
} from 'lucide-react';
import { PageHeader, Modal, ToastNotification } from '../components/ui';

// Muestra la ficha del usuario actual con modales para editar datos y contraseña.
export default function Perfil() {
  const { user, setUser } = useAuth();

  const [modalEditarAbierto, setModalEditarAbierto] = useState(false);
  const [nombre, setNombre] = useState('');
  const [apellido, setApellido] = useState('');
  const [correo, setCorreo] = useState('');
  const [guardandoPerfil, setGuardandoPerfil] = useState(false);

  const [modalPasswordAbierto, setModalPasswordAbierto] = useState(false);
  const [passwordActual, setPasswordActual] = useState('');
  const [passwordNueva, setPasswordNueva] = useState('');
  const [passwordConfirm, setPasswordConfirm] = useState('');
  const [showActual, setShowActual] = useState(false);
  const [showNueva, setShowNueva] = useState(false);
  const [guardandoPassword, setGuardandoPassword] = useState(false);

  const [alerta, setAlerta] = useState(null);

  const abrirModalEditar = () => {
    if (user) {
      setNombre(user.nombre || '');
      setApellido(user.apellido || '');
      setCorreo(user.correo || '');
    }
    setModalEditarAbierto(true);
  };

  const abrirModalPassword = () => {
    setPasswordActual('');
    setPasswordNueva('');
    setPasswordConfirm('');
    setShowActual(false);
    setShowNueva(false);
    setModalPasswordAbierto(true);
  };

  // Valida y guarda los cambios de nombre, apellido y correo.
  const guardarPerfil = async (e) => {
    e.preventDefault();

    if (!nombre.trim() || !apellido.trim() || !correo.trim()) {
      setAlerta({
        type: 'warning',
        title: 'Campos incompletos',
        text: 'Por favor completa todos los campos requeridos.',
      });
      return;
    }

    try {
      setGuardandoPerfil(true);
      const res = await api.put('/auth/me', {
        nombre: nombre.trim(),
        apellido: apellido.trim(),
        correo: correo.trim(),
      });
      setUser(res.data);
      setModalEditarAbierto(false);
      setAlerta({
        type: 'success',
        title: 'Perfil actualizado',
        text: 'Tus datos personales fueron actualizados correctamente.',
      });
    } catch (err) {
      const detalle = err.response?.data?.detail || 'No se pudo actualizar el perfil.';
      setAlerta({
        type: 'error',
        title: 'Error al actualizar',
        text: detalle,
      });
    } finally {
      setGuardandoPerfil(false);
    }
  };

  // Valida la nueva contraseña y la actualiza en el servidor.
  const cambiarPassword = async (e) => {
    e.preventDefault();

    if (!passwordActual) {
      setAlerta({
        type: 'warning',
        title: 'Contraseña requerida',
        text: 'Ingresa tu contraseña actual.',
      });
      return;
    }
    if (passwordNueva.length < 6) {
      setAlerta({
        type: 'warning',
        title: 'Longitud insuficiente',
        text: 'La nueva contraseña debe tener al menos 6 caracteres.',
      });
      return;
    }
    if (passwordNueva !== passwordConfirm) {
      setAlerta({
        type: 'warning',
        title: 'No coinciden',
        text: 'La nueva contraseña y su confirmación no coinciden.',
      });
      return;
    }

    try {
      setGuardandoPassword(true);
      const res = await api.put('/auth/me/password', {
        contrasena_actual: passwordActual,
        nueva_contrasena: passwordNueva,
      });
      if (res.data?.access_token) {
        setSessionToken(res.data.access_token);
      }
      setModalPasswordAbierto(false);
      setAlerta({
        type: 'success',
        title: 'Contraseña actualizada',
        text: res.data?.mensaje || 'Tu contraseña ha sido actualizada.',
      });
      setPasswordActual('');
      setPasswordNueva('');
      setPasswordConfirm('');
    } catch (err) {
      const detalle = err.response?.data?.detail || 'No se pudo cambiar la contraseña.';
      setAlerta({
        type: 'error',
        title: 'Error de cambio de contraseña',
        text: detalle,
      });
    } finally {
      setGuardandoPassword(false);
    }
  };

  const iniciales = (user?.nombre?.[0] || user?.nombre_usuario?.[0] || 'U').toUpperCase();
  const rolNombre =
    user?.nombre_rol ||
    (user?.rol_id === 1
      ? 'Administrador'
      : user?.rol_id === 2
      ? 'Técnico'
      : user?.rol_id === 3
      ? 'Cobranza y Ventas'
      : 'Personal');

  const fechaCreado = user?.creado_en
    ? new Date(user.creado_en).toLocaleDateString('es-MX', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
      })
    : '—';

  const fechaUltimoAcceso = user?.ultimo_acceso_en
    ? new Date(user.ultimo_acceso_en).toLocaleString('es-MX', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : 'Sesión activa';

  return (
    <div className="space-y-6">
      <PageHeader title="Mi perfil" icon={User} />

          <div className="card p-6">
            <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-4">
                <div className="grid h-16 w-16 place-items-center rounded-xl bg-side-900 text-xl font-bold text-white shadow-xs">
                  {iniciales}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-lg font-semibold text-ink-900">
                      {user?.nombre ? `${user.nombre} ${user.apellido || ''}`.trim() : user?.nombre_usuario}
                    </h2>
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-ink-600">
                      <Shield className="h-3.5 w-3.5 text-ink-400" />
                      {rolNombre}
                    </span>
                  </div>
                  <p className="text-xs text-ink-500 font-mono">@{user?.nombre_usuario}</p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 border-t border-ink-100 pt-4 sm:border-t-0 sm:pt-0 sm:flex sm:items-center sm:gap-6 text-xs text-ink-500">
                <div>
                  <p className="flex items-center gap-1.5 font-medium text-ink-600">
                    <Calendar className="h-3.5 w-3.5 text-ink-400" />
                    Fecha de alta
                  </p>
                  <p className="mt-0.5 tabular">{fechaCreado}</p>
                </div>
                <div>
                  <p className="flex items-center gap-1.5 font-medium text-ink-600">
                    <Clock className="h-3.5 w-3.5 text-ink-400" />
                    Último acceso
                  </p>
                  <p className="mt-0.5 tabular">{fechaUltimoAcceso}</p>
                </div>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="card p-6 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between border-b border-ink-100 pb-3">
                  <h3 className="text-sm font-semibold text-ink-900">Datos personales</h3>
                  <button
                    type="button"
                    onClick={abrirModalEditar}
                    className="btn btn-secondary text-xs"
                  >
                    <Edit2 className="h-3.5 w-3.5" />
                    <span>Editar datos</span>
                  </button>
                </div>

                <div className="mt-5 space-y-4 text-xs">
                  <div>
                    <span className="text-[11px] font-medium text-ink-500 uppercase tracking-wide">
                      Nombre de usuario
                    </span>
                    <p className="mt-1 font-mono font-medium text-ink-900">
                      @{user?.nombre_usuario}
                    </p>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <span className="text-[11px] font-medium text-ink-500 uppercase tracking-wide">
                        Nombre
                      </span>
                      <p className="mt-1 font-medium text-ink-900">{user?.nombre || '—'}</p>
                    </div>

                    <div>
                      <span className="text-[11px] font-medium text-ink-500 uppercase tracking-wide">
                        Apellido
                      </span>
                      <p className="mt-1 font-medium text-ink-900">{user?.apellido || '—'}</p>
                    </div>
                  </div>

                  <div>
                    <span className="text-[11px] font-medium text-ink-500 uppercase tracking-wide">
                      Correo electrónico
                    </span>
                    <p className="mt-1 font-medium text-ink-900">{user?.correo || '—'}</p>
                  </div>
                </div>
              </div>
            </div>

            <div className="card p-6 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between border-b border-ink-100 pb-3">
                  <h3 className="text-sm font-semibold text-ink-900">Seguridad</h3>
                  <button
                    type="button"
                    onClick={abrirModalPassword}
                    className="btn btn-secondary text-xs"
                  >
                    <KeyRound className="h-3.5 w-3.5" />
                    <span>Cambiar contraseña</span>
                  </button>
                </div>

                <div className="mt-5 space-y-4 text-xs">
                  <div>
                    <span className="text-[11px] font-medium text-ink-500 uppercase tracking-wide">
                      Contraseña de acceso
                    </span>
                    <div className="mt-1 flex items-center gap-2 text-ink-700">
                      <span className="font-mono text-sm tracking-widest text-ink-400">••••••••••••</span>
                    </div>
                  </div>

                  <div>
                    <span className="text-[11px] font-medium text-ink-500 uppercase tracking-wide">
                      Rol de usuario
                    </span>
                    <p className="mt-1 font-medium text-ink-900">{rolNombre}</p>
                  </div>
                </div>
              </div>
            </div>
          </div>

      <Modal
        open={modalEditarAbierto}
        onClose={() => setModalEditarAbierto(false)}
        title="Editar datos personales"
        size="md"
        icon={Edit2}
        footer={
          <div className="flex items-center justify-end gap-2.5 w-full">
            <button
              type="button"
              onClick={() => setModalEditarAbierto(false)}
              className="btn btn-secondary text-xs"
            >
              Cancelar
            </button>
            <button
              type="submit"
              form="form-editar-perfil"
              disabled={guardandoPerfil}
              className="btn btn-primary text-xs"
            >
              {guardandoPerfil ? 'Guardando...' : 'Guardar cambios'}
            </button>
          </div>
        }
      >
        <form id="form-editar-perfil" onSubmit={guardarPerfil} className="space-y-4 text-xs">
          <div>
            <label className="label">Nombre de usuario</label>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                <User className="h-4 w-4" />
              </div>
              <input
                type="text"
                disabled
                value={user?.nombre_usuario || ''}
                className="input pl-9 bg-ink-50 font-mono text-ink-500 cursor-not-allowed"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="label">
                Nombre <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
                className="input"
              />
            </div>

            <div>
              <label className="label">
                Apellido <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={apellido}
                onChange={(e) => setApellido(e.target.value)}
                className="input"
              />
            </div>
          </div>

          <div>
            <label className="label">
              Correo electrónico <span className="text-red-500">*</span>
            </label>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                <Mail className="h-4 w-4" />
              </div>
              <input
                type="email"
                required
                value={correo}
                onChange={(e) => setCorreo(e.target.value)}
                className="input pl-9"
              />
            </div>
          </div>
        </form>
      </Modal>

      {/* MODAL: Cambiar contraseña */}
      <Modal
        open={modalPasswordAbierto}
        onClose={() => setModalPasswordAbierto(false)}
        title="Cambiar contraseña"
        size="md"
        icon={KeyRound}
        footer={
          <div className="flex items-center justify-end gap-2.5 w-full">
            <button
              type="button"
              onClick={() => setModalPasswordAbierto(false)}
              className="btn btn-secondary text-xs"
            >
              Cancelar
            </button>
            <button
              type="submit"
              form="form-cambiar-password"
              disabled={guardandoPassword}
              className="btn btn-primary text-xs"
            >
              {guardandoPassword ? 'Actualizando...' : 'Actualizar contraseña'}
            </button>
          </div>
        }
      >
        <form id="form-cambiar-password" onSubmit={cambiarPassword} className="space-y-4 text-xs">
          <div>
            <label className="label">
              Contraseña actual <span className="text-red-500">*</span>
            </label>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                <Lock className="h-4 w-4" />
              </div>
              <input
                type={showActual ? 'text' : 'password'}
                required
                value={passwordActual}
                onChange={(e) => setPasswordActual(e.target.value)}
                placeholder="Tu contraseña vigente"
                className="input pl-9 pr-10"
              />
              <button
                type="button"
                onClick={() => setShowActual(!showActual)}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-ink-400 hover:text-ink-600 cursor-pointer"
              >
                {showActual ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="label">
              Nueva contraseña <span className="text-red-500">*</span>
            </label>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                <KeyRound className="h-4 w-4" />
              </div>
              <input
                type={showNueva ? 'text' : 'password'}
                required
                minLength={6}
                value={passwordNueva}
                onChange={(e) => setPasswordNueva(e.target.value)}
                placeholder="Mínimo 6 caracteres"
                className="input pl-9 pr-10"
              />
              <button
                type="button"
                onClick={() => setShowNueva(!showNueva)}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-ink-400 hover:text-ink-600 cursor-pointer"
              >
                {showNueva ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="label">
              Confirmar nueva contraseña <span className="text-red-500">*</span>
            </label>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                <KeyRound className="h-4 w-4" />
              </div>
              <input
                type="password"
                required
                minLength={6}
                value={passwordConfirm}
                onChange={(e) => setPasswordConfirm(e.target.value)}
                placeholder="Repite la nueva contraseña"
                className="input pl-9"
              />
            </div>
          </div>
        </form>
      </Modal>

      {/* Notificación flotante no bloqueante */}
      {alerta && (
        <ToastNotification
          type={alerta.type}
          title={alerta.title}
          message={alerta.text}
          onClose={() => setAlerta(null)}
        />
      )}
    </div>
  );
}
