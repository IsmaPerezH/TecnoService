// Vista pública de aviso de suspensión mostrada a clientes con corte activo.
import React, { useState, useEffect } from 'react';
import api from '../services/api';
import {
  CreditCard,
  Phone,
  Copy,
  Check,
  Search,
  ExternalLink,
  MessageCircle,
  ShieldAlert,
} from 'lucide-react';
import { Skeleton } from '../components/ui';

// Muestra el saldo pendiente, datos bancarios y acceso a soporte por WhatsApp.
export default function AvisoCorte() {
  const [data, setData] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');
  const [identificadorManual, setIdentificadorManual] = useState('');
  const [buscando, setBuscando] = useState(false);
  const [clabeCopiada, setClabeCopiada] = useState(false);

  // Identifica al cliente por IP o por búsqueda manual de teléfono o ID.
  const cargarEstadoSuspension = async (idManual = null) => {
    setCargando(!idManual);
    if (idManual) setBuscando(true);
    setError('');

    try {
      const url = idManual
        ? `/portal/aviso-corte/identificar?identificador=${encodeURIComponent(idManual)}`
        : '/portal/aviso-corte/identificar';

      const res = await api.get(url);
      setData(res.data);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          'No se pudo consultar el estado de la cuenta.'
      );
    } finally {
      setCargando(false);
      setBuscando(false);
    }
  };

  useEffect(() => {
    let activo = true;
    queueMicrotask(() => {
      if (activo) cargarEstadoSuspension();
    });
    return () => {
      activo = false;
    };
  }, []);

  const copiarClabe = (clabe) => {
    if (!clabe) return;
    navigator.clipboard.writeText(clabe.replace(/\s+/g, ''));
    setClabeCopiada(true);
    setTimeout(() => setClabeCopiada(false), 2000);
  };

  // Abre WhatsApp con un mensaje listo para enviar el comprobante de pago.
  const abrirWhatsAppPago = () => {
    if (!data) return;
    const telefono = data.whatsapp_soporte || '9531281949';
    const mensaje = encodeURIComponent(
      data.mensaje_whatsapp ||
        `Hola Tecno Service Eben-Ezer, envío comprobante de pago del teléfono ${data.telefono || ''}.`
    );
    window.open(`https://wa.me/52${telefono}?text=${mensaje}`, '_blank');
  };

  return (
    <div className="min-h-screen bg-[#f6f6f7] text-ink-900 flex flex-col font-sans antialiased">
      <header className="bg-side-900 text-white border-b border-white/10">
        <div className="max-w-2xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white p-1">
              <img
                src="/logo-tsee.png"
                alt="Tecno Service Eben-Ezer"
                className="h-full w-full object-contain"
              />
            </div>
            <span className="text-[13px] font-semibold tracking-tight text-white">
              Tecno Service Eben-Ezer
            </span>
          </div>

          <a
            href="/portal"
            className="inline-flex items-center gap-1.5 py-1.5 px-3 rounded-lg text-xs font-medium text-white bg-white/[0.08] hover:bg-white/[0.14] border border-white/10 transition-colors"
          >
            <span>Mi cuenta</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </header>

      <main className="flex-1 max-w-2xl w-full mx-auto px-4 sm:px-6 py-8 flex flex-col justify-center">
        {cargando ? (
          <div role="status" aria-label="Verificando servicio" className="card overflow-hidden">
            <div className="border-b border-ink-200 bg-ink-50 px-5 py-4 flex items-center gap-3">
              <Skeleton className="h-9 w-9 shrink-0 rounded-lg" />
              <div className="space-y-1.5">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-3 w-32" />
              </div>
            </div>
            <div className="p-5 space-y-5">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                {Array.from({ length: 4 }).map((_, idx) => (
                  <div key={idx} className="p-3 rounded-lg bg-ink-50 border border-ink-200 space-y-1.5">
                    <Skeleton className="h-2.5 w-16" />
                    <Skeleton className="h-3.5 w-24" />
                  </div>
                ))}
              </div>
              <div className="p-4 rounded-lg bg-ink-50 border border-ink-200 space-y-3">
                <div className="flex items-center justify-between">
                  <Skeleton className="h-3.5 w-40" />
                  <Skeleton className="h-3 w-28" />
                </div>
                <div className="flex items-center justify-between bg-white px-3 py-2.5 rounded-lg border border-ink-200">
                  <div className="space-y-1.5">
                    <Skeleton className="h-2.5 w-12" />
                    <Skeleton className="h-4 w-44" />
                  </div>
                  <Skeleton className="h-8 w-20 rounded-lg" />
                </div>
              </div>
              <div className="flex flex-col sm:flex-row gap-2.5">
                <Skeleton className="h-10 flex-1 rounded-lg" />
                <Skeleton className="h-10 w-36 rounded-lg" />
              </div>
            </div>
          </div>
        ) : (
          <div className="card overflow-hidden">
            {/* Encabezado de corte */}
            <div className="border-b border-red-200 bg-red-50 px-5 py-4 flex items-center gap-3">
              <div className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-white border border-red-200 text-red-600">
                <ShieldAlert className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-base font-semibold text-ink-900">
                  Servicio suspendido
                </h1>
                <p className="text-xs text-red-700">
                  Saldo pendiente de pago
                </p>
              </div>
            </div>

            <div className="p-5 space-y-5">
              {data?.cliente_id ? (
                <div className="space-y-2.5">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    <div className="p-3 rounded-lg bg-ink-50 border border-ink-200">
                      <span className="text-[11px] text-ink-500 block">Cliente</span>
                      <span className="text-xs font-semibold text-ink-900 truncate block">
                        #{data.cliente_id} · {data.nombre_completo}
                      </span>
                    </div>
                    <div className="p-3 rounded-lg bg-ink-50 border border-ink-200">
                      <span className="text-[11px] text-ink-500 block">Plan</span>
                      <span className="text-xs font-semibold text-ink-900 truncate block">
                        {data.plan_nombre}
                      </span>
                    </div>
                    <div className="p-3 rounded-lg bg-ink-50 border border-ink-200">
                      <span className="text-[11px] text-ink-500 block">Vencimiento</span>
                      <span className="text-xs font-semibold text-amber-700 font-mono tabular">
                        {data.fecha_vencimiento || 'Vencido'}
                      </span>
                    </div>
                    <div className="p-3 rounded-lg bg-red-50 border border-red-200">
                      <span className="text-[11px] text-red-700 block">Total a pagar</span>
                      <span className="text-sm font-bold text-red-700 font-mono tabular">
                        ${parseFloat(data.monto_a_pagar || 0).toFixed(2)}
                      </span>
                    </div>
                  </div>
                  {!data.identificado_por_ip && (
                    <div className="text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setIdentificadorManual('');
                          setData((prev) => (prev ? { ...prev, cliente_id: null } : null));
                        }}
                        className="text-[11px] text-brand-600 hover:text-brand-800 font-medium cursor-pointer"
                      >
                        Consultar otro teléfono
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (identificadorManual.trim()) cargarEstadoSuspension(identificadorManual.trim());
                  }}
                  className="space-y-2"
                >
                  <div className="flex gap-2">
                    <div className="relative flex-1">
                      <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-ink-400" />
                      <input
                        type="text"
                        placeholder="Teléfono registrado (10 dígitos)"
                        value={identificadorManual}
                        onChange={(e) => setIdentificadorManual(e.target.value)}
                        className="input pl-9 text-xs font-mono tabular"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={buscando}
                      className="btn btn-primary text-xs px-4"
                    >
                      {buscando ? '...' : 'Consultar'}
                    </button>
                  </div>
                  {error && (
                    <p className="text-xs text-red-700 bg-red-50 p-2.5 rounded-lg border border-red-200">
                      {error}
                    </p>
                  )}
                </form>
              )}

              {/* Datos SPEI */}
              {data?.datos_bancarios && (
                <div className="p-4 rounded-lg bg-ink-50 border border-ink-200 space-y-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-ink-900 flex items-center gap-1.5">
                      <CreditCard className="h-3.5 w-3.5 text-ink-400" />
                      Transferencia SPEI · {data.datos_bancarios.banco}
                    </span>
                    <span className="text-ink-600">{data.datos_bancarios.titular}</span>
                  </div>

                  <div className="flex items-center justify-between bg-white px-3 py-2.5 rounded-lg border border-ink-200">
                    <div>
                      <span className="text-[11px] text-ink-500 block">CLABE</span>
                      <span className="font-mono tabular text-sm font-bold text-ink-900">
                        {data.datos_bancarios.clabe}
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => copiarClabe(data.datos_bancarios.clabe)}
                      className="btn btn-secondary text-xs py-1.5 px-3"
                    >
                      {clabeCopiada ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                          <span className="text-emerald-700">Copiada</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          <span>Copiar</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              )}

              {/* Botones de acción */}
              <div className="flex flex-col sm:flex-row gap-2.5">
                <button
                  type="button"
                  onClick={abrirWhatsAppPago}
                  className="btn btn-success flex-1 py-2.5 text-xs font-semibold"
                >
                  <MessageCircle className="h-4 w-4" />
                  <span>Enviar comprobante por WhatsApp</span>
                </button>

                <a
                  href={`tel:${data?.whatsapp_soporte || '9531281949'}`}
                  className="btn btn-secondary py-2.5 px-4 text-xs"
                >
                  <Phone className="h-4 w-4" />
                  <span>953 128 1949</span>
                </a>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
