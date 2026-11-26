import React, { useState, useEffect, useId } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Info,
  AlertTriangle,
  ChevronRight,
  Search,
  X,
} from 'lucide-react';

export function PageHeader({ title, actions, badge, icon: Icon }) {
  return (
    <div className="flex flex-col gap-4 border-b border-ink-200 pb-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-2.5">
        {Icon && <Icon className="h-5 w-5 shrink-0 text-ink-500" strokeWidth={1.75} />}
        <h1 className="text-[22px] font-semibold leading-tight text-ink-900">{title}</h1>
        {badge}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-3">{actions}</div>}
    </div>
  );
}

export function PageTabs({ tabs = [], activeTab, onTabChange, className = '' }) {
  if (!tabs.length) return null;
  return (
    <div className={`flex items-center gap-1 border-b border-ink-200 overflow-x-auto ${className}`}>
      {tabs.map((tab) => {
        const Icon = tab.icon;
        const activa = activeTab === tab.id;
        return (
          <button
            key={tab.id}
            type="button"
            onClick={() => onTabChange?.(tab.id)}
            className={`px-4 py-2 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer flex items-center gap-2 ${
              activa
                ? 'border-brand-500 text-brand-600 font-semibold'
                : 'border-transparent text-ink-500 hover:text-ink-700'
            }`}
          >
            {Icon && <Icon className="w-3.5 h-3.5 shrink-0" />}
            <span>{tab.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function ActionButton({
  variant = 'primary',
  icon: Icon,
  children,
  onClick,
  to,
  type = 'button',
  disabled = false,
  title,
  className = '',
}) {
  const variantClass = {
    primary: 'btn-primary',
    secondary: 'btn-secondary',
    danger: 'btn-danger',
    success: 'btn-success',
    ghost: 'btn-ghost',
  }[variant] || 'btn-primary';

  const content = (
    <>
      {Icon && <Icon className="h-3.5 w-3.5 shrink-0" />}
      {children && <span>{children}</span>}
    </>
  );

  if (to) {
    return (
      <Link to={to} title={title} className={`btn ${variantClass} ${className}`}>
        {content}
      </Link>
    );
  }

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={`btn ${variantClass} ${className}`}
    >
      {content}
    </button>
  );
}

export function SearchInput({
  value,
  onChange,
  placeholder = 'Buscar...',
  className = 'w-full sm:max-w-xs',
}) {
  return (
    <div className={`relative ${className}`}>
      <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-400" />
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="input pl-8 pr-7 py-1.5 text-xs w-full h-9"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange('')}
          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700 cursor-pointer"
          title="Limpiar búsqueda"
          aria-label="Limpiar búsqueda"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}

export function FormField({
  id,
  label,
  required = false,
  hint,
  error,
  children,
  className = '',
  labelClassName = '',
}) {
  const autoId = useId();
  const fieldId = id || autoId;

  const renderedChildren =
    typeof children === 'function'
      ? children(fieldId)
      : React.isValidElement(children) && !children.props.id
      ? React.cloneElement(children, { id: fieldId })
      : children;

  return (
    <div className={className}>
      {label && (
        <label htmlFor={fieldId} className={`label ${labelClassName}`}>
          {label}
          {required && <span className="ml-0.5 text-red-500">*</span>}
        </label>
      )}
      {renderedChildren}
      {error ? (
        <p className="mt-1 text-[11px] font-medium text-red-600">{error}</p>
      ) : hint ? (
        <p className="mt-1 text-[11px] text-ink-500">{hint}</p>
      ) : null}
    </div>
  );
}

export function FilterPills({ options = [], value, onChange, className = '' }) {
  if (!options.length) return null;
  return (
    <div className={`inline-flex items-center gap-0.5 rounded-lg border border-ink-200 bg-ink-50 p-0.5 text-xs overflow-x-auto ${className}`}>
      {options.map((opt) => {
        const Icon = opt.icon;
        const activo = value === opt.id;
        return (
          <button
            key={opt.id}
            type="button"
            onClick={() => onChange?.(opt.id)}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium transition-colors whitespace-nowrap cursor-pointer ${
              activo
                ? 'bg-white text-ink-900 shadow-2xs font-semibold'
                : 'text-ink-600 hover:text-ink-900'
            }`}
          >
            {opt.dot && (
              <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${opt.dot}`} aria-hidden="true" />
            )}
            {Icon && <Icon className="h-3.5 w-3.5 shrink-0" />}
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function FilterChips({ options = [], value, onChange, className = '' }) {
  if (!options.length) return null;
  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      {options.map((opt) => {
        const optId = opt.id !== undefined ? opt.id : opt.valor;
        const Icon = opt.icon;
        const activo = value === optId;
        return (
          <button
            key={optId}
            type="button"
            onClick={() => onChange?.(optId)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors cursor-pointer ${
              activo
                ? 'border-brand-600 bg-brand-600 text-white font-semibold shadow-2xs'
                : 'border-ink-200 bg-white text-ink-700 hover:bg-ink-50 hover:text-ink-900'
            }`}
          >
            {opt.dot && (
              <span
                className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                  activo ? 'bg-white' : opt.dot
                }`}
                aria-hidden="true"
              />
            )}
            {Icon && <Icon className="h-3.5 w-3.5 shrink-0" />}
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function PanelHeader({
  title,
  icon: Icon,
  hint,
  actions,
  to,
  linkLabel = 'Ver',
  children,
  className = '',
}) {
  return (
    <div
      className={`flex items-center justify-between gap-3 border-b border-ink-100 pb-3 ${className}`}
    >
      <h2 className="flex min-w-0 items-center gap-2 text-sm font-semibold text-ink-900">
        {Icon && <Icon className="h-4 w-4 shrink-0 text-ink-500" strokeWidth={1.75} />}
        <span className="truncate">{title}</span>
        {children}
      </h2>

      <div className="flex shrink-0 items-center gap-2">
        {hint && <span className="hidden text-[11px] text-ink-500 sm:inline">{hint}</span>}
        {actions}
        {to && (
          <Link
            to={to}
            className="flex items-center gap-0.5 text-[12px] font-medium text-brand-600 hover:text-brand-700"
          >
            {linkLabel} <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>
    </div>
  );
}

export function TrendBadge({ value, label = '', decimals = 1 }) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return null;
  const sube = Number(value) >= 0;

  return (
    <span
      className={`inline-flex items-center gap-1 text-[12px] font-semibold ${
        sube ? 'text-emerald-700' : 'text-red-700'
      }`}
    >
      {sube ? '▲' : '▼'} {Math.abs(Number(value)).toFixed(decimals)}%{label ? ` ${label}` : ''}
    </span>
  );
}

export function Th({ children, align = 'left', className = '' }) {
  return (
    <th
      scope="col"
      className={`px-5 py-3 text-[12px] font-medium text-ink-500 ${
        align === 'right' ? 'text-right' : ''
      } ${className}`}
    >
      {children}
    </th>
  );
}

export function StatCard({
  label,
  title,
  value,
  hint,
  subtext,
  icon: Icon,
  tone = 'brand',
  dot,
  progress,
  trend,
  trendLabel,
  onClick,
  className = '',
}) {
  const displayLabel = label || title;
  const displayHint = hint || subtext;
  const bars = {
    brand: 'bg-brand-600',
    ok: 'bg-emerald-500',
    warn: 'bg-amber-500',
    bad: 'bg-red-500',
    ink: 'bg-ink-600',
  };
  const bar = bars[tone] || bars.brand;

  return (
    <div
      onClick={onClick}
      className={`card p-5 ${onClick ? 'cursor-pointer hover:border-ink-300 transition-all' : ''} ${className}`}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          {dot && <span className={`h-2 w-2 shrink-0 rounded-full ${dot}`} />}
          <p className="truncate text-[13px] font-medium text-ink-500">{displayLabel}</p>
        </div>
        {Icon && <Icon className="h-4 w-4 shrink-0 text-ink-400" strokeWidth={1.75} />}
      </div>

      <p className="tabular mt-3 text-[28px] font-semibold leading-none tracking-tight text-ink-900">
        {value}
      </p>

      {(displayHint || trend || trendLabel) && (
        <div className="mt-2 flex items-center gap-1.5 text-[12px]">
          {trend ? (
            <span
              className={`font-medium ${
                trend > 0 ? 'text-emerald-600' : trend < 0 ? 'text-red-600' : 'text-ink-500'
              }`}
            >
              {trend > 0 ? `+${trend}%` : `${trend}%`}
            </span>
          ) : null}
          {displayHint && <span className="truncate text-ink-500">{displayHint}</span>}
          {trendLabel && <span className="text-ink-500">{trendLabel}</span>}
        </div>
      )}

      {typeof progress === 'number' && (
        <div className="mt-4 flex items-center gap-2.5">
          <div className="h-1 flex-1 overflow-hidden rounded-full bg-ink-100">
            <div
              className={`h-full rounded-full transition-all duration-500 ${bar}`}
              style={{ width: `${Math.min(Math.max(progress, 0), 100)}%` }}
            />
          </div>
          <span className="tabular text-[11px] font-medium text-ink-500">{Math.round(progress)}%</span>
        </div>
      )}
    </div>
  );
}

export function MetricGauge({ label, value, percent, unit = '%', icon: Icon, dark = false }) {
  const numericPercent = typeof percent === 'number' ? percent : parseFloat(value) || 0;

  let colorClass = 'bg-emerald-500';
  let textClass = dark ? 'text-emerald-400' : 'text-emerald-600';
  if (numericPercent >= 85) {
    colorClass = 'bg-red-500';
    textClass = dark ? 'text-red-400' : 'text-red-600';
  } else if (numericPercent >= 65) {
    colorClass = 'bg-amber-500';
    textClass = dark ? 'text-amber-400' : 'text-amber-600';
  }

  return (
    <div className={dark ? 'rounded-xl bg-ink-900/60 p-3.5' : ''}>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {Icon && (
            <Icon className={`h-4 w-4 ${dark ? 'text-ink-400' : 'text-ink-500'}`} />
          )}
          <span className={`text-[11px] font-semibold uppercase tracking-wider ${dark ? 'text-ink-400' : 'text-ink-500'}`}>
            {label}
          </span>
        </div>
        <span className={`font-mono text-sm font-bold ${textClass}`}>
          {value !== undefined ? value : `${numericPercent}${unit}`}
        </span>
      </div>
      <div className={`mt-2.5 h-1.5 w-full overflow-hidden rounded-full ${dark ? 'bg-white/10' : 'bg-ink-200'}`}>
        <div
          className={`h-full rounded-full transition-all duration-500 ${colorClass}`}
          style={{ width: `${Math.min(Math.max(numericPercent, 0), 100)}%` }}
        />
      </div>
    </div>
  );
}

export function Badge({ children, tone = 'ink', className = '' }) {
  const tones = {
    ok: 'text-emerald-700',
    warn: 'text-amber-700',
    bad: 'text-red-700',
    brand: 'text-brand-700',
    ink: 'text-ink-700',
    purple: 'text-brand-700',
  };
  return (
    <span className={`inline-flex items-center gap-1 text-[12px] font-semibold ${tones[tone] || tones.ink} ${className}`}>
      {children}
    </span>
  );
}

export function SemaforoBadge({ semaforo, label, className = '' }) {
  const map = {
    verde: {
      cls: 'bg-emerald-50 text-emerald-800 border-emerald-200',
      dot: 'bg-emerald-600',
      text: 'Al corriente',
    },
    ambar: {
      cls: 'bg-amber-50 text-amber-800 border-amber-200',
      dot: 'bg-amber-500',
      text: 'En gracia',
    },
    amarillo: {
      cls: 'bg-amber-50 text-amber-800 border-amber-200',
      dot: 'bg-amber-500',
      text: 'En gracia',
    },
    rojo: {
      cls: 'bg-red-50 text-red-800 border-red-200',
      dot: 'bg-red-600',
      text: 'Suspendido',
    },
  };
  const cfg = map[semaforo] || {
    cls: 'bg-ink-50 text-ink-700 border-ink-200',
    dot: 'bg-ink-400',
    text: semaforo || 'Sin servicio',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold shrink-0 ${cfg.cls} ${className}`}
    >
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${cfg.dot}`} aria-hidden="true" />
      <span>{label || cfg.text}</span>
    </span>
  );
}

export function ClasificacionBadge({ clasificacion }) {
  if (!clasificacion) return null;
  const map = {
    bueno: {
      cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      text: 'Bueno',
      title: 'Solo notificación al vencer; no se corta automáticamente',
    },
    regular: {
      cls: 'bg-amber-50 text-amber-700 border-amber-200',
      text: 'Regular',
      title: 'Aplica prórroga bajo solicitud; corte tras 5 días',
    },
    malo: {
      cls: 'bg-red-50 text-red-700 border-red-200',
      text: 'Malo',
      title: 'Corte automático tras 5 días de vencimiento; sin prórroga',
    },
  };
  const cfg = map[String(clasificacion).toLowerCase()];
  if (!cfg) return null;
  return (
    <span
      title={cfg.title}
      className={`inline-flex items-center px-2 py-0.5 rounded-md border text-[10px] font-medium shrink-0 ${cfg.cls}`}
    >
      {cfg.text}
    </span>
  );
}

export function DataTableContainer({
  title,
  subtitle,
  count,
  search,
  searchValue,
  onSearchChange,
  searchPlaceholder = 'Buscar...',
  actions,
  filterTabs,
  activeFilter,
  onFilterChange,
  children,
  empty,
  loading,
  skeleton,
}) {
  const effectiveSearch = search !== undefined ? search : searchValue;
  return (
    <div className="card overflow-hidden">
      {(title || actions || effectiveSearch !== undefined) && (
        <div className="flex flex-col gap-3 border-b border-ink-100 p-4 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-4">
          <div>
            {title && (
              <div className="flex items-center gap-2">
                <h3 className="text-[15px] font-semibold text-ink-900">{title}</h3>
              </div>
            )}
            {subtitle && <p className="mt-0.5 text-[12px] text-ink-500">{subtitle}</p>}
          </div>

          <div className="flex flex-wrap items-center gap-2.5 w-full sm:w-auto">
            {effectiveSearch !== undefined && (
              <div className="relative w-full sm:w-auto sm:min-w-[220px]">
                <input
                  type="text"
                  value={effectiveSearch}
                  onChange={(e) => onSearchChange(e.target.value)}
                  placeholder={searchPlaceholder}
                  className="input py-1.5 pl-3 pr-8 text-[13px]"
                />
                {effectiveSearch && (
                  <button
                    onClick={() => onSearchChange('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-500 hover:text-ink-700"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            )}
            {actions}
          </div>
        </div>
      )}

      {filterTabs && filterTabs.length > 0 && (
        <div className="flex items-center gap-1.5 overflow-x-auto border-b border-ink-100 bg-ink-50/50 px-4 py-2 sm:px-6">
          {filterTabs.map((tab) => (
            <button
              key={tab.key}
              onClick={() => onFilterChange(tab.key)}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition-all cursor-pointer ${
                activeFilter === tab.key
                  ? 'bg-white text-brand-700 shadow-xs ring-1 ring-ink-200'
                  : 'text-ink-500 hover:bg-ink-100 hover:text-ink-800'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      )}

      {loading ? (
        skeleton || <SkeletonTable rows={6} cols={5} showHeader={true} />
      ) : count === 0 && empty ? (
        empty
      ) : (
        <div className="overflow-x-auto">{children}</div>
      )}
    </div>
  );
}

export function Skeleton({ className = '' }) {
  return <div aria-hidden="true" className={`skeleton rounded-md ${className}`} />;
}

export function SkeletonCard({ className = '' }) {
  return (
    <div
      role="status"
      aria-label="Cargando métrica"
      className={`card p-5 ${className}`}
    >
      <div className="flex items-center justify-between gap-2">
        <Skeleton className="h-3.5 w-28" />
        <Skeleton className="h-4 w-4 rounded" />
      </div>
      <Skeleton className="mt-2.5 h-7 w-24" />
      <div className="mt-2 flex items-center justify-between gap-2">
        <Skeleton className="h-3 w-24" />
        <Skeleton className="h-3 w-16" />
      </div>
    </div>
  );
}

const SKELETON_COL_WIDTHS = ['w-36', 'w-24', 'w-28', 'w-20', 'w-24', 'w-16', 'w-20'];

export function SkeletonTableRows({ rows = 6, columns = [] }) {
  const rowList = Array.from({ length: rows });

  const renderCellContent = (col, rIdx, cIdx) => {
    const cfg = typeof col === 'string' ? { type: col } : col || { type: 'text' };
    const altWidth = rIdx % 2 === 0;

    switch (cfg.type) {
      case 'title-sub':
        return (
          <div className="space-y-1.5">
            <Skeleton className={`h-3.5 ${altWidth ? 'w-40' : 'w-32'}`} />
            <Skeleton className={`h-2.5 ${altWidth ? 'w-28' : 'w-24'}`} />
          </div>
        );
      case 'title-badge':
        return (
          <div className="flex items-center gap-2">
            <Skeleton className={`h-3.5 ${altWidth ? 'w-40' : 'w-32'}`} />
            <Skeleton className="h-4 w-12 rounded" />
          </div>
        );
      case 'avatar-user':
        return (
          <div className="flex items-center gap-3">
            <Skeleton className="h-8 w-8 shrink-0 rounded-lg" />
            <div className="space-y-1.5">
              <Skeleton className={`h-3.5 ${altWidth ? 'w-36' : 'w-28'}`} />
              <Skeleton className="h-2.5 w-20" />
            </div>
          </div>
        );
      case 'mono':
        return <Skeleton className={`h-3.5 ${altWidth ? 'w-24' : 'w-20'}`} />;
      case 'mono-sm':
        return <Skeleton className="h-3.5 w-14" />;
      case 'badge':
        return <Skeleton className="h-5 w-20 rounded-md" />;
      case 'badge-center':
        return <Skeleton className="mx-auto h-5 w-20 rounded-md" />;
      case 'price-right':
        return <Skeleton className="ml-auto h-3.5 w-20" />;
      case 'actions-1':
        return (
          <div className="flex items-center justify-end">
            <Skeleton className="h-8 w-8 rounded-lg" />
          </div>
        );
      case 'actions-2':
        return (
          <div className="flex items-center justify-end gap-1.5">
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
          </div>
        );
      case 'actions-3':
        return (
          <div className="flex items-center justify-end gap-1.5">
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
          </div>
        );
      case 'actions-4':
        return (
          <div className="flex items-center justify-end gap-1.5">
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-8 w-8 rounded-lg" />
          </div>
        );
      default: {
        const w =
          cfg.width || SKELETON_COL_WIDTHS[(cIdx + (rIdx % 2)) % SKELETON_COL_WIDTHS.length];
        return <Skeleton className={`h-3.5 ${w} ${cfg.align === 'right' ? 'ml-auto' : ''}`} />;
      }
    }
  };

  return (
    <>
      {rowList.map((_, rIdx) => (
        <tr key={rIdx}>
          {columns.map((col, cIdx) => {
            const cfg = typeof col === 'string' ? { type: col } : col || {};
            return (
              <td
                key={cIdx}
                className={`${cfg.tdClass || 'px-5 py-3.5'} ${
                  cfg.align === 'right' ? 'text-right' : cfg.align === 'center' ? 'text-center' : ''
                }`}
              >
                {renderCellContent(col, rIdx, cIdx)}
              </td>
            );
          })}
        </tr>
      ))}
    </>
  );
}

export function SkeletonTable({
  rows = 6,
  cols = 5,
  showHeader = true,
  mobileCards = false,
  className = '',
}) {
  const rowList = Array.from({ length: rows });
  const colList = Array.from({ length: cols });

  return (
    <div role="status" aria-label="Cargando datos" className={className}>
      {mobileCards && (
        <div className="md:hidden divide-y divide-ink-100">
          {rowList.slice(0, Math.min(rows, 5)).map((_, rIdx) => (
            <div key={rIdx} className="p-4 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-1.5">
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="h-3 w-24" />
                </div>
                <Skeleton className="h-4 w-20" />
              </div>
              <div className="flex items-center justify-between gap-2 pt-1">
                <Skeleton className="h-3 w-28" />
                <Skeleton className="h-3.5 w-16" />
              </div>
            </div>
          ))}
        </div>
      )}

      <div className={mobileCards ? 'hidden md:block overflow-x-auto' : 'overflow-x-auto'}>
        <table className="w-full text-left border-collapse">
          {showHeader && (
            <thead>
              <tr className="border-b border-ink-200 bg-ink-50">
                {colList.map((_, cIdx) => (
                  <th
                    key={cIdx}
                    scope="col"
                    className={`px-5 py-3 ${cIdx === cols - 1 ? 'text-right' : ''}`}
                  >
                    <Skeleton
                      className={`h-3 w-20 ${cIdx === cols - 1 ? 'ml-auto' : ''}`}
                    />
                  </th>
                ))}
              </tr>
            </thead>
          )}
          <tbody className="divide-y divide-ink-100 bg-white">
            {rowList.map((_, rIdx) => (
              <tr key={rIdx}>
                {colList.map((_, cIdx) => {
                  const widthCls =
                    SKELETON_COL_WIDTHS[(cIdx + (rIdx % 2)) % SKELETON_COL_WIDTHS.length];
                  return (
                    <td
                      key={cIdx}
                      className={`px-5 py-3.5 ${cIdx === cols - 1 ? 'text-right' : ''}`}
                    >
                      <Skeleton
                        className={`h-3.5 ${widthCls} ${cIdx === cols - 1 ? 'ml-auto w-16' : ''}`}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      {Icon && (
        <div className="grid h-14 w-14 place-items-center rounded-xl bg-ink-100 text-ink-500 ring-4 ring-ink-50">
          <Icon className="h-6 w-6" />
        </div>
      )}
      <div>
        <p className="text-sm font-bold text-ink-800">{title}</p>
        {description && <p className="mt-1 text-[13px] text-ink-500 max-w-sm">{description}</p>}
      </div>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Spinner({ className = 'h-4 w-4' }) {
  return (
    <svg className={`animate-spin ${className}`} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-20" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-90" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  );
}

export function Modal({ open, onClose, title, subtitle, icon: Icon, children, footer, size = 'md' }) {
  const titleId = useId();

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && open) onClose?.();
    };
    if (open) {
      window.addEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'hidden';
    }
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = '';
    };
  }, [open, onClose]);

  if (!open) return null;

  const sizes = {
    sm: 'max-w-md',
    md: 'max-w-2xl',
    lg: 'max-w-3xl',
    xl: 'max-w-4xl',
    '2xl': 'max-w-5xl',
  };

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink-950/50 p-3 sm:p-6 transition-opacity">
      <div
        className="fixed inset-0"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        className={`animate-scale-in relative z-10 w-full ${sizes[size]} my-auto max-h-[90vh] flex flex-col rounded-xl bg-white shadow-lg border border-ink-200 overflow-hidden`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
      >
        <div className="flex items-start justify-between gap-3 border-b border-ink-200 px-4 py-3 sm:px-6 sm:py-4">
          <div className="flex items-center gap-3">
            {Icon && (
              <div className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-ink-200 bg-ink-50 text-ink-600">
                <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} />
              </div>
            )}
            <div>
              <h3 id={titleId} className="text-base font-semibold text-ink-900">{title}</h3>
              {subtitle && <p className="mt-0.5 text-[12px] text-ink-500">{subtitle}</p>}
            </div>
          </div>
          <button
            onClick={onClose}
            className="grid h-8 w-8 place-items-center rounded-lg text-ink-400 transition-all hover:bg-ink-100 hover:text-ink-700 cursor-pointer"
            aria-label="Cerrar modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 sm:px-6 sm:py-5">{children}</div>

        {footer && (
          <div className="flex flex-wrap items-center justify-end gap-3 border-t border-ink-100 bg-ink-50/70 px-4 py-3 sm:px-6 sm:py-3.5 rounded-b-xl">
            {footer}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}

function normalizarMensajeAlerta(message) {
  if (typeof message === 'string') return message;
  if (Array.isArray(message)) {
    return message
      .map((m) => (typeof m === 'object' && m !== null ? m.msg || JSON.stringify(m) : String(m)))
      .join(', ');
  }
  if (typeof message === 'object' && message !== null) {
    return message.msg || JSON.stringify(message);
  }
  return String(message || '');
}

const ALERT_STYLES = {
  success: {
    banner: 'border-emerald-200 bg-emerald-50/85 text-emerald-950',
    toastAccent: 'border-l-emerald-600',
    icon: CheckCircle2,
    iconColor: 'text-emerald-600',
    closeBtn: 'text-emerald-700/70 hover:text-emerald-950 hover:bg-emerald-100/70',
  },
  error: {
    banner: 'border-red-200 bg-red-50/85 text-red-950',
    toastAccent: 'border-l-red-600',
    icon: AlertCircle,
    iconColor: 'text-red-600',
    closeBtn: 'text-red-700/70 hover:text-red-950 hover:bg-red-100/70',
  },
  warning: {
    banner: 'border-amber-200 bg-amber-50/85 text-amber-950',
    toastAccent: 'border-l-amber-500',
    icon: AlertTriangle,
    iconColor: 'text-amber-600',
    closeBtn: 'text-amber-700/70 hover:text-amber-950 hover:bg-amber-100/70',
  },
  info: {
    banner: 'border-brand-200 bg-brand-50/85 text-ink-900',
    toastAccent: 'border-l-brand-600',
    icon: Info,
    iconColor: 'text-brand-600',
    closeBtn: 'text-ink-500 hover:text-ink-900 hover:bg-brand-100/60',
  },
};

export function AlertBanner({
  type = 'info',
  title,
  message,
  onDismiss,
  onClose,
  action,
  className = '',
}) {
  const textoMensaje = normalizarMensajeAlerta(message);
  const cerrarCallback = onDismiss || onClose;

  if (!textoMensaje) return null;

  const current = ALERT_STYLES[type] || ALERT_STYLES.info;
  const IconComponent = current.icon;

  return (
    <div
      role={type === 'error' ? 'alert' : 'status'}
      className={`flex items-start justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-xs animate-fade-in ${current.banner} ${className}`}
    >
      <div className="flex min-w-0 flex-1 items-start gap-2.5">
        <IconComponent className={`mt-0.5 h-4 w-4 shrink-0 ${current.iconColor}`} strokeWidth={1.75} />
        <div className="min-w-0 flex-1 leading-relaxed">
          {title && <p className="font-semibold">{title}</p>}
          <p className={`${title ? 'mt-0.5 opacity-90' : 'font-medium'} break-words`}>
            {textoMensaje}
          </p>
        </div>
      </div>

      {(action || cerrarCallback) && (
        <div className="flex shrink-0 items-center gap-2">
          {action}
          {cerrarCallback && (
            <button
              type="button"
              onClick={cerrarCallback}
              className={`grid h-6 w-6 place-items-center rounded-md transition-colors cursor-pointer ${current.closeBtn}`}
              aria-label="Cerrar aviso"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export function ToastNotification({
  type = 'success',
  title,
  message,
  onClose,
  onDismiss,
  duration = 4000,
  action,
}) {
  const [pausado, setPausado] = useState(false);
  const textoMensaje = normalizarMensajeAlerta(message);
  const cerrarCallback = onClose || onDismiss;

  useEffect(() => {
    if (!textoMensaje || !cerrarCallback || !duration || duration <= 0 || pausado) {
      return undefined;
    }
    const timer = setTimeout(() => {
      cerrarCallback();
    }, duration);
    return () => clearTimeout(timer);
  }, [textoMensaje, cerrarCallback, duration, pausado]);

  if (!textoMensaje) return null;

  const current = ALERT_STYLES[type] || ALERT_STYLES.info;
  const IconComponent = current.icon;

  return createPortal(
    <div
      role={type === 'error' ? 'alert' : 'status'}
      aria-live={type === 'error' ? 'assertive' : 'polite'}
      onMouseEnter={() => setPausado(true)}
      onMouseLeave={() => setPausado(false)}
      className="fixed bottom-5 right-5 z-[120] w-[calc(100vw-2.5rem)] max-w-sm pointer-events-auto animate-slide-in"
    >
      <div
        className={`flex items-start gap-3 rounded-xl border border-ink-200 border-l-[3px] ${current.toastAccent} bg-white p-3.5 shadow-[var(--shadow-float)]`}
      >
        <IconComponent className={`mt-0.5 h-4 w-4 shrink-0 ${current.iconColor}`} strokeWidth={1.75} />

        <div className="min-w-0 flex-1">
          {title && (
            <p className="text-xs font-semibold text-ink-900 leading-snug">{title}</p>
          )}
          <p
            className={`text-xs leading-relaxed break-words ${
              title ? 'mt-0.5 text-ink-600' : 'font-medium text-ink-900'
            }`}
          >
            {textoMensaje}
          </p>
          {action && <div className="mt-2">{action}</div>}
        </div>

        {cerrarCallback && (
          <button
            type="button"
            onClick={cerrarCallback}
            className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-ink-400 transition-colors hover:bg-ink-100 hover:text-ink-700 cursor-pointer"
            aria-label="Cerrar notificación"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    </div>,
    document.body
  );
}

export function ConfirmModal({
  open,
  title = 'Confirmar acción',
  message,
  confirmLabel = 'Aceptar',
  cancelLabel = 'Cancelar',
  tone = 'danger',
  loading = false,
  onConfirm,
  onCancel,
}) {
  const titleId = useId();

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && open && !loading) onCancel?.();
    };
    if (open) {
      window.addEventListener('keydown', handleKeyDown);
    }
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, loading, onCancel]);

  if (!open) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[110] flex items-center justify-center p-4 bg-ink-900/35 backdrop-blur-[1px] animate-fade-in"
      onClick={() => !loading && onCancel?.()}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-sm rounded-xl border border-ink-200 bg-white p-5 shadow-[var(--shadow-float)] animate-scale-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          <AlertTriangle
            className={`h-5 w-5 shrink-0 mt-0.5 ${
              tone === 'danger' ? 'text-red-600' : 'text-amber-600'
            }`}
          />
          <div className="min-w-0 flex-1">
            <h3 id={titleId} className="text-sm font-bold text-ink-900">{title}</h3>
            <p className="mt-1.5 text-xs text-ink-600 leading-relaxed break-words">
              {message}
            </p>
          </div>
        </div>

        <div className="mt-5 flex items-center justify-end gap-3">
          <button
            type="button"
            disabled={loading}
            onClick={onCancel}
            className="btn btn-secondary text-xs px-3.5 py-1.5 cursor-pointer"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={onConfirm}
            className={`btn text-xs px-4 py-1.5 cursor-pointer ${
              tone === 'danger' ? 'btn-danger' : 'btn-primary'
            }`}
          >
            {loading ? 'Procesando…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}

export { default as SelectorClienteAsync } from './SelectorClienteAsync';

