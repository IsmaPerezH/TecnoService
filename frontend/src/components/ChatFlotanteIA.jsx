// Ventana flotante del asistente IA para consultas y acciones operativas.
import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowUp,
  X,
  RotateCcw,
  Loader2,
} from 'lucide-react';
import api from '../services/api';

// Convierte el texto con negritas, código, subtítulos y listas del asistente en elementos visuales.
function FormateadorMarkdown({ texto }) {
  if (!texto) return null;

  const lineas = texto.split('\n');
  const elementos = [];
  let listaActual = [];

  const parsearTextoEnriquecido = (cadena) => {
    const partes = [];
    const regex = /(\*\*.*?\*\*|`.*?`)/g;
    let lastIndex = 0;
    let match;

    while ((match = regex.exec(cadena)) !== null) {
      if (match.index > lastIndex) {
        partes.push(cadena.substring(lastIndex, match.index));
      }
      const token = match[0];
      if (token.startsWith('**') && token.endsWith('**')) {
        partes.push(
          <strong key={match.index} className="font-semibold text-ink-950">
            {token.slice(2, -2)}
          </strong>
        );
      } else if (token.startsWith('`') && token.endsWith('`')) {
        partes.push(
          <code
            key={match.index}
            className="font-mono text-[11px] bg-ink-100 text-ink-800 px-1 py-0.5 rounded border border-ink-200"
          >
            {token.slice(1, -1)}
          </code>
        );
      }
      lastIndex = regex.lastIndex;
    }
    if (lastIndex < cadena.length) {
      partes.push(cadena.substring(lastIndex));
    }
    return partes;
  };

  lineas.forEach((linea, idx) => {
    const trimmed = linea.trim();
    if (!trimmed) {
      if (listaActual.length > 0) {
        elementos.push(
          <ul key={`ul-${idx}`} className="space-y-1 my-1.5 pl-4 list-disc text-ink-800 text-[12px]">
            {listaActual}
          </ul>
        );
        listaActual = [];
      }
      return;
    }

    if (trimmed.startsWith('* ') || trimmed.startsWith('- ') || trimmed.startsWith('• ')) {
      const contenido = trimmed.replace(/^[•*-]\s+/, '');
      listaActual.push(
        <li key={`li-${idx}`} className="leading-relaxed">
          {parsearTextoEnriquecido(contenido)}
        </li>
      );
    } else {
      if (listaActual.length > 0) {
        elementos.push(
          <ul key={`ul-${idx}`} className="space-y-1 my-1.5 pl-4 list-disc text-ink-800 text-[12px]">
            {listaActual}
          </ul>
        );
        listaActual = [];
      }

      if (trimmed.startsWith('### ')) {
        elementos.push(
          <h4 key={idx} className="font-semibold text-ink-900 mt-2 mb-1 text-[12px]">
            {parsearTextoEnriquecido(trimmed.replace(/^###\s+/, ''))}
          </h4>
        );
      } else {
        elementos.push(
          <p key={idx} className="leading-relaxed text-[12px]">
            {parsearTextoEnriquecido(trimmed)}
          </p>
        );
      }
    }
  });

  if (listaActual.length > 0) {
    elementos.push(
      <ul key="ul-final" className="space-y-1 my-1.5 pl-4 list-disc text-ink-800 text-[12px]">
        {listaActual}
      </ul>
    );
  }

  return <div className="space-y-1.5">{elementos}</div>;
}

// Panel flotante de chat para consultar datos y ejecutar acciones asistidas en el sistema.
export default function ChatFlotanteIA({ abierto = false, onClose }) {
  const navigate = useNavigate();

  const [mensajes, setMensajes] = useState([
    {
      id: 'init-1',
      rol: 'agente',
      timestamp: new Date().toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }),
      texto: 'Consultas de clientes, cobranza o MikroTik.',
      acciones: [],
      tarjetas: [],
    },
  ]);
  const [inputMensaje, setInputMensaje] = useState('');
  const [enviando, setEnviando] = useState(false);
  const scrollAreaRef = useRef(null);
  const inputRef = useRef(null);

  // Scroll interno al final de los mensajes (NO mueve la ventana completa del navegador)
  useEffect(() => {
    if (abierto && scrollAreaRef.current) {
      scrollAreaRef.current.scrollTop = scrollAreaRef.current.scrollHeight;
    }
  }, [mensajes, enviando, abierto]);

  // Enfocar input al abrir
  useEffect(() => {
    if (abierto) {
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  }, [abierto]);

  const msgIdRef = useRef(1);

  // Envía la instrucción del operador junto con el historial reciente y agrega la respuesta al chat.
  const enviarInstruccion = async (instruccionManual = null, confirmado = false) => {
    const texto = (instruccionManual || inputMensaje).trim();
    if (!texto || enviando) return;

    msgIdRef.current += 1;
    const msgUser = {
      id: `u-${msgIdRef.current}`,
      rol: 'usuario',
      timestamp: new Date().toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }),
      texto,
    };

    setMensajes((prev) => [...prev, msgUser]);
    if (!instruccionManual) setInputMensaje('');
    setEnviando(true);

    try {
      const historialReducido = mensajes.slice(-4).map((m) => ({
        rol: m.rol === 'usuario' ? 'usuario' : 'agente',
        texto: m.texto,
      }));

      const res = await api.post('/agente/chat', {
        mensaje: texto,
        historial: historialReducido,
        confirmado,
      });

      const data = res.data;
      setMensajes((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          rol: 'agente',
          timestamp: data.timestamp || new Date().toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }),
          texto: data.respuesta || 'Instrucción procesada.',
          acciones: data.acciones || [],
          tarjetas: data.tarjetas || [],
        },
      ]);
    } catch (err) {
      const detalle = err.response?.data?.detail || 'No se pudo procesar la instrucción en el servidor.';
      setMensajes((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          rol: 'agente',
          timestamp: new Date().toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }),
          texto: detalle,
          esError: true,
          acciones: [],
          tarjetas: [],
        },
      ]);
    } finally {
      setEnviando(false);
    }
  };

  const limpiarChat = () => {
    setMensajes([
      {
        id: `init-${Date.now()}`,
        rol: 'agente',
        timestamp: new Date().toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }),
        texto: 'Conversación reiniciada.',
        acciones: [],
        tarjetas: [],
      },
    ]);
  };

  // Dibuja tarjetas interactivas devueltas por el asistente (confirmaciones, clientes, diagnósticos y planes).
  const renderTarjeta = (t, idx) => {
    if (t.tipo === 'confirmacion_requerida') {
      return (
        <div key={idx} className="mt-2">
          <button
            type="button"
            disabled={enviando}
            onClick={() => enviarInstruccion(t.comando_confirmado, true)}
            className={`w-full py-2 px-3 text-white font-medium rounded-lg text-xs cursor-pointer transition-colors text-center ${
              t.peligro
                ? 'bg-red-600 hover:bg-red-700'
                : 'bg-side-900 hover:bg-side-800'
            }`}
          >
            {t.accion_titulo || 'Confirmar'}
          </button>
        </div>
      );
    }

    if (t.tipo === 'desambiguacion_clientes' && Array.isArray(t.candidatos)) {
      return (
        <div key={idx} className="mt-2 rounded-lg border border-ink-200 bg-white p-2.5 text-[11px] space-y-2">
          <p className="font-medium text-ink-600">Selecciona el cliente:</p>
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {t.candidatos.map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between gap-2 rounded-md border border-ink-200 bg-ink-50/40 px-2.5 py-2"
              >
                <div className="min-w-0">
                  <span className="font-medium text-ink-900 block truncate">
                    #{c.id} {c.nombre_completo}
                  </span>
                  <span className="block font-mono text-[10px] text-ink-500 truncate tabular">
                    {c.ip_asignada || 'Sin IP'} · {c.sector}
                  </span>
                </div>
                <button
                  type="button"
                  disabled={enviando}
                  onClick={() => enviarInstruccion(c.comando)}
                  className="px-2.5 py-1 rounded-md border border-ink-200 bg-white hover:bg-ink-100 text-ink-800 text-[11px] font-medium cursor-pointer shrink-0 transition-colors"
                >
                  Elegir
                </button>
              </div>
            ))}
          </div>
        </div>
      );
    }

    if (t.tipo === 'estado_cuenta' && t.cliente) {
      const c = t.cliente;
      const d = t.datos || {};
      const alCorriente = d.al_corriente !== false;
      return (
        <div key={idx} className="mt-2 rounded-lg border border-ink-200 bg-white p-3 text-xs space-y-2.5">
          <div className="flex items-center justify-between gap-2 border-b border-ink-100 pb-2">
            <span className="font-semibold text-ink-900 truncate">#{c.id} {c.nombre_completo}</span>
            <span
              className={`px-2 py-0.5 rounded-md text-[10px] font-medium shrink-0 ${
                alCorriente
                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  : 'bg-amber-50 text-amber-800 border border-amber-200'
              }`}
            >
              {alCorriente ? 'Al corriente' : 'Vencido'}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2 text-[11px]">
            <div>
              <span className="text-ink-500 block text-[10px]">Plan</span>
              <span className="font-mono font-semibold text-ink-900 tabular">
                ${Number(d.monto_mensual || c.precio_mensual || 0).toFixed(2)}
              </span>
            </div>
            <div>
              <span className="text-ink-500 block text-[10px]">Vencimiento</span>
              <span className="font-mono font-medium text-ink-900 tabular">
                {d.fecha_vencimiento || c.fecha_vencimiento}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5 pt-2 border-t border-ink-100">
            <button
              type="button"
              onClick={() => {
                navigate('/cobranza', { state: { clienteId: c.id } });
                onClose?.();
              }}
              className="px-2.5 py-1 rounded-md bg-side-900 hover:bg-side-800 text-white text-[11px] font-medium cursor-pointer transition-colors"
            >
              Cobrar
            </button>
            <button
              type="button"
              onClick={() => enviarInstruccion(`Promesa de pago de 24 horas para el cliente #${c.id}`)}
              className="px-2.5 py-1 rounded-md bg-white hover:bg-ink-50 text-ink-700 border border-ink-200 text-[11px] font-medium cursor-pointer transition-colors"
            >
              Prórroga 24h
            </button>
            <button
              type="button"
              onClick={() => enviarInstruccion(`Diagnostica la conexión del cliente #${c.id}`)}
              className="px-2.5 py-1 rounded-md bg-white hover:bg-ink-50 text-ink-700 border border-ink-200 text-[11px] font-medium cursor-pointer transition-colors"
            >
              Diagnóstico
            </button>
          </div>
        </div>
      );
    }

    if (t.tipo === 'promesa_pago') {
      const c = t.cliente || {};
      return (
        <div key={idx} className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs space-y-1">
          <div className="flex items-center justify-between gap-2 text-emerald-900 font-medium">
            <span>Promesa otorgada ({t.horas}h)</span>
            <span className="text-[10px] font-mono bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded">
              MikroTik OK
            </span>
          </div>
          <p className="text-emerald-800 text-[11px]">
            Límite: <strong className="font-mono tabular">{t.fecha_limite}</strong> · #{c.id} {c.nombre_completo}
          </p>
        </div>
      );
    }

    if (t.tipo === 'diagnostico_cliente' && t.cliente) {
      const c = t.cliente;
      const mk = t.mikrotik || {};
      return (
        <div key={idx} className="mt-2 rounded-lg border border-ink-200 bg-white p-3 text-xs space-y-2.5">
          <div className="flex items-center justify-between gap-2 border-b border-ink-100 pb-2">
            <span className="font-semibold text-ink-900 truncate">#{c.id} {c.nombre_completo}</span>
            <span
              className={`px-2 py-0.5 rounded-md text-[10px] font-medium shrink-0 ${
                mk.en_linea
                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  : 'bg-red-50 text-red-800 border border-red-200'
              }`}
            >
              {mk.en_linea ? 'En línea' : 'Offline'}
            </span>
          </div>

          <div className="text-[11px] text-ink-600 space-y-1">
            <p>
              IP: <span className="font-mono text-ink-900 tabular">{c.ip_asignada || 'N/A'}</span> · MAC:{' '}
              <span className="font-mono text-ink-900 tabular">{mk.mac_detectada || 'Sin ARP'}</span>
            </p>
            <p>
              Queue:{' '}
              <span className="font-mono text-ink-900">
                {mk.cola_nombre || 'N/A'} ({mk.velocidad_actual || 'N/A'})
              </span>
            </p>
          </div>

          <div className="flex flex-wrap gap-1.5 pt-2 border-t border-ink-100">
            <button
              type="button"
              onClick={() => enviarInstruccion(`Reinicia la sesión del cliente #${c.id}`)}
              className="px-2.5 py-1 rounded-md bg-white hover:bg-ink-50 text-ink-700 border border-ink-200 text-[11px] font-medium cursor-pointer transition-colors"
            >
              Reiniciar sesión
            </button>
            {mk.moroso ? (
              <button
                type="button"
                onClick={() => enviarInstruccion(`Reactiva el servicio del cliente #${c.id}`, true)}
                className="px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-medium cursor-pointer transition-colors"
              >
                Reactivar
              </button>
            ) : (
              <button
                type="button"
                onClick={() => enviarInstruccion(`Suspende el servicio del cliente #${c.id}`)}
                className="px-2.5 py-1 rounded-md bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 text-[11px] font-medium cursor-pointer transition-colors"
              >
                Suspender
              </button>
            )}
          </div>
        </div>
      );
    }

    if (t.tipo === 'catalogo_planes' && Array.isArray(t.planes)) {
      return (
        <div key={idx} className="mt-2 rounded-lg border border-ink-200 bg-white p-3 text-[11px] space-y-2">
          <p className="font-medium text-ink-600">Tarifas activas</p>
          <div className="divide-y divide-ink-100 max-h-40 overflow-y-auto border border-ink-100 rounded-md">
            {t.planes.map((p) => (
              <div key={p.id} className="flex items-center justify-between px-2.5 py-1.5 bg-white">
                <span className="font-medium text-ink-900">
                  {p.nombre} <span className="text-ink-500 font-mono">({p.bajada_mbps}M/{p.subida_mbps}M)</span>
                </span>
                <span className="font-mono font-semibold text-ink-900 tabular">
                  ${Number(p.precio).toFixed(2)}
                </span>
              </div>
            ))}
          </div>
        </div>
      );
    }

    return null;
  };

  if (!abierto) return null;

  return (
    <div
      className="fixed top-16 left-3 right-3 sm:left-auto sm:right-6 z-50 sm:w-[400px] h-[540px] max-h-[calc(100vh-5rem)] bg-white rounded-xl shadow-lg border border-ink-200 flex flex-col overflow-hidden animate-scale-in"
      style={{ willChange: 'transform' }}
    >
          {/* Cabecera sobria */}
          <div className="bg-white px-4 py-3 flex items-center justify-between border-b border-ink-200 shrink-0">
            <div className="min-w-0">
              <h4 className="text-[13px] font-semibold text-ink-900 tracking-tight truncate">
                Asistente
              </h4>
              <p className="text-[11px] text-ink-500 truncate">
                Consultas y operaciones
              </p>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                onClick={limpiarChat}
                className="grid h-7 w-7 place-items-center rounded-md text-ink-400 hover:text-ink-700 hover:bg-ink-100 transition-colors cursor-pointer"
                title="Reiniciar conversación"
                aria-label="Reiniciar conversación"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => onClose?.()}
                className="grid h-7 w-7 place-items-center rounded-md text-ink-400 hover:text-ink-700 hover:bg-ink-100 transition-colors cursor-pointer"
                title="Cerrar"
                aria-label="Cerrar"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Historial de mensajes */}
          <div
            ref={scrollAreaRef}
            className="flex-1 overflow-y-auto px-4 py-4 space-y-4 bg-white"
          >
            {mensajes.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${m.rol === 'usuario' ? 'items-end' : 'items-start'}`}
              >
                {m.rol === 'usuario' ? (
                  <div className="max-w-[85%] space-y-1 flex flex-col items-end">
                    <div className="rounded-lg bg-ink-100 border border-ink-200/70 px-3 py-2 text-[12.5px] leading-relaxed text-ink-900">
                      <p className="whitespace-pre-line">{m.texto}</p>
                    </div>
                    <span className="text-[10px] font-mono text-ink-400 tabular px-0.5">
                      {m.timestamp}
                    </span>
                  </div>
                ) : m.esError ? (
                  <div className="w-full space-y-1">
                    <div className="rounded-lg border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-red-800">
                      <p className="whitespace-pre-line">{m.texto}</p>
                    </div>
                    <span className="text-[10px] font-mono text-ink-400 tabular block">
                      {m.timestamp}
                    </span>
                  </div>
                ) : (
                  <div className="w-full space-y-1.5 text-[12.5px] leading-relaxed text-ink-800">
                    <FormateadorMarkdown texto={m.texto} />
                    {m.tarjetas && m.tarjetas.map((t, idx) => renderTarjeta(t, idx))}
                    <span className="text-[10px] font-mono text-ink-400 tabular block pt-0.5">
                      {m.timestamp}
                    </span>
                  </div>
                )}
              </div>
            ))}

            {enviando && (
              <div className="flex items-center gap-2 text-xs text-ink-500 py-1">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-ink-400 shrink-0" />
                <span>Procesando...</span>
              </div>
            )}
          </div>

          {/* Entrada de mensaje */}
          <div className="border-t border-ink-200 bg-white p-3 shrink-0">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                enviarInstruccion();
              }}
              className="flex items-end gap-2 rounded-lg border border-ink-200 bg-white px-2.5 py-1.5 focus-within:border-ink-400 transition-colors"
            >
              <textarea
                ref={inputRef}
                rows={1}
                value={inputMensaje}
                onChange={(e) => setInputMensaje(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    enviarInstruccion();
                  }
                }}
                placeholder="Escribe una consulta o instrucción..."
                className="flex-1 resize-none bg-transparent px-1 py-1 text-xs text-ink-900 placeholder:text-ink-400 focus:outline-none min-w-0 max-h-24"
                disabled={enviando}
              />
              <button
                type="submit"
                disabled={enviando || !inputMensaje.trim()}
                className={`grid h-7 w-7 place-items-center rounded-md transition-colors shrink-0 ${
                  enviando || !inputMensaje.trim()
                    ? 'bg-ink-100 text-ink-400 cursor-not-allowed'
                    : 'bg-side-900 hover:bg-side-800 text-white cursor-pointer'
                }`}
                title="Enviar"
                aria-label="Enviar"
              >
                <ArrowUp className="w-3.5 h-3.5" />
              </button>
            </form>
          </div>
    </div>
  );
}
