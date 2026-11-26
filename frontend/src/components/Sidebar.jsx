import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import { NavLink, Link, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  Wifi,
  CreditCard,
  Package,
  Wrench,
  Network,
  Settings,
  ShoppingBag,
  UserRound,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const gruposNav = [
  {
    titulo: 'Operación',
    items: [
      { name: 'Dashboard', path: '/', icon: LayoutDashboard, prefixes: [] },
      { name: 'Clientes', path: '/clientes', icon: Users, prefixes: ['/clientes'] },
      { name: 'Planes', path: '/planes', icon: Wifi, prefixes: ['/planes'] },
      { name: 'Cobranza', path: '/cobranza', icon: CreditCard, prefixes: ['/cobranza'] },
      { name: 'Caja Mostrador', path: '/ventas', icon: ShoppingBag, prefixes: ['/ventas'] },
      {
        name: 'Tickets e Instalaciones',
        path: '/tickets',
        icon: Wrench,
        prefixes: ['/tickets', '/instalaciones'],
      },
    ],
  },
  {
    titulo: 'Red e Inventario',
    items: [
      {
        name: 'Red y MikroTik',
        path: '/mikrotik',
        icon: Network,
        prefixes: ['/mikrotik', '/topologia', '/routers'],
      },
      { name: 'Inventario', path: '/inventario', icon: Package, prefixes: ['/inventario'] },
    ],
  },
  {
    titulo: 'Sistema',
    items: [
      {
        name: 'Configuración',
        path: '/configuracion',
        icon: Settings,
        adminOnly: true,
        prefixes: ['/configuracion', '/respaldos-bd', '/agente', '/usuarios', '/logs'],
      },
    ],
  },
];

export default function Sidebar({
  mobileOpen,
  onClose,
  collapsed = false,
  onToggleCollapse,
}) {
  const { user } = useAuth();
  const location = useLocation();
  const [tooltip, setTooltip] = useState(null);

  const handleNavClick = () => {
    setTooltip(null);
    if (onClose) onClose();
  };

  const esItemActivo = (item) => {
    const pathname = location.pathname;
    if (item.path === '/') return pathname === '/';
    if (pathname === '/caja') {
      return location.state?.tab === 'ventas_pos'
        ? item.path === '/ventas'
        : item.path === '/cobranza';
    }
    return item.prefixes.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  };

  const mostrarTooltip = (e, label) => {
    if (!collapsed) return;
    const rect = e.currentTarget.getBoundingClientRect();
    setTooltip({
      label,
      top: rect.top + rect.height / 2,
    });
  };

  const nombreUsuario = user?.nombre || user?.nombre_usuario || 'Operador';
  const rolTexto =
    user?.nombre_rol ||
    (user?.rol_id === 1
      ? 'Administrador'
      : user?.rol_id === 2
      ? 'Técnico'
      : user?.rol_id === 3
      ? 'Caja'
      : 'Personal');

  return (
    <>
      {mobileOpen && (
        <div
          onClick={onClose}
          className="fixed inset-0 z-40 bg-ink-950/60 transition-opacity lg:hidden"
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed left-0 top-0 z-50 flex h-screen w-60 flex-col bg-side-900 text-side-300 transition-[width,transform] duration-200 ease-out lg:translate-x-0 ${
          collapsed ? 'lg:w-[88px]' : 'lg:w-60'
        } ${mobileOpen ? 'translate-x-0 shadow-2xl' : '-translate-x-full'}`}
      >
        {/* Cabecera institucional azul marino con isotipo TSEE */}
        <div
          className={`h-14 shrink-0 bg-side-900 border-b border-white/[0.08] flex items-center px-4 ${
            collapsed ? 'lg:justify-center lg:px-0' : 'justify-between'
          }`}
        >
          <Link
            to="/"
            onClick={handleNavClick}
            onMouseEnter={(e) => mostrarTooltip(e, 'Tecno Service Eben-Ezer')}
            onMouseLeave={() => setTooltip(null)}
            className="flex items-center gap-2.5 min-w-0 select-none py-1 group"
            title={collapsed ? undefined : 'Tecno Service Eben-Ezer'}
          >
            <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white p-1 shadow-2xs">
              <img
                src="/logo-tsee.png"
                alt="TSEE"
                className="h-full w-full object-contain"
              />
            </div>

            <div className={`flex flex-col justify-center min-w-0 ${collapsed ? 'lg:hidden' : ''}`}>
              <span className="text-[13px] font-bold tracking-[0.03em] text-white group-hover:text-brand-300 transition-colors leading-tight truncate">
                TECNO SERVICE
              </span>
              <span className="text-[11px] font-medium tracking-[0.02em] text-side-400 leading-tight truncate">
                Eben-Ezer
              </span>
            </div>
          </Link>

          {/* En móvil: botón cerrar drawer */}
          <button
            type="button"
            onClick={onClose}
            className="grid h-8 w-8 place-items-center rounded-lg text-side-400 hover:bg-side-800 hover:text-white lg:hidden cursor-pointer shrink-0 ml-1"
            aria-label="Cerrar navegación"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Módulos de navegación */}
        <nav className="flex-1 space-y-5 overflow-y-auto overflow-x-hidden px-3 py-5 text-side-300">
          {gruposNav.map((grupo, gIdx) => {
            const visibles = grupo.items.filter(
              (item) => !item.adminOnly || !user?.rol_id || user.rol_id === 1
            );
            if (visibles.length === 0) return null;
            return (
              <div key={grupo.titulo} className="space-y-1.5">
                <p
                  className={`px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-side-500 ${
                    collapsed ? 'lg:hidden' : ''
                  }`}
                >
                  {grupo.titulo}
                </p>
                {collapsed && gIdx > 0 && (
                  <div
                    aria-hidden="true"
                    className="hidden lg:block mx-auto mb-2 h-px w-8 bg-white/[0.08]"
                  />
                )}

                {visibles.map((item) => {
                  const Icon = item.icon;
                  const activo = esItemActivo(item);
                  return (
                    <NavLink
                      key={item.name}
                      to={item.path}
                      end={item.path === '/'}
                      onClick={handleNavClick}
                      onMouseEnter={(e) => mostrarTooltip(e, item.name)}
                      onMouseLeave={() => setTooltip(null)}
                      onFocus={(e) => mostrarTooltip(e, item.name)}
                      onBlur={() => setTooltip(null)}
                      aria-label={collapsed ? item.name : undefined}
                      className={() =>
                        `relative flex h-10 items-center gap-3 rounded-lg px-3 text-[13px] transition-colors ${
                          collapsed ? 'lg:justify-center lg:px-0' : ''
                        } ${
                          activo
                            ? 'bg-white/[0.08] font-semibold text-white before:absolute before:left-0 before:top-1/2 before:h-5 before:w-[3px] before:-translate-y-1/2 before:rounded-r before:bg-brand-400'
                            : 'font-medium text-side-400 hover:bg-white/[0.05] hover:text-white'
                        }`
                      }
                    >
                      <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
                      <span className={`truncate ${collapsed ? 'lg:hidden' : ''}`}>
                        {item.name}
                      </span>
                    </NavLink>
                  );
                })}
              </div>
            );
          })}
        </nav>

        {/* Pie institucional de sesión en #0a1526 (bg-side-950) */}
        <div className="shrink-0 bg-side-950 border-t border-white/[0.08] px-3 py-2.5">
          <div
            className={`flex items-center gap-2 ${
              collapsed ? 'lg:flex-col lg:justify-center lg:gap-1.5' : 'justify-between'
            }`}
          >
            <Link
              to="/perfil"
              onClick={handleNavClick}
              onMouseEnter={(e) => mostrarTooltip(e, `${nombreUsuario} · ${rolTexto}`)}
              onMouseLeave={() => setTooltip(null)}
              className={`flex items-center gap-2.5 min-w-0 rounded-lg p-1.5 hover:bg-white/[0.06] transition-colors ${
                collapsed ? 'lg:justify-center' : 'flex-1'
              }`}
              title={collapsed ? undefined : 'Ver perfil de usuario'}
            >
              <div className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-white/[0.08] text-side-300">
                <UserRound className="h-4 w-4" strokeWidth={1.75} />
              </div>
              <div className={`min-w-0 leading-tight ${collapsed ? 'lg:hidden' : ''}`}>
                <p className="truncate text-xs font-semibold text-white">{nombreUsuario}</p>
                <p className="truncate text-[10px] font-medium text-side-400">{rolTexto}</p>
              </div>
            </Link>

            {onToggleCollapse && (
              <button
                type="button"
                onClick={() => {
                  setTooltip(null);
                  onToggleCollapse();
                }}
                onMouseEnter={(e) =>
                  mostrarTooltip(e, collapsed ? 'Expandir menú' : 'Contraer menú')
                }
                onMouseLeave={() => setTooltip(null)}
                className="hidden lg:grid h-8 w-8 shrink-0 place-items-center rounded-lg text-side-400 hover:bg-white/[0.08] hover:text-white transition-colors cursor-pointer"
                aria-label={collapsed ? 'Expandir menú lateral' : 'Contraer menú lateral'}
                title={collapsed ? undefined : 'Contraer menú lateral'}
              >
                {collapsed ? (
                  <PanelLeftOpen className="h-4 w-4" strokeWidth={1.75} />
                ) : (
                  <PanelLeftClose className="h-4 w-4" strokeWidth={1.75} />
                )}
              </button>
            )}
          </div>
        </div>
      </aside>

      {/* Tooltip flotante en escritorio cuando el sidebar está en modo compacto (88px) */}
      {collapsed &&
        tooltip &&
        createPortal(
          <div
            role="tooltip"
            style={{ top: `${tooltip.top}px` }}
            className="fixed left-[98px] -translate-y-1/2 z-[70] hidden lg:block pointer-events-none rounded-lg border border-white/10 bg-side-950 px-2.5 py-1.5 text-xs font-medium text-white shadow-[var(--shadow-float)] whitespace-nowrap animate-fade-in"
          >
            {tooltip.label}
          </div>,
          document.body
        )}
    </>
  );
}
