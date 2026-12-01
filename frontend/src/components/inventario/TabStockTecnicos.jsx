// Vista del inventario que lleva cada tecnico en campo.
import React, { useMemo } from 'react';
import { Truck, Plus, RotateCcw } from 'lucide-react';
import { EmptyState, Skeleton, SkeletonTableRows } from '../ui';

const CATEGORIA_LABEL = {
  antena: 'Antena',
  router: 'Router',
  switch: 'Switch',
  cable: 'Cable',
  conector: 'Conector',
  fuente: 'Fuente PoE',
  accesorio: 'Accesorio',
  papeleria: 'Papelería',
  computo: 'Cómputo',
  otro: 'Otro',
};

const fmtMoneda = (n) =>
  Number(n || 0).toLocaleString('es-MX', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

// Agrupa y muestra el inventario asignado a cada técnico con filtros y botones de carga o devolución.
export default function TabStockTecnicos({
  stockTecnicos = [],
  tecnicos = [],
  cargando = false,
  buscar = '',
  onBuscarChange,
  filtroTecnico = 'todos',
  onFiltroTecnicoChange,
  onCargarMaterial,
  onDevolverMaterial,
}) {
  const grupos = useMemo(() => {
    const term = buscar.toLowerCase().trim();
    const mapa = new Map();

    for (const item of stockTecnicos) {
      if (filtroTecnico !== 'todos' && String(item.tecnico_id) !== String(filtroTecnico)) {
        continue;
      }
      const coincide =
        !term ||
        item.nombre_tecnico?.toLowerCase().includes(term) ||
        item.nombre_producto?.toLowerCase().includes(term) ||
        item.modelo_producto?.toLowerCase().includes(term);

      if (!coincide) continue;

      if (!mapa.has(item.tecnico_id)) {
        mapa.set(item.tecnico_id, {
          tecnico_id: item.tecnico_id,
          nombre_tecnico: item.nombre_tecnico,
          items: [],
          total_valor: 0,
        });
      }
      const grupo = mapa.get(item.tecnico_id);
      grupo.items.push(item);
      grupo.total_valor += parseFloat(item.valor_estimado || 0);
    }

    return Array.from(mapa.values());
  }, [stockTecnicos, buscar, filtroTecnico]);

  const totalResguardo = useMemo(
    () => grupos.reduce((acc, g) => acc + g.total_valor, 0),
    [grupos]
  );

  return (
    <div className="space-y-4">
      <div className="card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 flex-1">
          <input
            type="text"
            placeholder="Buscar por técnico, equipo o modelo..."
            value={buscar}
            onChange={(e) => onBuscarChange(e.target.value)}
            className="input text-xs py-1.5 sm:max-w-xs"
          />
          <select
            value={filtroTecnico}
            onChange={(e) => onFiltroTecnicoChange(e.target.value)}
            className="input text-xs py-1.5 bg-white sm:w-56 cursor-pointer"
          >
            <option value="todos">Todos los técnicos</option>
            {tecnicos.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre_completo || t.nombre_usuario}
              </option>
            ))}
          </select>
        </div>

        <div className="text-xs text-ink-600 tabular flex items-center gap-4 shrink-0">
          <span>
            Unidades con stock: <strong className="text-ink-900">{grupos.length}</strong>
          </span>
          <span>
            Valor en camioneta:{' '}
            <strong className="text-ink-900 font-semibold">${fmtMoneda(totalResguardo)}</strong>
          </span>
        </div>
      </div>

      {cargando ? (
        <div role="status" aria-label="Cargando stock de técnicos" className="space-y-4">
          {Array.from({ length: 2 }).map((_, idx) => (
            <div key={idx} className="card overflow-hidden">
              <div className="px-4 py-3 bg-ink-50/70 border-b border-ink-200 flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1.5">
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="h-3 w-52" />
                </div>
                <div className="flex items-center gap-2">
                  <Skeleton className="h-8 w-32 rounded-lg" />
                  <Skeleton className="h-8 w-36 rounded-lg" />
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-ink-200 bg-white text-[12px] font-medium text-ink-500">
                    <tr>
                      <th className="px-4 py-2.5">Producto</th>
                      <th className="px-3 py-2.5">Categoría</th>
                      <th className="px-3 py-2.5 text-right">En camioneta</th>
                      <th className="px-3 py-2.5 text-right">Costo total</th>
                      <th className="px-4 py-2.5 text-right w-28">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100 bg-white">
                    <SkeletonTableRows
                      rows={3}
                      columns={[
                        { type: 'title-sub', tdClass: 'px-4 py-3' },
                        { type: 'text', width: 'w-20', tdClass: 'px-3 py-3' },
                        { type: 'price-right', align: 'right', tdClass: 'px-3 py-3' },
                        { type: 'price-right', align: 'right', tdClass: 'px-3 py-3' },
                        { type: 'actions-1', align: 'right', tdClass: 'px-4 py-3' },
                      ]}
                    />
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      ) : grupos.length === 0 ? (
        <div className="card py-12">
          <EmptyState
            icon={Truck}
            title="Sin material asignado en camionetas"
            description="Carga antenas, routers o bobinas a la unidad de un técnico para descontarlos automáticamente al instalar."
          />
        </div>
      ) : (
        <div className="space-y-4">
          {grupos.map((g) => (
            <div key={g.tecnico_id} className="card overflow-hidden">
              <div className="px-4 py-3 bg-ink-50/70 border-b border-ink-200 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-ink-900">{g.nombre_tecnico}</h3>
                  <p className="text-[11px] text-ink-500 tabular">
                    {g.items.length} artículos en resguardo &middot; Costo estimado: $
                    {fmtMoneda(g.total_valor)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onCargarMaterial(g.tecnico_id)}
                    className="btn btn-secondary text-xs py-1.5 px-2.5 inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Cargar material</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDevolverMaterial(g.tecnico_id, g.items)}
                    className="btn btn-secondary text-xs py-1.5 px-2.5 inline-flex items-center gap-1.5 cursor-pointer"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Devolver a bodega</span>
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-ink-200 bg-white text-[12px] font-medium text-ink-500">
                    <tr>
                      <th className="px-4 py-2.5">Producto</th>
                      <th className="px-3 py-2.5">Categoría</th>
                      <th className="px-3 py-2.5 text-right">En camioneta</th>
                      <th className="px-3 py-2.5 text-right">Costo total</th>
                      <th className="px-4 py-2.5 text-right w-28">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-100 bg-white">
                    {g.items.map((item) => (
                      <tr key={item.id} className="hover:bg-ink-50/50">
                        <td className="px-4 py-2.5">
                          <span className="font-medium text-ink-900 block">
                            {item.nombre_producto}
                          </span>
                          {item.modelo_producto && (
                            <span className="text-[11px] text-ink-500 font-mono">
                              {item.modelo_producto}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-ink-600">
                          {CATEGORIA_LABEL[item.categoria] || item.categoria}
                        </td>
                        <td className="px-3 py-2.5 text-right font-semibold text-ink-900 tabular">
                          {parseFloat(item.cantidad)} {item.unidad_medida}
                        </td>
                        <td className="px-3 py-2.5 text-right text-ink-600 tabular">
                          ${fmtMoneda(item.valor_estimado)}
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => onDevolverMaterial(g.tecnico_id, [item])}
                            className="text-xs font-medium text-ink-600 hover:text-ink-900 underline cursor-pointer"
                          >
                            Devolver
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
