// Administración del personal del sistema y asignación de roles.
import React, { useState, useEffect, useMemo } from 'react';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';
import {
  Users,
  UserPlus,
  Search,
  Edit2,
  UserX,
  UserCheck,
  Lock,
  Mail,
  User,
  KeyRound,
  Trash2,
} from 'lucide-react';
import { PageHeader, Modal, ConfirmModal, AlertBanner, ToastNotification, FilterPills, SkeletonTableRows } from '../components/ui';

// Permite crear, editar, activar o eliminar cuentas de usuarios del sistema.
export default function Usuarios() {
  const { user: currentUser } = useAuth();

  const [usuarios, setUsuarios] = useState([]);
  const [roles, setRoles] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);

  const [busqueda, setBusqueda] = useState('');
  const [filtroRol, setFiltroRol] = useState('todos');
  const [filtroEstado, setFiltroEstado] = useState('todos');

  const [modalNuevoAbierto, setModalNuevoAbierto] = useState(false);
  const [modalEditarAbierto, setModalEditarAbierto] = useState(false);
  const [usuarioSeleccionado, setUsuarioSeleccionado] = useState(null);

  const [usuarioAToggle, setUsuarioAToggle] = useState(null);
  const [procesandoToggle, setProcesandoToggle] = useState(false);

  const [usuarioAEliminar, setUsuarioAEliminar] = useState(null);
  const [procesandoEliminar, setProcesandoEliminar] = useState(false);

  const [formNuevo, setFormNuevo] = useState({
    nombre_usuario: '',
    nombre: '',
    apellido: '',
    correo: '',
    rol_id: 2,
    contrasena: '',
    contrasena_confirm: '',
    activo: true,
  });
  const [guardandoNuevo, setGuardandoNuevo] = useState(false);
  const [errorNuevo, setErrorNuevo] = useState('');

  const [formEditar, setFormEditar] = useState({
    nombre: '',
    apellido: '',
    correo: '',
    rol_id: 2,
    activo: true,
    contrasena: '',
    contrasena_confirm: '',
  });
  const [guardandoEditar, setGuardandoEditar] = useState(false);
  const [errorEditar, setErrorEditar] = useState('');

  const [alerta, setAlerta] = useState(null);

  const cargarDatos = async () => {
    try {
      setCargando(true);
      setError(null);
      const [resUsuarios, resRoles] = await Promise.all([
        api.get('/usuarios'),
        api.get('/usuarios/roles'),
      ]);
      setUsuarios(resUsuarios.data || []);
      setRoles(resRoles.data || []);
    } catch (err) {
      setError(err.response?.data?.detail || 'No se pudieron cargar los usuarios del sistema.');
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarDatos();
    });
    return () => {
      activo = false;
    };
  }, []);

  const metricas = useMemo(() => {
    const total = usuarios.length;
    const admins = usuarios.filter((u) => u.rol_id === 1).length;
    const tecnicos = usuarios.filter((u) => u.rol_id === 2).length;
    const cobranza = usuarios.filter((u) => u.rol_id === 3).length;
    return { total, admins, tecnicos, cobranza };
  }, [usuarios]);

  const usuariosFiltrados = useMemo(() => {
    return usuarios.filter((u) => {
      const q = busqueda.toLowerCase().trim();
      if (q) {
        const enUser = u.nombre_usuario?.toLowerCase().includes(q);
        const enNombre = `${u.nombre} ${u.apellido}`.toLowerCase().includes(q);
        const enCorreo = u.correo?.toLowerCase().includes(q);
        if (!enUser && !enNombre && !enCorreo) return false;
      }
      if (filtroRol !== 'todos' && String(u.rol_id) !== String(filtroRol)) return false;
      if (filtroEstado === 'activos' && !u.activo) return false;
      if (filtroEstado === 'inactivos' && u.activo) return false;
      return true;
    });
  }, [usuarios, busqueda, filtroRol, filtroEstado]);

  // Valida los datos del formulario y registra una cuenta nueva.
  const crearUsuario = async (e) => {
    e.preventDefault();
    if (guardandoNuevo) return;
    setErrorNuevo('');

    if (
      !formNuevo.nombre_usuario.trim() ||
      !formNuevo.nombre.trim() ||
      !formNuevo.apellido.trim() ||
      !formNuevo.correo.trim() ||
      !formNuevo.contrasena ||
      !formNuevo.contrasena_confirm
    ) {
      setErrorNuevo('Completa todos los campos requeridos.');
      return;
    }

    if (formNuevo.contrasena.length < 6) {
      setErrorNuevo('La contraseña debe tener al menos 6 caracteres.');
      return;
    }

    if (formNuevo.contrasena !== formNuevo.contrasena_confirm) {
      setErrorNuevo('La contraseña inicial y su confirmación no coinciden.');
      return;
    }

    try {
      setGuardandoNuevo(true);
      const res = await api.post('/usuarios', {
        ...formNuevo,
        nombre_usuario: formNuevo.nombre_usuario.trim().toLowerCase(),
        nombre: formNuevo.nombre.trim(),
        apellido: formNuevo.apellido.trim(),
        correo: formNuevo.correo.trim().toLowerCase(),
        rol_id: Number(formNuevo.rol_id),
      });

      setUsuarios((prev) => [...prev, res.data]);
      setModalNuevoAbierto(false);
      setFormNuevo({
        nombre_usuario: '',
        nombre: '',
        apellido: '',
        correo: '',
        rol_id: 2,
        contrasena: '',
        contrasena_confirm: '',
        activo: true,
      });
      setAlerta({
        type: 'success',
        title: 'Usuario registrado',
        text: `El usuario '${res.data.nombre_usuario}' fue creado correctamente.`,
      });
    } catch (err) {
      setErrorNuevo(err.response?.data?.detail || 'No se pudo crear el usuario.');
    } finally {
      setGuardandoNuevo(false);
    }
  };

  const abrirEditar = (usuario) => {
    setUsuarioSeleccionado(usuario);
    setFormEditar({
      nombre: usuario.nombre || '',
      apellido: usuario.apellido || '',
      correo: usuario.correo || '',
      rol_id: usuario.rol_id || 2,
      activo: usuario.activo,
      contrasena: '',
      contrasena_confirm: '',
    });
    setErrorEditar('');
    setModalEditarAbierto(true);
  };

  // Guarda los cambios de perfil, rol o contraseña de un usuario.
  const guardarEdicion = async (e) => {
    e.preventDefault();
    if (!usuarioSeleccionado || guardandoEditar) return;
    setErrorEditar('');

    if (!formEditar.nombre.trim() || !formEditar.apellido.trim() || !formEditar.correo.trim()) {
      setErrorEditar('Nombre, apellido y correo son campos obligatorios.');
      return;
    }

    if (formEditar.contrasena) {
      if (formEditar.contrasena.length < 6) {
        setErrorEditar('La nueva contraseña debe contener al menos 6 caracteres.');
        return;
      }
      if (formEditar.contrasena !== formEditar.contrasena_confirm) {
        setErrorEditar('La nueva contraseña y su confirmación no coinciden.');
        return;
      }
    }

    const payload = {
      nombre: formEditar.nombre.trim(),
      apellido: formEditar.apellido.trim(),
      correo: formEditar.correo.trim().toLowerCase(),
      rol_id: Number(formEditar.rol_id),
      activo: formEditar.activo,
    };
    if (formEditar.contrasena.trim()) {
      payload.contrasena = formEditar.contrasena.trim();
    }

    try {
      setGuardandoEditar(true);
      const res = await api.put(`/usuarios/${usuarioSeleccionado.id}`, payload);
      setUsuarios((prev) => prev.map((u) => (u.id === usuarioSeleccionado.id ? res.data : u)));
      setModalEditarAbierto(false);
      setAlerta({
        type: 'success',
        title: 'Usuario actualizado',
        text: `Los datos de '${res.data.nombre_usuario}' fueron actualizados.`,
      });
    } catch (err) {
      setErrorEditar(err.response?.data?.detail || 'No se pudo actualizar el usuario.');
    } finally {
      setGuardandoEditar(false);
    }
  };

  // Activa o desactiva el acceso de la cuenta seleccionada.
  const confirmarToggleActivo = async () => {
    if (!usuarioAToggle || procesandoToggle) return;
    const nuevoEstado = !usuarioAToggle.activo;
    setProcesandoToggle(true);
    try {
      const res = await api.put(`/usuarios/${usuarioAToggle.id}`, { activo: nuevoEstado });
      setUsuarios((prev) => prev.map((u) => (u.id === usuarioAToggle.id ? res.data : u)));
      setAlerta({
        type: 'success',
        title: nuevoEstado ? 'Usuario activado' : 'Usuario desactivado',
        text: `El usuario '${usuarioAToggle.nombre_usuario}' ha sido ${
          nuevoEstado ? 'activado' : 'desactivado'
        }.`,
      });
    } catch (err) {
      setAlerta({
        type: 'error',
        title: 'Error de operación',
        text: err.response?.data?.detail || 'No se pudo cambiar el estado del usuario.',
      });
    } finally {
      setProcesandoToggle(false);
      setUsuarioAToggle(null);
    }
  };

  const alternarClick = (u) => {
    if (currentUser?.id === u.id) {
      setAlerta({
        type: 'warning',
        title: 'Acción no permitida',
        text: 'No puedes desactivar tu propia cuenta de usuario.',
      });
      return;
    }
    setUsuarioAToggle(u);
  };

  // Elimina definitivamente la cuenta seleccionada.
  const confirmarEliminarUsuario = async () => {
    if (!usuarioAEliminar || procesandoEliminar) return;
    setProcesandoEliminar(true);
    try {
      await api.delete(`/usuarios/${usuarioAEliminar.id}?permanente=true`);
      setUsuarios((prev) => prev.filter((u) => u.id !== usuarioAEliminar.id));
      setAlerta({
        type: 'success',
        title: 'Usuario eliminado',
        text: `La cuenta '${usuarioAEliminar.nombre_usuario}' fue eliminada del sistema.`,
      });
    } catch (err) {
      setAlerta({
        type: 'error',
        title: 'No se pudo eliminar',
        text: err.response?.data?.detail || 'Error al eliminar el usuario.',
      });
    } finally {
      setProcesandoEliminar(false);
      setUsuarioAEliminar(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Usuarios"
        icon={Users}
        actions={
          <button
            onClick={() => {
              setErrorNuevo('');
              setModalNuevoAbierto(true);
            }}
            className="btn btn-primary"
          >
            <UserPlus className="h-3.5 w-3.5" />
            <span>Nuevo usuario</span>
          </button>
        }
      />

      <div className="flex flex-col gap-3 rounded-xl border border-ink-200 bg-white p-3 shadow-xs lg:flex-row lg:items-center lg:justify-between">
        <div className="relative flex-1 lg:max-w-sm">
          <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
            <Search className="h-4 w-4" />
          </div>
          <input
            type="text"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por usuario, nombre o correo..."
            className="input py-1.5 pl-9 pr-3 text-xs"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <FilterPills
            value={String(filtroRol)}
            onChange={setFiltroRol}
            options={[
              { id: 'todos', label: `Todos (${metricas.total})` },
              { id: '1', label: `Admin (${metricas.admins})` },
              { id: '2', label: `Técnicos (${metricas.tecnicos})` },
              { id: '3', label: `Cobranza (${metricas.cobranza})` },
            ]}
          />

          <select
            value={filtroEstado}
            onChange={(e) => setFiltroEstado(e.target.value)}
            aria-label="Filtrar por estado"
            className="rounded-lg border border-ink-200 bg-white px-2.5 py-1.5 text-xs text-ink-700 focus:border-brand-500 focus:ring-1 focus:ring-brand-500 cursor-pointer"
          >
            <option value="todos">Todos los estados</option>
            <option value="activos">Solo activos</option>
            <option value="inactivos">Solo inactivos</option>
          </select>
        </div>
      </div>

      {/* Tabla de usuarios */}
      <div className="card overflow-hidden">
        {cargando ? (
          <div role="status" aria-label="Cargando usuarios del sistema" className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                <tr>
                  <th className="px-4 py-3">Usuario</th>
                  <th className="px-4 py-3">Correo</th>
                  <th className="px-4 py-3">Rol</th>
                  <th className="px-4 py-3">Estado</th>
                  <th className="px-4 py-3">Último acceso</th>
                  <th className="px-4 py-3 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                <SkeletonTableRows
                  rows={5}
                  columns={[
                    { type: 'avatar-user', tdClass: 'px-4 py-3' },
                    { type: 'text', width: 'w-44', tdClass: 'px-4 py-3' },
                    { type: 'text', width: 'w-24', tdClass: 'px-4 py-3' },
                    { type: 'badge', tdClass: 'px-4 py-3' },
                    { type: 'mono', tdClass: 'px-4 py-3' },
                    { type: 'actions-2', align: 'right', tdClass: 'px-4 py-3' },
                  ]}
                />
              </tbody>
            </table>
          </div>
        ) : error ? (
          <div className="p-8 text-center">
            <p className="text-xs font-medium text-red-600">{error}</p>
            <button
              onClick={cargarDatos}
              className="btn btn-secondary mt-3 text-xs"
            >
              Reintentar
            </button>
          </div>
        ) : usuariosFiltrados.length === 0 ? (
          <div className="p-8 text-center text-xs text-ink-500">
            No se encontraron usuarios que coincidan con la búsqueda.
          </div>
        ) : (
          <>
            {/* Vista móvil */}
            <div className="md:hidden divide-y divide-ink-100">
              {usuariosFiltrados.map((u) => {
                const iniciales = (u.nombre?.[0] || u.nombre_usuario?.[0] || 'U').toUpperCase();
                const esActual = currentUser?.id === u.id;
                const rolTexto =
                  u.nombre_rol || (u.rol_id === 1 ? 'Administrador' : u.rol_id === 2 ? 'Técnico' : 'Cobranza');
                const fechaAcceso = u.ultimo_acceso_en
                  ? new Date(u.ultimo_acceso_en).toLocaleString('es-MX', {
                      day: '2-digit',
                      month: 'short',
                      hour: '2-digit',
                      minute: '2-digit',
                    })
                  : 'Sin registro';

                return (
                  <div key={u.id} className="p-4 space-y-2.5 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-side-900 text-xs font-semibold text-white">
                          {iniciales}
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="font-semibold text-ink-900 truncate">
                              {u.nombre} {u.apellido}
                            </span>
                            {esActual && (
                              <span className="text-[11px] font-medium text-brand-600 shrink-0">(Tú)</span>
                            )}
                          </div>
                          <span className="text-[11px] text-ink-400 font-mono block truncate">
                            @{u.nombre_usuario} · {rolTexto}
                          </span>
                        </div>
                      </div>
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-700 shrink-0">
                        <span className={`h-1.5 w-1.5 rounded-full ${u.activo ? 'bg-emerald-500' : 'bg-ink-400'}`} />
                        {u.activo ? 'Activo' : 'Inactivo'}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-500">
                      <span className="truncate">{u.correo}</span>
                      <span className="tabular shrink-0">{fechaAcceso}</span>
                    </div>

                    <div className="flex items-center justify-end gap-1.5 pt-2 border-t border-ink-100">
                      <button
                        type="button"
                        onClick={() => abrirEditar(u)}
                        className="inline-flex items-center gap-1 rounded-lg border border-ink-200 px-2.5 py-1 text-[11px] font-medium text-ink-700 hover:bg-ink-50 cursor-pointer"
                      >
                        <Edit2 className="h-3 w-3" />
                        <span>Editar</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => alternarClick(u)}
                        disabled={esActual}
                        className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium ${
                          esActual
                            ? 'opacity-30 cursor-not-allowed border-ink-200 text-ink-400'
                            : u.activo
                            ? 'border-ink-200 text-ink-700 hover:bg-red-50 hover:text-red-700 cursor-pointer'
                            : 'border-emerald-200 text-emerald-700 hover:bg-emerald-50 cursor-pointer'
                        }`}
                      >
                        {u.activo ? <UserX className="h-3 w-3" /> : <UserCheck className="h-3 w-3" />}
                        <span>{u.activo ? 'Desactivar' : 'Activar'}</span>
                      </button>
                      {u.nombre_usuario?.toLowerCase() !== 'admin' && (
                        <button
                          type="button"
                          onClick={() => !esActual && setUsuarioAEliminar(u)}
                          disabled={esActual}
                          className="p-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 disabled:opacity-30 cursor-pointer"
                          title="Eliminar usuario"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Vista escritorio */}
            <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                <tr>
                  <th className="px-4 py-3">Usuario</th>
                  <th className="px-4 py-3">Correo</th>
                  <th className="px-4 py-3">Rol</th>
                  <th className="px-4 py-3">Estado</th>
                  <th className="px-4 py-3">Último acceso</th>
                  <th className="px-4 py-3 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {usuariosFiltrados.map((u) => {
                  const iniciales = (u.nombre?.[0] || u.nombre_usuario?.[0] || 'U').toUpperCase();
                  const esActual = currentUser?.id === u.id;
                  const fechaAcceso = u.ultimo_acceso_en
                    ? new Date(u.ultimo_acceso_en).toLocaleString('es-MX', {
                        day: '2-digit',
                        month: 'short',
                        year: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      })
                    : 'Sin registro';

                  return (
                    <tr key={u.id} className="hover:bg-ink-50/70 transition-colors">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-side-900 text-xs font-semibold text-white">
                            {iniciales}
                          </div>
                          <div>
                            <div className="flex items-center gap-1.5">
                              <span className="font-semibold text-ink-900">
                                {u.nombre} {u.apellido}
                              </span>
                              {esActual && (
                                <span className="text-[11px] font-medium text-brand-600">
                                  (Tú)
                                </span>
                              )}
                            </div>
                            <span className="text-[11px] text-ink-400 font-mono">
                              @{u.nombre_usuario}
                            </span>
                          </div>
                        </div>
                      </td>

                      <td className="px-4 py-3 text-ink-600">{u.correo}</td>

                      <td className="px-4 py-3 text-ink-700">
                        {u.nombre_rol || (u.rol_id === 1 ? 'Administrador' : u.rol_id === 2 ? 'Técnico' : 'Cobranza')}
                      </td>

                      <td className="px-4 py-3">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-700">
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              u.activo ? 'bg-emerald-500' : 'bg-ink-400'
                            }`}
                          />
                          {u.activo ? 'Activo' : 'Inactivo'}
                        </span>
                      </td>

                      <td className="px-4 py-3 text-ink-500 tabular">
                        {fechaAcceso}
                      </td>

                      <td className="px-4 py-3 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            onClick={() => abrirEditar(u)}
                            title="Editar usuario"
                            className="rounded-lg p-1.5 text-ink-500 hover:bg-ink-100 hover:text-ink-900 cursor-pointer transition-colors"
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </button>

                          <button
                            onClick={() => alternarClick(u)}
                            disabled={esActual}
                            title={
                              esActual
                                ? 'No puedes desactivar tu propia cuenta'
                                : u.activo
                                ? 'Desactivar usuario'
                                : 'Activar usuario'
                            }
                            className={`rounded-lg p-1.5 transition-colors ${
                              esActual
                                ? 'opacity-25 cursor-not-allowed text-ink-300'
                                : u.activo
                                ? 'text-ink-500 hover:bg-red-50 hover:text-red-700 cursor-pointer'
                                : 'text-emerald-600 hover:bg-emerald-50 cursor-pointer'
                            }`}
                          >
                            {u.activo ? (
                              <UserX className="h-3.5 w-3.5" />
                            ) : (
                              <UserCheck className="h-3.5 w-3.5" />
                            )}
                          </button>

                          {u.nombre_usuario?.toLowerCase() !== 'admin' && (
                            <button
                              onClick={() => !esActual && setUsuarioAEliminar(u)}
                              disabled={esActual}
                              title={esActual ? 'No puedes eliminar tu propia cuenta' : 'Eliminar usuario'}
                              className={`rounded-lg p-1.5 transition-colors ${
                                esActual
                                  ? 'opacity-25 cursor-not-allowed text-ink-300'
                                  : 'text-ink-500 hover:bg-red-50 hover:text-red-700 cursor-pointer'
                              }`}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </>
        )}
      </div>

      {/* MODAL: Nuevo Usuario */}
      <Modal
        open={modalNuevoAbierto}
        onClose={() => setModalNuevoAbierto(false)}
        title="Nuevo usuario"
        size="md"
        icon={UserPlus}
        footer={
          <div className="flex items-center justify-end gap-2.5 w-full">
            <button
              type="button"
              onClick={() => setModalNuevoAbierto(false)}
              className="btn btn-secondary text-xs"
            >
              Cancelar
            </button>
            <button
              type="submit"
              form="form-nuevo-usuario"
              disabled={guardandoNuevo}
              className="btn btn-primary text-xs"
            >
              {guardandoNuevo ? 'Creando...' : 'Crear usuario'}
            </button>
          </div>
        }
      >
        {errorNuevo && (
          <div className="mb-4">
            <AlertBanner type="error" message={errorNuevo} onDismiss={() => setErrorNuevo('')} />
          </div>
        )}

        <form id="form-nuevo-usuario" onSubmit={crearUsuario} className="space-y-4 text-xs">
          <div>
            <label className="label">
              Nombre de usuario <span className="text-red-500">*</span>
            </label>
            <div className="relative">
              <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                <User className="h-3.5 w-3.5" />
              </div>
              <input
                type="text"
                required
                value={formNuevo.nombre_usuario}
                onChange={(e) =>
                  setFormNuevo({
                    ...formNuevo,
                    nombre_usuario: e.target.value.toLowerCase().replace(/\s+/g, ''),
                  })
                }
                placeholder="ej. jgarcia"
                className="input pl-9"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="label">
                Nombre <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formNuevo.nombre}
                onChange={(e) => setFormNuevo({ ...formNuevo, nombre: e.target.value })}
                placeholder="Juan"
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
                value={formNuevo.apellido}
                onChange={(e) => setFormNuevo({ ...formNuevo, apellido: e.target.value })}
                placeholder="García"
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
                <Mail className="h-3.5 w-3.5" />
              </div>
              <input
                type="email"
                required
                value={formNuevo.correo}
                onChange={(e) => setFormNuevo({ ...formNuevo, correo: e.target.value })}
                placeholder="jgarcia@tecnoservice.com"
                className="input pl-9"
              />
            </div>
          </div>

          <div>
            <label className="label">
              Rol asignado <span className="text-red-500">*</span>
            </label>
            <select
              value={formNuevo.rol_id}
              onChange={(e) => setFormNuevo({ ...formNuevo, rol_id: e.target.value })}
              className="input cursor-pointer"
            >
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.nombre}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="label">
                Contraseña inicial <span className="text-red-500">*</span>
              </label>
              <div className="relative">
                <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                  <Lock className="h-3.5 w-3.5" />
                </div>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={formNuevo.contrasena}
                  onChange={(e) => setFormNuevo({ ...formNuevo, contrasena: e.target.value })}
                  placeholder="Mínimo 6 caracteres"
                  className="input pl-9"
                />
              </div>
            </div>

            <div>
              <label className="label">
                Confirmar contraseña <span className="text-red-500">*</span>
              </label>
              <div className="relative">
                <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                  <Lock className="h-3.5 w-3.5" />
                </div>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={formNuevo.contrasena_confirm}
                  onChange={(e) => setFormNuevo({ ...formNuevo, contrasena_confirm: e.target.value })}
                  placeholder="Repite la contraseña"
                  className="input pl-9"
                />
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 pt-1">
            <input
              type="checkbox"
              id="activo-nuevo"
              checked={formNuevo.activo}
              onChange={(e) => setFormNuevo({ ...formNuevo, activo: e.target.checked })}
              className="h-4 w-4 rounded border-ink-300 text-brand-600 focus:ring-brand-500"
            />
            <label htmlFor="activo-nuevo" className="text-xs text-ink-700 cursor-pointer">
              Cuenta activa de forma inmediata
            </label>
          </div>
        </form>
      </Modal>

      {/* MODAL: Editar Usuario */}
      {usuarioSeleccionado && (
        <Modal
          open={modalEditarAbierto}
          onClose={() => setModalEditarAbierto(false)}
          title={`Editar usuario: @${usuarioSeleccionado.nombre_usuario}`}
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
                form="form-editar-usuario"
                disabled={guardandoEditar}
                className="btn btn-primary text-xs"
              >
                {guardandoEditar ? 'Guardando...' : 'Guardar cambios'}
              </button>
            </div>
          }
        >
          {errorEditar && (
            <div className="mb-4">
              <AlertBanner type="error" message={errorEditar} onDismiss={() => setErrorEditar('')} />
            </div>
          )}

          <form id="form-editar-usuario" onSubmit={guardarEdicion} className="space-y-4 text-xs">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="label">
                  Nombre <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={formEditar.nombre}
                  onChange={(e) => setFormEditar({ ...formEditar, nombre: e.target.value })}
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
                  value={formEditar.apellido}
                  onChange={(e) => setFormEditar({ ...formEditar, apellido: e.target.value })}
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
                  <Mail className="h-3.5 w-3.5" />
                </div>
                <input
                  type="email"
                  required
                  value={formEditar.correo}
                  onChange={(e) => setFormEditar({ ...formEditar, correo: e.target.value })}
                  className="input pl-9"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="label">Rol asignado</label>
                <select
                  value={formEditar.rol_id}
                  disabled={currentUser?.id === usuarioSeleccionado.id}
                  onChange={(e) => setFormEditar({ ...formEditar, rol_id: e.target.value })}
                  className="input cursor-pointer disabled:bg-ink-50 disabled:text-ink-400"
                >
                  {roles.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.nombre}
                    </option>
                  ))}
                </select>
                {currentUser?.id === usuarioSeleccionado.id && (
                  <p className="mt-1 text-[11px] text-ink-400">
                    No puedes modificar tu propio rol.
                  </p>
                )}
              </div>

              <div>
                <label className="label">Estado de la cuenta</label>
                <div className="mt-2.5 flex items-center gap-2">
                  <input
                    type="checkbox"
                    id="activo-editar"
                    disabled={currentUser?.id === usuarioSeleccionado.id}
                    checked={formEditar.activo}
                    onChange={(e) => setFormEditar({ ...formEditar, activo: e.target.checked })}
                    className="h-4 w-4 rounded border-ink-300 text-brand-600 focus:ring-brand-500 disabled:opacity-50"
                  />
                  <label
                    htmlFor="activo-editar"
                    className={`text-xs ${
                      currentUser?.id === usuarioSeleccionado.id
                        ? 'text-ink-400'
                        : 'text-ink-700 cursor-pointer'
                    }`}
                  >
                    {formEditar.activo ? 'Cuenta activa' : 'Cuenta desactivada'}
                  </label>
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-ink-200 bg-ink-50/50 p-3 space-y-3">
              <label className="label">Restablecer contraseña (opcional)</label>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <div className="relative">
                    <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                      <KeyRound className="h-3.5 w-3.5" />
                    </div>
                    <input
                      type="password"
                      minLength={6}
                      value={formEditar.contrasena}
                      onChange={(e) => setFormEditar({ ...formEditar, contrasena: e.target.value })}
                      placeholder="Nueva contraseña"
                      className="input pl-9 bg-white"
                    />
                  </div>
                </div>

                <div>
                  <div className="relative">
                    <div className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-ink-400">
                      <KeyRound className="h-3.5 w-3.5" />
                    </div>
                    <input
                      type="password"
                      minLength={6}
                      value={formEditar.contrasena_confirm}
                      onChange={(e) => setFormEditar({ ...formEditar, contrasena_confirm: e.target.value })}
                      placeholder="Confirmar contraseña"
                      className="input pl-9 bg-white"
                    />
                  </div>
                </div>
              </div>
              <p className="text-[11px] text-ink-400">
                Deja ambos campos en blanco para conservar la contraseña actual.
              </p>
            </div>
          </form>
        </Modal>
      )}

      {/* Diálogo de Confirmación para activar / desactivar usuario */}
      <ConfirmModal
        open={Boolean(usuarioAToggle)}
        title={usuarioAToggle?.activo ? 'Desactivar usuario' : 'Activar usuario'}
        message={
          usuarioAToggle?.activo
            ? `¿Deseas desactivar la cuenta de '${usuarioAToggle?.nombre_usuario}'? El usuario no podrá iniciar sesión en el sistema.`
            : `¿Deseas activar la cuenta de '${usuarioAToggle?.nombre_usuario}'? El usuario podrá volver a ingresar al sistema.`
        }
        confirmLabel={usuarioAToggle?.activo ? 'Desactivar' : 'Activar'}
        tone={usuarioAToggle?.activo ? 'danger' : 'primary'}
        loading={procesandoToggle}
        onConfirm={confirmarToggleActivo}
        onCancel={() => setUsuarioAToggle(null)}
      />

      <ConfirmModal
        open={Boolean(usuarioAEliminar)}
        title="Eliminar usuario"
        message={`¿Eliminar permanentemente la cuenta de '${usuarioAEliminar?.nombre_usuario}'? Si tenía material asignado en camioneta, se reintegrará automáticamente a bodega.`}
        confirmLabel="Eliminar"
        tone="danger"
        loading={procesandoEliminar}
        onConfirm={confirmarEliminarUsuario}
        onCancel={() => setUsuarioAEliminar(null)}
      />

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
