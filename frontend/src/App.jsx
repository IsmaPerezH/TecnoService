// Enrutador principal de la aplicación, rutas protegidas y diseño base.
import React, { useState, lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate, Outlet, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import Sidebar from './components/Sidebar';
import TopBar from './components/TopBar';
import ErrorBoundary from './components/ErrorBoundary';
import ChatFlotanteIA from './components/ChatFlotanteIA';
import { Skeleton, SkeletonCard, SkeletonTableRows } from './components/ui';

const Login = lazy(() => import('./pages/Login'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Clientes = lazy(() => import('./pages/Clientes'));
const ClienteDetalle = lazy(() => import('./pages/ClienteDetalle'));
const Cobranza = lazy(() => import('./pages/Cobranza'));
const CajaMostrador = lazy(() => import('./pages/CajaMostrador'));
const Inventario = lazy(() => import('./pages/Inventario'));
const MikroTikView = lazy(() => import('./pages/MikroTikView'));
const RouteresAdmin = lazy(() => import('./pages/RouteresAdmin'));
const DiagramaTopologiaRed = lazy(() => import('./components/red/DiagramaTopologiaRed'));
const Tickets = lazy(() => import('./pages/Tickets'));
const Instalaciones = lazy(() => import('./pages/Instalaciones'));
const AgenteIA = lazy(() => import('./pages/AgenteIA'));
const Respaldos = lazy(() => import('./pages/Respaldos'));
const Usuarios = lazy(() => import('./pages/Usuarios'));
const Logs = lazy(() => import('./pages/Logs'));
const PortalCliente = lazy(() => import('./pages/PortalCliente'));
const Planes = lazy(() => import('./pages/Planes'));
const Perfil = lazy(() => import('./pages/Perfil'));
const AvisoCorte = lazy(() => import('./pages/AvisoCorte'));
const NotFound = lazy(() => import('./pages/NotFound'));

// Fila de pestañas de carga mientras se abre una vista.
function SkeletonTabsRow({ count = 3 }) {
  return (
    <div className="flex items-center gap-2 border-b border-ink-200 pb-2">
      {Array.from({ length: count }).map((_, i) => (
        <Skeleton key={i} className="h-6 w-32 rounded-md" />
      ))}
    </div>
  );
}

// Muestra la pantalla de carga adaptada según la ruta actual.
function RouteSkeleton() {
  const { pathname } = useLocation();

  // 1. Dashboard (/)
  if (pathname === '/') {
    return (
      <div role="status" aria-label="Cargando Dashboard" className="space-y-5">
        <div className="flex items-center justify-between border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-36" />
          <Skeleton className="h-9 w-28 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="card p-6 lg:col-span-2 space-y-6">
            <div className="flex items-start justify-between">
              <div className="space-y-2.5">
                <Skeleton className="h-3 w-28" />
                <Skeleton className="h-11 w-48" />
                <Skeleton className="h-3.5 w-56" />
              </div>
              <div className="space-y-2 text-right">
                <Skeleton className="ml-auto h-3 w-24" />
                <Skeleton className="ml-auto h-6 w-28" />
              </div>
            </div>
            <Skeleton className="h-[186px] w-full rounded-lg" />
          </div>
          <div className="card p-5 space-y-5">
            <Skeleton className="h-4 w-32" />
            <div className="flex items-center gap-4 pt-2">
              <Skeleton className="h-[112px] w-[112px] shrink-0 rounded-full" />
              <div className="flex-1 space-y-3">
                <Skeleton className="h-5 w-20" />
                <Skeleton className="h-5 w-14" />
                <Skeleton className="h-5 w-20" />
              </div>
            </div>
            <Skeleton className="h-4 w-44" />
          </div>
        </div>
      </div>
    );
  }

  // 2. Detalle de Cliente (/clientes/:id)
  if (pathname.startsWith('/clientes/')) {
    return (
      <div role="status" aria-label="Cargando ficha del cliente" className="space-y-6">
        <div className="card px-4 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Skeleton className="h-8 w-8 rounded-lg" />
            <Skeleton className="h-5 w-48" />
          </div>
          <div className="flex items-center gap-3">
            <Skeleton className="h-6 w-24 rounded-md" />
            <Skeleton className="h-8 w-24 rounded-lg" />
          </div>
        </div>
        <SkeletonTabsRow count={3} />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7 card p-5 space-y-4">
            <Skeleton className="h-4 w-40" />
            <div className="grid grid-cols-2 gap-3">
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
            </div>
          </div>
          <div className="lg:col-span-5 card p-5 space-y-4">
            <Skeleton className="h-4 w-36" />
            <Skeleton className="h-28 w-full rounded-lg" />
            <Skeleton className="h-20 w-full rounded-lg" />
          </div>
        </div>
      </div>
    );
  }

  // 3. Cobranza (/cobranza o /caja)
  if (pathname === '/cobranza' || pathname === '/caja') {
    return (
      <div role="status" aria-label="Cargando Cobranza" className="space-y-6">
        <div className="border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-36" />
        </div>
        <SkeletonTabsRow count={3} />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="card p-5 lg:col-span-5 space-y-4">
            <Skeleton className="h-4 w-36" />
            <Skeleton className="h-9 w-full rounded-lg" />
            <Skeleton className="h-8 w-full rounded-lg" />
            <div className="space-y-2.5 pt-1">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-16 w-full rounded-lg" />
              ))}
            </div>
          </div>
          <div className="card p-5 lg:col-span-7 space-y-5">
            <Skeleton className="h-4 w-44" />
            <div className="py-12 flex flex-col items-center gap-3">
              <Skeleton className="h-14 w-14 rounded-xl" />
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-3 w-64" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 4. Caja Mostrador (/ventas)
  if (pathname === '/ventas') {
    return (
      <div role="status" aria-label="Cargando Caja Mostrador" className="space-y-6">
        <div className="border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-44" />
        </div>
        <SkeletonTabsRow count={3} />
        <div className="card p-4 space-y-3">
          <div className="flex flex-col md:flex-row gap-3">
            <Skeleton className="h-9 flex-1 rounded-lg" />
            <Skeleton className="h-9 w-36 rounded-lg" />
          </div>
          <div className="flex gap-2 pt-2 border-t border-ink-100">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-7 w-20 rounded-lg" />
            ))}
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="card p-4 min-h-[130px] flex flex-col justify-between">
              <div className="space-y-2">
                <Skeleton className="h-3 w-20" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-2/3" />
              </div>
              <div className="flex items-center justify-between pt-2 border-t border-ink-100">
                <Skeleton className="h-3 w-14" />
                <Skeleton className="h-4 w-16" />
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  // 5. Topología (/topologia)
  if (pathname === '/topologia') {
    return (
      <div role="status" aria-label="Cargando Topología" className="space-y-5">
        <div className="border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-44" />
        </div>
        <SkeletonTabsRow count={3} />
        <div className="card p-4 sm:p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-ink-100 pb-3">
            <Skeleton className="h-4 w-44" />
            <Skeleton className="h-7 w-40 rounded-lg" />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 items-center gap-6 py-4 md:py-6 md:min-h-[360px]">
            <div className="space-y-3">
              <Skeleton className="h-16 w-full sm:w-40 rounded-xl" />
            </div>
            <div className="space-y-4 mx-auto w-full md:w-48">
              <Skeleton className="h-16 w-full rounded-xl" />
              <Skeleton className="h-16 w-full rounded-xl" />
              <Skeleton className="h-16 w-full rounded-xl" />
            </div>
            <div className="space-y-3 md:ml-auto w-full md:w-52">
              {[0, 1, 2, 3, 4, 5].map((i) => (
                <Skeleton key={i} className="h-8 w-full rounded-lg" />
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 6. MikroTik (/mikrotik)
  if (pathname === '/mikrotik') {
    return (
      <div role="status" aria-label="Cargando MikroTik" className="space-y-5">
        <div className="border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-44" />
        </div>
        <SkeletonTabsRow count={3} />
        <div className="card p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
          <Skeleton className="h-4 w-36" />
          <Skeleton className="h-8 w-full sm:w-56 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div className="card p-5 h-60 space-y-3">
            <Skeleton className="h-4 w-44" />
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-12 w-full rounded-lg" />
          </div>
          <div className="card p-5 h-60 space-y-3">
            <Skeleton className="h-4 w-44" />
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-12 w-full rounded-lg" />
          </div>
        </div>
      </div>
    );
  }

  // 7. Tickets (/tickets)
  if (pathname === '/tickets') {
    return (
      <div role="status" aria-label="Cargando Tickets" className="space-y-5">
        <div className="border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-52" />
        </div>
        <SkeletonTabsRow count={2} />
        <div className="card p-4 flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3">
          <Skeleton className="h-9 w-full lg:w-96 rounded-lg" />
          <Skeleton className="h-8 w-full sm:w-72 rounded-lg" />
        </div>
        <div className="space-y-3">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="card p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-2 flex-1">
                <div className="flex items-center gap-2">
                  <Skeleton className="h-4 w-20" />
                  <Skeleton className="h-4 w-24" />
                  <Skeleton className="h-3.5 w-28" />
                </div>
                <Skeleton className="h-4 w-64" />
                <Skeleton className="h-3.5 w-80 max-w-full" />
              </div>
              <div className="flex items-center gap-2.5">
                <Skeleton className="h-8 w-20 rounded-lg" />
                <Skeleton className="h-8 w-28 rounded-lg" />
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  // 8. Perfil (/perfil)
  if (pathname === '/perfil') {
    return (
      <div role="status" aria-label="Cargando Perfil" className="space-y-6">
        <div className="border-b border-ink-200 pb-4">
          <Skeleton className="h-7 w-36" />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card p-6 space-y-4">
            <Skeleton className="h-16 w-16 rounded-xl" />
            <Skeleton className="h-5 w-40" />
            <Skeleton className="h-4 w-28" />
          </div>
          <div className="card p-6 lg:col-span-2 space-y-4">
            <Skeleton className="h-4 w-44" />
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-12 w-full rounded-lg" />
          </div>
        </div>
      </div>
    );
  }

  // 9. Vistas tabulares estándar (/clientes, /instalaciones, /routers, /inventario, /planes, /configuracion, /usuarios, /logs, /respaldos-bd)
  return (
    <div role="status" aria-label="Cargando vista" className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-ink-200 pb-4">
        <Skeleton className="h-7 w-48" />
        <div className="flex flex-wrap items-center gap-3">
          <Skeleton className="h-9 w-28 rounded-lg" />
          <Skeleton className="h-9 w-36 rounded-lg" />
        </div>
      </div>
      <SkeletonTabsRow count={3} />
      <div className="card p-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <Skeleton className="h-9 w-full sm:w-80 rounded-lg" />
        <Skeleton className="h-8 w-full sm:w-64 rounded-lg" />
      </div>
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <tbody className="divide-y divide-ink-100 bg-white">
              <SkeletonTableRows
                rows={7}
                columns={['title-badge', 'mono', 'mono-sm', 'text', 'price-right', 'badge', 'actions-3']}
              />
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

// Pantalla inicial mientras se verifica la sesión.
const BootScreen = () => (
  <div
    role="status"
    aria-label="Iniciando sistema"
    className="grid min-h-screen place-items-center bg-side-900 text-white"
  >
    <div className="flex flex-col items-center gap-4">
      <div className="grid h-14 w-14 place-items-center rounded-xl bg-white p-2">
        <img
          src="/logo-tsee.png"
          alt="Tecno Service Eben-Ezer"
          className="h-full w-full object-contain"
        />
      </div>
      <p className="text-[13px] font-semibold tracking-tight text-slate-50">
        Tecno Service Eben-Ezer
      </p>
      <div
        aria-hidden="true"
        className="h-0.5 w-[140px] overflow-hidden rounded-full bg-white/15"
      >
        <div className="boot-bar-fill" />
      </div>
    </div>
  </div>
);

const PublicFallback = () => <BootScreen />;

// Protege rutas que requieren sesión iniciada y opcionalmente rol administrador.
const RutaPrivada = ({ children, adminOnly = false }) => {
  const { isAuthenticated, cargando, user } = useAuth();

  if (cargando) {
    return <BootScreen />;
  }

  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (adminOnly && user?.rol_id !== 1) return <Navigate to="/" replace />;
  return children;
};

const SIDEBAR_STORAGE_KEY = 'tsee_sidebar_collapsed';

// Estructura principal con menú lateral, barra superior y chat flotante.
const LayoutProtegido = () => {
  const { user } = useAuth();
  const esAdmin = user?.rol_id === 1;
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [chatAbierto, setChatAbierto] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem(SIDEBAR_STORAGE_KEY) === '1';
    } catch {
      return false;
    }
  });

  const toggleSidebarCollapse = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SIDEBAR_STORAGE_KEY, next ? '1' : '0');
      } catch {
        // Ignorar restricción de almacenamiento
      }
      return next;
    });
  };

  return (
    <RutaPrivada>
      <div className="min-h-screen flex bg-[#f6f6f7]">
        <Sidebar
          mobileOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          collapsed={sidebarCollapsed}
          onToggleCollapse={toggleSidebarCollapse}
        />
        <div
          className={`flex flex-1 flex-col min-w-0 transition-[margin] duration-200 ease-out ${
            sidebarCollapsed ? 'lg:ml-[88px]' : 'lg:ml-60'
          }`}
        >
          <TopBar
            onOpenSidebar={() => setSidebarOpen(true)}
            sidebarCollapsed={sidebarCollapsed}
            chatAbierto={chatAbierto}
            onToggleChat={() => setChatAbierto((prev) => !prev)}
          />
          <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto mt-14">
            <div className="mx-auto max-w-7xl animate-fade-in-up">
              <ErrorBoundary>
                <Suspense fallback={<RouteSkeleton />}>
                  <Outlet />
                </Suspense>
              </ErrorBoundary>
            </div>
          </main>
          {esAdmin && (
            <ChatFlotanteIA abierto={chatAbierto} onClose={() => setChatAbierto(false)} />
          )}
        </div>
      </div>
    </RutaPrivada>
  );
};

const SoloAdmin = ({ children }) => <RutaPrivada adminOnly>{children}</RutaPrivada>;

// Mantiene compatibilidad con la ruta anterior de caja.
const RutaCajaCompat = () => {
  const location = useLocation();
  return location.state?.tab === 'ventas_pos' ? <CajaMostrador /> : <Cobranza />;
};

// Componente raíz con autenticación y mapa de rutas.
export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<PublicFallback />}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/portal" element={<PortalCliente />} />
            <Route path="/aviso-corte" element={<AvisoCorte />} />

            <Route element={<LayoutProtegido />}>
              <Route path="/" element={<Dashboard />} />
              <Route path="/clientes" element={<Clientes />} />
              <Route path="/clientes/:id" element={<ClienteDetalle />} />
              <Route path="/cobranza" element={<Cobranza />} />
              <Route path="/ventas" element={<CajaMostrador />} />
              <Route path="/caja" element={<RutaCajaCompat />} />
              <Route path="/inventario" element={<Inventario />} />
              <Route path="/mikrotik" element={<MikroTikView />} />
              <Route path="/tickets" element={<Tickets />} />
              <Route path="/instalaciones" element={<Instalaciones />} />
              <Route path="/routers" element={<RouteresAdmin />} />
              <Route path="/topologia" element={<DiagramaTopologiaRed />} />
              <Route path="/planes" element={<Planes />} />
              <Route path="/perfil" element={<Perfil />} />
              <Route path="/configuracion" element={<SoloAdmin><AgenteIA /></SoloAdmin>} />
              <Route path="/respaldos-bd" element={<SoloAdmin><Respaldos /></SoloAdmin>} />
              <Route path="/respaldos" element={<SoloAdmin><Respaldos /></SoloAdmin>} />
              <Route path="/usuarios" element={<SoloAdmin><Usuarios /></SoloAdmin>} />
              <Route path="/agente" element={<SoloAdmin><AgenteIA /></SoloAdmin>} />
              <Route path="/logs" element={<SoloAdmin><Logs /></SoloAdmin>} />
            </Route>

            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
