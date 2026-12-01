# Documentación Técnica — Sistema TSEE

Documentación técnica del **Sistema de Gestión Integral para Tecno Service Eben-Ezer (TSEE)**, plataforma administrativa y de control de red para proveedor de servicios de internet (WISP / FTTH) en Villa Tejupam de la Unión, Oaxaca.

## Ficha del proyecto

| Campo | Detalle |
|---|---|
| Proyecto | TSEE — Sistema de Gestión Integral |
| Empresa | Tecno Service Eben-Ezer |
| Autor | Ismael Hernández Pérez (No. Control: 22105008) |
| Institución | Instituto Tecnológico Superior de la Sierra Mixteca de Guerrero (ITSSMG) |
| Stack principal | FastAPI · SQLAlchemy 2.0 Async · PostgreSQL 16 · React 19 · Tailwind CSS v4 · MikroTik RouterOS · Node.js (WhatsApp) |

## Contenido de la documentación

1. [01. Arquitectura y Stack Tecnológico](./01_arquitectura_y_stack.md) — Capas del sistema, decisiones técnicas y organización del repositorio.
2. [02. Base de Datos](./02_base_de_datos.md) — Modelo Entidad-Relación, organización de tablas en PostgreSQL 16 y reglas de integridad.
3. [03. Backend, API REST e Integraciones](./03_backend_y_api.md) — Endpoints, lógica transaccional de cobranza, control MikroTik, automatización nocturna y WhatsApp.
4. [04. Frontend y Catálogo de Pantallas](./04_frontend_y_pantallas.md) — Estructura React, manejo de sesión y ubicación exacta de cada captura de pantalla.
5. [05. Seguridad, Despliegue y Operación](./05_seguridad_y_despliegue.md) — Autenticación, cifrado, infraestructura local Windows/Docker, respaldos y pruebas.
6. [Guía de Capturas de Pantalla](./capturas/README.md) — Checklist con nombre de archivo y contenido esperado para cada captura.

## Diagramas generados para Word y editables en Draw.io

Todos los diagramas se encuentran en `docs/diagramas/` en blanco y negro clásico y en cuatro formatos: **PNG** (alta resolución 2x, listos para insertar en Word), **`.drawio`** (versión editable para Draw.io / diagrams.net), **SVG** (vectorial) y **HTML**.

- Archivo maestro con las 4 pestañas editables juntas: `diagramas/00_TODOS_LOS_DIAGRAMAS_TECNICOS_TSEE.drawio`

| Archivo PNG (para Word) | Versión editable (Draw.io) | Contenido |
|---|---|---|
| `diagramas/01_arquitectura_sistema.png` | `diagramas/01_arquitectura_sistema.drawio` | Arquitectura de 3 capas actualizada (React 19, FastAPI, 31 tablas + Alembic, MikroTik, WhatsApp) |
| `diagramas/02_modelo_datos_erd.png` | `diagramas/02_modelo_datos_erd.drawio` | Modelo Entidad-Relación de las tablas principales |
| `diagramas/03_flujo_cobranza_mikrotik.png` | `diagramas/03_flujo_cobranza_mikrotik.drawio` | Secuencia de registro de pago, reactivación MikroTik y aviso WhatsApp |
| `diagramas/04_despliegue_infraestructura.png` | `diagramas/04_despliegue_infraestructura.drawio` | Topología física de despliegue en Windows, Docker y red WISP |
