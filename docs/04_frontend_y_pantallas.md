# 04. Frontend y Catálogo de Pantallas

## 4.1 Arquitectura de la interfaz web

La interfaz en `frontend/` está construida con **React 19**, **Vite** y **Tailwind CSS v4**. Se organiza en cuatro piezas principales:

- **Enrutamiento con carga diferida (`src/App.jsx`):** Todas las pantallas se cargan bajo demanda con `React.lazy` y muestran esqueletos de carga (`RouteSkeleton`) adaptados a cada vista. Las rutas administrativas están protegidas por el componente `SoloAdmin`.
- **Sesión global (`src/context/AuthContext.jsx`):** Conserva los datos del usuario autenticado, verifica el token al abrir la app y gestiona el cierre de sesión.
- **Cliente HTTP (`src/services/api.js`):** Instancia única de Axios que adjunta automáticamente el encabezado `Authorization: Bearer <token>` y redirige a `/login` si la sesión caduca.
- **Identidad visual sobria (`src/index.css` y `GEMINI.md`):** Menú lateral en azul marino (`#0f1d33`), fondo de trabajo gris claro (`#f6f6f7`), tipografía `Inter` para interfaz y `JetBrains Mono` para IPs, MACs, puertos y folios, con color reservado estrictamente a estados reales (verde = activo/pagado, ámbar = gracia/alerta, rojo = cortado/error).

## 4.2 Catálogo de pantallas y ubicación de capturas

A continuación se indican los módulos operativos y **el espacio exacto donde debes colocar cada captura de pantalla** dentro de `docs/capturas/`.

### Acceso y vista general

- **Login (`/login` — `Login.jsx`):** Pantalla de autenticación para personal interno con validación de credenciales.
  > **Captura requerida:** guardar en `docs/capturas/01_login.png` — *Mostrar la pantalla de inicio de sesión limpia antes de entrar.*

- **Dashboard (`/` — `Dashboard.jsx`):** Resumen financiero del mes, clientes activos/en gracia/cortados, gráfica de ingresos y estado operativo de la red.
  > **Captura requerida:** guardar en `docs/capturas/02_dashboard.png` — *Mostrar las tarjetas principales de métricas y las gráficas con datos reales o de prueba.*

### Clientes y cobranza

- **Clientes (`/clientes` — `Clientes.jsx`):** Listado filtrable por estado, sector o búsqueda, con acceso rápido a alta, mapa georreferenciado (`MapaClientes.jsx`) y ficha individual.
  > **Captura requerida:** guardar en `docs/capturas/03_clientes.png` — *Mostrar la tabla de clientes con los badges de estado visibles y los filtros superiores.*

- **Detalle de Cliente (`/clientes/:id` — `ClienteDetalle.jsx`):** Ficha técnica del suscriptor con datos de red (IP/PPPoE/router), historial de pagos, promesas de pago, equipos asignados y tickets.
  > **Captura requerida:** guardar en `docs/capturas/04_cliente_detalle.png` — *Mostrar la ficha de un cliente con su información de plan, red e historial de pagos.*

- **Cobranza de Internet (`/cobranza` — `Cobranza.jsx`):** Registro de mensualidades o cobro diario, cálculo automático del nuevo vencimiento, promesas de pago (24h/48h) e impresión de recibo.
  > **Captura requerida:** guardar en `docs/capturas/05_cobranza.png` — *Mostrar la pantalla de cobranza con un cliente seleccionado y el panel de cobro listo.*

- **Venta en Mostrador (`/ventas` — `CajaMostrador.jsx`):** Punto de venta para accesorios y equipos con carrito, selección de comprador, corte diario (`PanelCorteDiario.jsx`) e historial de ventas.
  > **Captura requerida:** guardar en `docs/capturas/06_caja_mostrador.png` — *Mostrar el catálogo de productos y el carrito/panel de cobro en mostrador.*

### Red MikroTik e infraestructura

- **MikroTik (`/mikrotik` — `MikroTikView.jsx`):** Consulta en vivo de Simple Queues, sesiones PPPoE, Address Lists e importación desde WinBox.
  > **Captura requerida:** guardar en `docs/capturas/07_mikrotik.png` — *Mostrar la vista de MikroTik con un router seleccionado y sus métricas o colas activas.*

- **Routers y Topología (`/routers`, `/topologia` — `RouteresAdmin.jsx`, `DiagramaTopologiaRed.jsx`):** Administración multi-router, antenas sectoriales, escáner de vecinos y diagrama interactivo de topología.
  > **Captura requerida:** guardar en `docs/capturas/08_routers_topologia.png` — *Mostrar el diagrama de topología de red o el listado de routers configurados.*

### Operación, almacén y soporte

- **Inventario (`/inventario` — `Inventario.jsx`):** Control de bodega, Kardex de movimientos, stock asignado a técnicos, vales de salida y escáner de código de barras.
  > **Captura requerida:** guardar en `docs/capturas/09_inventario.png` — *Mostrar la tabla principal de bodega o la pestaña de vales/stock de técnicos.*

- **Tickets e Instalaciones (`/tickets`, `/instalaciones` — `Tickets.jsx`, `Instalaciones.jsx`):** Gestión de fallas de soporte y órdenes de instalación nueva con firma digital.
  > **Captura requerida:** guardar en `docs/capturas/10_tickets_instalaciones.png` — *Mostrar el listado de tickets de soporte o de órdenes de instalación con sus estados.*

### Portal externo y administración

- **Portal de Clientes y Aviso de Corte (`/portal`, `/aviso-corte` — `PortalCliente.jsx`, `AvisoCorte.jsx`):** Consulta de estado de cuenta/recibos por el cliente y pantalla informativa cuando el servicio se encuentra suspendido.
  > **Captura requerida:** guardar en `docs/capturas/11_portal_cliente.png` — *Mostrar la vista del Portal de Clientes con el estado del servicio y recibos.*

- **Administración y Respaldos (`/usuarios`, `/logs`, `/respaldos-bd`, `/agente`):** Gestión de cuentas, bitácora de auditoría, respaldos de PostgreSQL/MikroTik y configuración de WhatsApp.
  > **Captura requerida:** guardar en `docs/capturas/12_admin_respaldos.png` — *Mostrar la pantalla de configuración de WhatsApp o el módulo de respaldos de base de datos.*
