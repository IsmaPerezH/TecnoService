// Pantalla mostrada cuando una ruta no existe.
import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, LayoutDashboard, FileQuestion } from 'lucide-react';

// Página de error 404 con botones para regresar o ir al inicio.
export default function NotFound() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-[#f6f6f7] flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-xl border border-ink-200 bg-white p-8 text-center shadow-xs">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-ink-100 text-ink-500 mb-5">
          <FileQuestion className="h-7 w-7" strokeWidth={1.75} />
        </div>

        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-ink-400">
          Error 404
        </p>

        <h1 className="mt-2 text-xl font-bold tracking-tight text-ink-900">
          Página no encontrada
        </h1>

        <p className="mt-2 text-xs text-ink-500 leading-relaxed">
          La dirección a la que intentas acceder no existe, fue movida o no está disponible en el sistema.
        </p>

        <div className="mt-6 flex flex-col sm:flex-row items-center justify-center gap-3">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="btn btn-secondary w-full sm:w-auto text-xs flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Volver atrás</span>
          </button>

          <Link
            to="/"
            className="btn btn-primary w-full sm:w-auto text-xs flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <LayoutDashboard className="h-3.5 w-3.5" />
            <span>Ir al Dashboard</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
