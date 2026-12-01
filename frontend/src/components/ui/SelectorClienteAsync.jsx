// Selector asincrono de clientes con busqueda en vivo para formularios.
import React, { useState, useEffect, useRef } from 'react';
import { Search, X, Loader2 } from 'lucide-react';
import api from '../../services/api';

// Campo de búsqueda de clientes que consulta el servidor al escribir y muestra el cliente elegido.
export default function SelectorClienteAsync({
  value = '',
  onChange,
  onSelectCliente,
  soloInternet = false,
  placeholder = 'Buscar cliente por nombre, IP o teléfono…',
  required = false,
  disabled = false,
  className = '',
  autoFocus = false,
}) {
  const [busqueda, setBusqueda] = useState('');
  const [opciones, setOpciones] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [abierto, setAbierto] = useState(false);
  const [selectedCliente, setSelectedCliente] = useState(null);

  const contenedorRef = useRef(null);
  const onSelectRef = useRef(onSelectCliente);

  useEffect(() => {
    onSelectRef.current = onSelectCliente;
  });

  const idStr = value !== null && value !== undefined ? String(value).trim() : '';
  const clienteActivo =
    idStr && selectedCliente && String(selectedCliente.id) === idStr
      ? selectedCliente
      : null;

  // Carga los datos del cliente cuando llega un ID preseleccionado desde fuera
  useEffect(() => {
    if (!idStr) return;
    if (selectedCliente && String(selectedCliente.id) === idStr) return;

    let cancelado = false;
    api
      .get(`/clientes/${idStr}`)
      .then((res) => {
        if (cancelado || !res.data) return;
        setSelectedCliente(res.data);
        onSelectRef.current?.(res.data);
      })
      .catch(() => {
        if (!cancelado) setSelectedCliente(null);
      });

    return () => {
      cancelado = true;
    };
  }, [idStr, selectedCliente]);

  // Consulta clientes al abrir o escribir esperando 250 ms para no saturar el servidor
  useEffect(() => {
    if (!abierto || disabled) return;

    let cancelado = false;
    const timer = setTimeout(async () => {
      setCargando(true);
      try {
        const params = {
          limite: 25,
          ...(busqueda.trim() ? { buscar: busqueda.trim() } : {}),
          ...(soloInternet ? { solo_internet: true } : {}),
        };
        const res = await api.get('/clientes', { params });
        if (!cancelado) {
          setOpciones(Array.isArray(res.data) ? res.data : []);
        }
      } catch {
        if (!cancelado) setOpciones([]);
      } finally {
        if (!cancelado) setCargando(false);
      }
    }, 250);

    return () => {
      cancelado = true;
      clearTimeout(timer);
    };
  }, [abierto, busqueda, soloInternet, disabled]);

  // Cierra el menú al hacer clic fuera del componente
  useEffect(() => {
    const alClicFuera = (ev) => {
      if (contenedorRef.current && !contenedorRef.current.contains(ev.target)) {
        setAbierto(false);
      }
    };
    document.addEventListener('mousedown', alClicFuera);
    return () => document.removeEventListener('mousedown', alClicFuera);
  }, []);

  const seleccionar = (cliente) => {
    setSelectedCliente(cliente);
    setBusqueda('');
    setAbierto(false);
    onChange?.(String(cliente.id));
    onSelectRef.current?.(cliente);
  };

  const limpiar = () => {
    if (disabled) return;
    setSelectedCliente(null);
    setBusqueda('');
    onChange?.('');
    onSelectRef.current?.(null);
    setAbierto(true);
  };

  return (
    <div ref={contenedorRef} className={`relative ${className}`}>
      {/* Campo oculto accesible para respetar la validación HTML5 `required` sin warnings */}
      <input
        type="text"
        tabIndex={-1}
        aria-hidden="true"
        value={value ? String(value) : ''}
        onChange={() => {}}
        required={required}
        className="absolute inset-x-0 bottom-0 h-px w-full opacity-0 pointer-events-none"
      />

      {clienteActivo ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-ink-200 bg-ink-50/70 px-3 py-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 truncate">
              <span className="font-mono text-[11px] font-medium text-ink-500 shrink-0">
                #{clienteActivo.id}
              </span>
              <span className="text-xs font-semibold text-ink-900 truncate">
                {clienteActivo.nombre_completo}
              </span>
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-ink-500">
              {clienteActivo.ip_asignada && (
                <span className="font-mono text-ink-700">{clienteActivo.ip_asignada}</span>
              )}
              {clienteActivo.telefono && (
                <span className="font-mono">{clienteActivo.telefono}</span>
              )}
              {clienteActivo.direccion && (
                <span className="truncate max-w-[260px]">{clienteActivo.direccion}</span>
              )}
            </div>
          </div>
          {!disabled && (
            <button
              type="button"
              onClick={limpiar}
              title="Cambiar cliente"
              className="shrink-0 rounded-md p-1 text-ink-400 hover:bg-ink-200/70 hover:text-ink-700 transition-colors cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      ) : (
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-400" />
          <input
            type="text"
            disabled={disabled}
            autoFocus={autoFocus}
            value={busqueda}
            onFocus={() => setAbierto(true)}
            onChange={(e) => {
              setBusqueda(e.target.value);
              if (!abierto) setAbierto(true);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setAbierto(false);
            }}
            placeholder={placeholder}
            className="input pl-8 pr-8 text-xs"
          />
          {cargando && (
            <Loader2 className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 animate-spin text-ink-400" />
          )}
        </div>
      )}

      {abierto && !clienteActivo && !disabled && (
        <div className="absolute z-40 mt-1 max-h-60 w-full overflow-y-auto rounded-lg border border-ink-200 bg-white shadow-lg">
          {cargando && opciones.length === 0 ? (
            <div className="flex items-center gap-2 px-3 py-3 text-xs text-ink-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>Buscando clientes…</span>
            </div>
          ) : opciones.length === 0 ? (
            <div className="px-3 py-3 text-xs text-ink-500">
              {busqueda.trim()
                ? 'No se encontraron clientes con ese criterio.'
                : 'Sin clientes disponibles.'}
            </div>
          ) : (
            <ul className="divide-y divide-ink-100">
              {opciones.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    onClick={() => seleccionar(c)}
                    className="w-full px-3 py-2 text-left hover:bg-ink-50 transition-colors cursor-pointer"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-ink-900 truncate">
                        <span className="font-mono text-[11px] text-ink-500 mr-1.5">
                          #{c.id}
                        </span>
                        {c.nombre_completo}
                      </span>
                      {c.ip_asignada && (
                        <span className="font-mono text-[11px] text-ink-600 shrink-0">
                          {c.ip_asignada}
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-[11px] text-ink-500 truncate">
                      {c.telefono && <span className="font-mono">{c.telefono}</span>}
                      {c.direccion && <span className="truncate">{c.direccion}</span>}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
