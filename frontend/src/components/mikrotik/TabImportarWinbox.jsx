// Escaneo e importacion masiva de clientes desde colas y secrets de WinBox.
import React, { useState, useEffect, useMemo, useRef } from 'react';
import { Download, RefreshCw, UserPlus, Search, Check } from 'lucide-react';
import api from '../../services/api';
import { EmptyState } from '../ui';

// Herramienta para escanear colas, secrets PPPoE y listas de un MikroTik e importarlos como clientes.
export default function TabImportarWinbox({ routerSel, autoScanKey = 0, onMensaje, onImportado }) {
  const [escaneoData, setEscaneoData] = useState(null);
  const [escaneando, setEscaneando] = useState(false);
  const [importando, setImportando] = useState(false);
  const [seleccionados, setSeleccionados] = useState({});
  const [itemConfig, setItemConfig] = useState({});
  const [filtroImportTipo, setFiltroImportTipo] = useState('todos');
  const [filtroImportTexto, setFiltroImportTexto] = useState('');
  const [filtroSoloNuevos, setFiltroSoloNuevos] = useState(true);

  // Consulta el router seleccionado y prepara la lista editable de registros detectados para importar.
  const handleEscanear = async (routerId) => {
    const targetRouter = routerId || routerSel;
    if (!targetRouter) return;
    setEscaneando(true);
    onMensaje?.(null);
    try {
      const res = await api.get(`/routers/${targetRouter}/escanear-importacion`);
      const data = res.data;
      setEscaneoData(data);

      const nuevosSeleccionados = {};
      const nuevoConfig = {};

      (data.queues || []).forEach((q) => {
        const key = `q-${q.id_remoto || q.ip}`;
        if (!q.ya_importado && !q.disabled) {
          nuevosSeleccionados[key] = true;
        }
        nuevoConfig[key] = {
          tipo: 'simple_queue',
          nombre: q.nombre ? q.nombre.replace(/^TSEE_/, '').replace(/_/g, ' ') : `Cliente ${q.ip}`,
          ip: q.ip,
          usuario: null,
          password: null,
          plan_id: q.plan_sugerido_id || (data.planes?.[0]?.id ?? null),
          precio_contratado: q.precio_sugerido || (data.planes?.[0]?.precio ?? 350.0),
        };
      });

      (data.secrets || []).forEach((s) => {
        const key = `s-${s.id_remoto || s.usuario}`;
        if (!s.ya_importado && !s.disabled) {
          nuevosSeleccionados[key] = true;
        }
        nuevoConfig[key] = {
          tipo: 'pppoe',
          nombre: s.usuario
            ? s.usuario.replace(/^TSEE_/, '').replace(/_/g, ' ')
            : 'Cliente PPPoE',
          ip: s.remote_ip || null,
          usuario: s.usuario,
          password: s.password || null,
          plan_id: s.plan_sugerido_id || (data.planes?.[0]?.id ?? null),
          precio_contratado: s.precio_sugerido || (data.planes?.[0]?.precio ?? 350.0),
        };
      });

      (data.queue_tree || []).forEach((qt) => {
        const key = `qt-${qt.id_remoto || qt.ip}`;
        if (!qt.ya_importado && !qt.disabled) {
          nuevosSeleccionados[key] = true;
        }
        nuevoConfig[key] = {
          tipo: 'queue_tree_cliente',
          nombre: qt.nombre ? qt.nombre.replace(/^TSEE_/, '').replace(/_/g, ' ') : `Cliente ${qt.ip}`,
          ip: qt.ip,
          usuario: null,
          password: null,
          plan_id: qt.plan_sugerido_id || (data.planes?.[0]?.id ?? null),
          precio_contratado: qt.precio_sugerido || (data.planes?.[0]?.precio ?? 350.0),
        };
      });

      (data.address_lists || []).forEach((a) => {
        const key = `a-${a.id_remoto || `${a.lista}-${a.ip}`}`;
        nuevoConfig[key] = {
          tipo: data.router_modo_control === 'pcq_address_list' ? 'pcq_address_list' : 'auto',
          nombre: a.comentario ? a.comentario.trim() : `Cliente ${a.ip}`,
          ip: a.ip,
          usuario: null,
          password: null,
          plan_id: a.plan_sugerido_id || (data.planes?.[0]?.id ?? null),
          precio_contratado: a.precio_sugerido || (data.planes?.[0]?.precio ?? 350.0),
        };
      });

      setSeleccionados(nuevosSeleccionados);
      setItemConfig(nuevoConfig);
    } catch (err) {
      onMensaje?.({
        type: 'error',
        text: err.response?.data?.detail || 'Error al escanear colas y secrets en el router MikroTik',
      });
    } finally {
      setEscaneando(false);
    }
  };

  const escanearRef = useRef(handleEscanear);
  const escaneoDataRef = useRef(escaneoData);
  useEffect(() => {
    escanearRef.current = handleEscanear;
    escaneoDataRef.current = escaneoData;
  });

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) setEscaneoData(null);
    });
    return () => {
      activo = false;
    };
  }, [routerSel]);

  useEffect(() => {
    if (autoScanKey <= 0 || !routerSel || escaneoDataRef.current) return;
    let activo = true;
    queueMicrotask(() => {
      if (activo) escanearRef.current(routerSel);
    });
    return () => {
      activo = false;
    };
  }, [autoScanKey, routerSel]);

  // Marca o desmarca en bloque todos los elementos visibles que aún no existen en la base de datos.
  const alternarSeleccionarTodos = (elementosVisibles) => {
    const elegibles = elementosVisibles.filter((el) => !el.ya_importado);
    const todosSeleccionados =
      elegibles.length > 0 && elegibles.every((el) => seleccionados[el.key]);
    setSeleccionados((prev) => {
      const nuevo = { ...prev };
      elegibles.forEach((el) => {
        if (todosSeleccionados) delete nuevo[el.key];
        else nuevo[el.key] = true;
      });
      return nuevo;
    });
  };

  const alternarItem = (key) => {
    setSeleccionados((prev) => {
      const nuevo = { ...prev };
      if (nuevo[key]) delete nuevo[key];
      else nuevo[key] = true;
      return nuevo;
    });
  };

  const cambiarItemConfig = (key, campo, valor) => {
    setItemConfig((prev) => ({
      ...prev,
      [key]: { ...prev[key], [campo]: valor },
    }));
  };

  // Envía los clientes seleccionados al servidor para registrarlos en lote y refresca el escaneo.
  const importarClientes = async () => {
    if (!routerSel || !escaneoData) return;
    const llaves = Object.keys(seleccionados).filter((k) => seleccionados[k]);
    if (llaves.length === 0) {
      onMensaje?.({
        type: 'error',
        text: 'Selecciona al menos un cliente para importar a la base de datos.',
      });
      return;
    }

    setImportando(true);
    onMensaje?.(null);
    try {
      const payload = {
        elementos: llaves.map((k) => itemConfig[k]).filter(Boolean),
      };
      const res = await api.post(`/routers/${routerSel}/importar-clientes`, payload);
      onMensaje?.({
        type: 'success',
        text: res.data.mensaje || `${res.data.importados} clientes importados exitosamente`,
      });
      await handleEscanear(routerSel);
      onImportado?.();
    } catch (err) {
      onMensaje?.({
        type: 'error',
        text: err.response?.data?.detail || 'Error durante la importación masiva de clientes',
      });
    } finally {
      setImportando(false);
    }
  };

  const itemsEscaneo = useMemo(() => {
    if (!escaneoData) return [];
    const lista = [];

    (escaneoData.queues || []).forEach((q) => {
      lista.push({
        ...q,
        key: `q-${q.id_remoto || q.ip}`,
        tipo_badge: 'Cola Simple',
        identificador: q.nombre || `Cliente ${q.ip}`,
        ip_usuario: q.ip,
        velocidades_str: `${q.bajada_mbps}M / ${q.subida_mbps}M`,
      });
    });

    (escaneoData.secrets || []).forEach((s) => {
      lista.push({
        ...s,
        key: `s-${s.id_remoto || s.usuario}`,
        tipo_badge: 'PPPoE',
        identificador: s.usuario,
        ip_usuario: s.remote_ip || 'IP Dinámica',
        velocidades_str: s.profile || 'Default',
      });
    });

    (escaneoData.queue_tree || []).forEach((qt) => {
      lista.push({
        ...qt,
        key: `qt-${qt.id_remoto || qt.ip}`,
        tipo_badge: 'Árbol de Colas',
        identificador: qt.nombre || `Cliente ${qt.ip}`,
        ip_usuario: qt.ip,
        velocidades_str: `${qt.bajada_mbps}M / ${qt.subida_mbps}M`,
      });
    });

    (escaneoData.address_lists || []).forEach((a) => {
      lista.push({
        ...a,
        key: `a-${a.id_remoto || `${a.lista}-${a.ip}`}`,
        tipo_badge: `Address List (${a.lista})`,
        identificador: a.comentario || `IP ${a.ip}`,
        ip_usuario: a.ip,
        velocidades_str: a.lista || 'Address List',
      });
    });

    return lista;
  }, [escaneoData]);

  const itemsFiltrados = useMemo(() => {
    return itemsEscaneo.filter((item) => {
      if (filtroSoloNuevos && item.ya_importado) return false;
      if (filtroImportTipo !== 'todos' && item.tipo !== filtroImportTipo) return false;
      if (filtroImportTexto) {
        const term = filtroImportTexto.toLowerCase();
        const matchNom = item.nombre && item.nombre.toLowerCase().includes(term);
        const matchUser = item.usuario && item.usuario.toLowerCase().includes(term);
        const matchIp = item.ip && item.ip.toLowerCase().includes(term);
        const matchRemote = item.remote_ip && item.remote_ip.toLowerCase().includes(term);
        if (!matchNom && !matchUser && !matchIp && !matchRemote) return false;
      }
      return true;
    });
  }, [itemsEscaneo, filtroSoloNuevos, filtroImportTipo, filtroImportTexto]);

  const elegiblesVisibles = useMemo(
    () => itemsFiltrados.filter((el) => !el.ya_importado),
    [itemsFiltrados]
  );

  const totalSeleccionados = useMemo(
    () => Object.keys(seleccionados).filter((k) => seleccionados[k]).length,
    [seleccionados]
  );

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="card p-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Download className="h-4 w-4 text-brand-600" />
              <h3 className="text-sm font-bold text-ink-900">
                Importación Masiva desde WinBox / RouterOS
              </h3>
            </div>
            <p className="text-xs text-ink-500 max-w-2xl leading-relaxed">
              Escanea <code className="font-mono text-brand-700">/queue simple</code>,{' '}
              <code className="font-mono text-brand-700">/ppp secret</code> y{' '}
              <code className="font-mono text-brand-700">/ip firewall address-list</code> para importar clientes del router.
            </p>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => handleEscanear(routerSel)}
              disabled={escaneando || !routerSel}
              className="btn btn-secondary text-xs flex items-center gap-1.5 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${escaneando ? 'animate-spin' : ''}`} />
              <span>{escaneando ? 'Escaneando RouterOS…' : 'Escanear RouterOS'}</span>
            </button>

            <button
              type="button"
              onClick={importarClientes}
              disabled={importando || totalSeleccionados === 0}
              className="btn btn-primary text-xs flex items-center gap-1.5 cursor-pointer"
            >
              <UserPlus className={`h-3.5 w-3.5 ${importando ? 'animate-spin' : ''}`} />
              <span>
                {importando
                  ? 'Importando…'
                  : `Importar ${totalSeleccionados} Cliente${totalSeleccionados === 1 ? '' : 's'}`}
              </span>
            </button>
          </div>
        </div>

        {escaneoData && (
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 mt-4 pt-3.5 border-t border-ink-100 text-xs">
            <div>
              <span className="text-[11px] text-ink-500">Colas Simples:</span>
              <p className="font-bold font-mono text-ink-900 tabular-nums">
                {escaneoData.total_queues || 0}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-ink-500">Árbol de Colas:</span>
              <p className="font-bold font-mono text-ink-900 tabular-nums">
                {escaneoData.total_queue_tree || 0}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-ink-500">PPPoE Secrets:</span>
              <p className="font-bold font-mono text-ink-900 tabular-nums">
                {escaneoData.total_secrets || 0}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-ink-500">Address Lists:</span>
              <p className="font-bold font-mono text-ink-900 tabular-nums">
                {escaneoData.total_address_lists || 0}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-ink-500">Ya Registrados en BD:</span>
              <p className="font-bold font-mono text-ink-600 tabular-nums">
                {itemsEscaneo.filter((i) => i.ya_importado).length}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-ink-500">Listos para Importar:</span>
              <p className="font-bold font-mono text-brand-700 tabular-nums">
                {itemsEscaneo.filter((i) => !i.ya_importado).length}
              </p>
            </div>
          </div>
        )}
      </div>

      {escaneoData && (
        <div className="card p-3">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
            <div className="flex flex-col sm:flex-row sm:items-center gap-2.5 flex-1">
              <div className="relative flex-1 max-w-xs">
                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-400" />
                <input
                  type="text"
                  value={filtroImportTexto}
                  onChange={(e) => setFiltroImportTexto(e.target.value)}
                  placeholder="Buscar por nombre, IP o usuario..."
                  className="input pl-8 py-1.5 text-xs w-full"
                />
              </div>

              <select
                value={filtroImportTipo}
                onChange={(e) => setFiltroImportTipo(e.target.value)}
                className="select text-xs py-1.5"
              >
                <option value="todos">Todos los Tipos</option>
                <option value="simple_queue">Colas Simples (IP Estática)</option>
                <option value="queue_tree_cliente">Árbol de Colas (Mangle + Queue Tree)</option>
                <option value="pppoe">PPPoE Secrets</option>
                <option value="address_list">Address Lists (PCQ / Firewall)</option>
              </select>

              <label className="flex items-center gap-2 text-xs text-ink-600 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={filtroSoloNuevos}
                  onChange={(e) => setFiltroSoloNuevos(e.target.checked)}
                  className="rounded border-ink-300 text-brand-600 focus:ring-brand-500"
                />
                <span>Ocultar ya registrados</span>
              </label>
            </div>

            <div className="flex items-center gap-2 shrink-0 text-xs">
              <button
                type="button"
                onClick={() => alternarSeleccionarTodos(itemsFiltrados)}
                className="btn btn-secondary text-xs py-1 px-2.5"
              >
                {elegiblesVisibles.length > 0 &&
                elegiblesVisibles.every((el) => seleccionados[el.key])
                  ? 'Deseleccionar Visibles'
                  : 'Seleccionar Todos'}
              </button>
              <span className="text-[11px] text-ink-500 tabular-nums">
                {totalSeleccionados} seleccionados
              </span>
            </div>
          </div>
        </div>
      )}

      <div className="card overflow-hidden">
        {escaneando ? (
          <div className="flex flex-col items-center justify-center py-12 text-ink-500">
            <RefreshCw className="h-6 w-6 animate-spin text-brand-600 mb-2" />
            <p className="text-xs font-medium">Consultando API de RouterOS...</p>
            <p className="text-[11px] text-ink-400 mt-0.5">
              Leyendo colas simples, secrets PPPoE y listas de direcciones
            </p>
          </div>
        ) : !escaneoData ? (
          <div className="p-8 text-center">
            <EmptyState
              icon={Download}
              title="RouterOS sin escanear"
              description="Haz clic en 'Escanear RouterOS' para detectar los clientes y colas configurados en este router."
              action={
                <button
                  type="button"
                  onClick={() => handleEscanear(routerSel)}
                  className="btn btn-primary text-xs flex items-center gap-1.5"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Escanear Ahora</span>
                </button>
              }
            />
          </div>
        ) : itemsFiltrados.length === 0 ? (
          <div className="p-8 text-center">
            <EmptyState
              icon={Search}
              title="Sin elementos encontrados"
              description="No hay registros que coincidan con los filtros seleccionados."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-ink-200 bg-ink-50 text-[12px] font-medium text-ink-500">
                  <th scope="col" className="px-3 py-3 w-10 text-center">
                    <input
                      type="checkbox"
                      checked={
                        elegiblesVisibles.length > 0 &&
                        elegiblesVisibles.every((el) => seleccionados[el.key])
                      }
                      onChange={() => alternarSeleccionarTodos(itemsFiltrados)}
                      className="rounded border-ink-300 text-brand-600 focus:ring-brand-500 cursor-pointer"
                    />
                  </th>
                  <th scope="col" className="px-3 py-3">
                    Origen
                  </th>
                  <th scope="col" className="px-3 py-3 min-w-[180px]">
                    Nombre / Cliente
                  </th>
                  <th scope="col" className="px-3 py-3">
                    IP / Usuario
                  </th>
                  <th scope="col" className="px-3 py-3">
                    Velocidad / Lista
                  </th>
                  <th scope="col" className="px-3 py-3 min-w-[160px]">
                    Plan TecnoService
                  </th>
                  <th scope="col" className="px-3 py-3 w-28">
                    Precio ($)
                  </th>
                  <th scope="col" className="px-3 py-3 text-right">
                    Estado
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {itemsFiltrados.map((item) => {
                  const estaSel = Boolean(seleccionados[item.key]);
                  const cfg = itemConfig[item.key] || {};

                  return (
                    <tr
                      key={item.key}
                      className={`hover:bg-ink-50/70 transition-colors ${
                        estaSel ? 'bg-brand-50/30' : ''
                      } ${item.ya_importado ? 'opacity-60 bg-ink-50/30' : ''}`}
                    >
                      <td className="px-3 py-2.5 text-center">
                        <input
                          type="checkbox"
                          checked={estaSel}
                          disabled={item.ya_importado}
                          onChange={() => alternarItem(item.key)}
                          className="rounded border-ink-300 text-brand-600 focus:ring-brand-500 cursor-pointer disabled:cursor-not-allowed"
                        />
                      </td>

                      <td className="px-3 py-2.5">
                        <span className="text-[11px] font-semibold text-ink-700 block">
                          {item.tipo_badge}
                        </span>
                        {item.disabled && (
                          <span className="text-[10px] text-amber-700 font-medium">
                            Deshabilitada
                          </span>
                        )}
                      </td>

                      <td className="px-3 py-2.5">
                        {item.ya_importado ? (
                          <div className="font-semibold text-ink-900 truncate max-w-[200px]">
                            {item.cliente_nombre || item.identificador}
                          </div>
                        ) : (
                          <input
                            type="text"
                            value={cfg.nombre ?? item.identificador}
                            onChange={(e) =>
                              cambiarItemConfig(item.key, 'nombre', e.target.value)
                            }
                            className="input py-1 px-2 text-xs font-semibold text-ink-900 w-full"
                          />
                        )}
                      </td>

                      <td className="px-3 py-2.5 font-mono text-[11px] text-ink-700">
                        {item.ip_usuario}
                      </td>

                      <td className="px-3 py-2.5 font-mono text-[11px] text-ink-600 tabular-nums">
                        {item.velocidades_str}
                      </td>

                      <td className="px-3 py-2.5">
                        {item.ya_importado ? (
                          <span className="text-ink-500 text-[11px]">Asignado</span>
                        ) : (
                          <select
                            value={cfg.plan_id || ''}
                            onChange={(e) => {
                              const pId = parseInt(e.target.value, 10);
                              const planObj = escaneoData?.planes?.find((p) => p.id === pId);
                              cambiarItemConfig(item.key, 'plan_id', pId);
                              if (planObj) {
                                cambiarItemConfig(
                                  item.key,
                                  'precio_contratado',
                                  planObj.precio
                                );
                              }
                            }}
                            className="select py-1 px-2 text-xs w-full"
                          >
                            {(escaneoData?.planes || []).map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.nombre} ({p.bajada_mbps}M / ${p.precio})
                              </option>
                            ))}
                          </select>
                        )}
                      </td>

                      <td className="px-3 py-2.5">
                        {item.ya_importado ? (
                          <span className="font-mono text-ink-600 tabular-nums">
                            ${item.precio_sugerido ?? 350}
                          </span>
                        ) : (
                          <div className="relative">
                            <span className="absolute left-2 top-1 text-ink-400 font-mono text-xs">
                              $
                            </span>
                            <input
                              type="number"
                              step="10"
                              value={cfg.precio_contratado ?? 350}
                              onChange={(e) =>
                                cambiarItemConfig(
                                  item.key,
                                  'precio_contratado',
                                  parseFloat(e.target.value) || 0
                                )
                              }
                              className="input py-1 pl-5 pr-1 text-xs font-mono tabular-nums w-full"
                            />
                          </div>
                        )}
                      </td>

                      <td className="px-3 py-2.5 text-right">
                        {item.ya_importado ? (
                          <span className="inline-flex items-center gap-1 text-xs font-semibold text-ink-600">
                            <Check className="w-3 h-3 text-emerald-600" />
                            <span>ID #{item.cliente_id}</span>
                          </span>
                        ) : (
                          <span className="text-xs font-semibold text-emerald-700">Pendiente</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
