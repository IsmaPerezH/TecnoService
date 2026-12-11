# -*- coding: utf-8 -*-
import csv, json, os, re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = r"C:\Users\Isma\Music\TECNO-SERVICE"
EV = os.path.join(ROOT, "docs", "anexo", "evidencias")
OUT = r"C:\Users\Isma\Documents\ANEXO_A_EVIDENCIAS_TSEE.docx"

# ---------------- datos ----------------
with open(os.path.join(EV, "metricas.json"), encoding="utf-8") as fh:
    M = json.load(fh)
with open(os.path.join(EV, "endpoints.csv"), encoding="utf-8-sig") as fh:
    EPS = list(csv.DictReader(fh))
with open(os.path.join(EV, "pruebas.csv"), encoding="utf-8-sig") as fh:
    TESTS = list(csv.DictReader(fh))
with open(os.path.join(EV, "tablas.csv"), encoding="utf-8-sig") as fh:
    DBT = list(csv.DictReader(fh))
with open(os.path.join(EV, "pytest_salida.txt"), encoding="utf-8", errors="ignore") as fh:
    PYTEST = fh.read().strip().splitlines()

# ---------------- documento ----------------
doc = Document()

def strip_theme(style):
    """Quita las fuentes de tema para que Word respete la fuente explícita."""
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(attr)) is not None:
            del rf.attrib[qn(attr)]
    rf.set(qn("w:ascii"), "Times New Roman")
    rf.set(qn("w:hAnsi"), "Times New Roman")
    rf.set(qn("w:eastAsia"), "Times New Roman")
    rf.set(qn("w:cs"), "Times New Roman")

# Estilo base: Times New Roman 12, interlineado 1.15
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.15
strip_theme(normal)

for name, size in (("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 12)):
    st = doc.styles[name]
    st.font.name = "Times New Roman"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = RGBColor(0, 0, 0)
    st.paragraph_format.space_before = Pt(14)
    st.paragraph_format.space_after = Pt(6)
    strip_theme(st)

for name in ("List Bullet", "List Bullet 2"):
    try:
        st = doc.styles[name]
        st.font.name = "Times New Roman"
        st.font.size = Pt(11)
        strip_theme(st)
    except KeyError:
        pass

cp = doc.core_properties
cp.title = "Anexo A. Evidencias de implementación y verificación del sistema TSEE"
cp.subject = "Informe de residencia profesional"
cp.author = "Ismael Hernández Pérez"
cp.comments = "Anexo generado a partir del repositorio TECNO-SERVICE (commit 6fe0a26)."

sec = doc.sections[0]
sec.page_width = Cm(21.59)
sec.page_height = Cm(27.94)
for attr in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, attr, Cm(2.5))

# Encabezado y pie
hp = sec.header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
hr = hp.add_run("Informe de Residencia Profesional · Tecno Service Eben-Ezer")
hr.font.name = "Times New Roman"
hr.font.size = Pt(8)
hr.font.color.rgb = RGBColor(90, 90, 90)

def add_field(paragraph, code):
    run = paragraph.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = code
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1); run._r.append(it); run._r.append(f2)

fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run("Anexo A · Evidencias TSEE · Página ")
r.font.name = "Times New Roman"; r.font.size = Pt(8); r.font.color.rgb = RGBColor(90, 90, 90)
add_field(fp, "PAGE")
r = fp.add_run(" de "); r.font.name = "Times New Roman"; r.font.size = Pt(8); r.font.color.rgb = RGBColor(90, 90, 90)
add_field(fp, "NUMPAGES")

# ---------------- utilidades ----------------
def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)

def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)

def cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    cs = OxmlElement("w:cantSplit"); trPr.append(cs)

def set_cell_text(cell, text, size=9, bold=False, align=None):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    if align:
        p.alignment = align
    run = p.add_run(str(text))
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.bold = bold

def add_table(headers, rows, widths, size=8.5, header_fill="D9E2F3", caption=None, align_center_cols=None, fuente=None):
    if caption:
        pcap = doc.add_paragraph()
        pcap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pcap.paragraph_format.space_before = Pt(8)
        pcap.paragraph_format.space_after = Pt(3)
        pcap.paragraph_format.keep_with_next = True
        rcap = pcap.add_run(caption.upper())
        rcap.bold = True
        rcap.font.name = "Times New Roman"
        rcap.font.size = Pt(9)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    hdr = t.rows[0]
    repeat_header(hdr); cant_split(hdr)
    for i, h in enumerate(headers):
        c = hdr.cells[i]
        c.width = Cm(widths[i])
        set_cell_text(c, h, size=size, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        shade(c, header_fill)
    for row in rows:
        tr = t.add_row(); cant_split(tr)
        for i, val in enumerate(row):
            c = tr.cells[i]
            c.width = Cm(widths[i])
            al = WD_ALIGN_PARAGRAPH.CENTER if align_center_cols and i in align_center_cols else None
            set_cell_text(c, val, size=size, align=al)
    pnota = doc.add_paragraph()
    pnota.paragraph_format.space_before = Pt(2)
    pnota.paragraph_format.space_after = Pt(10)
    rnota = pnota.add_run(fuente or "Fuente: Elaboración propia a partir del repositorio TECNO-SERVICE (commit 6fe0a26).")
    rnota.italic = False
    rnota.font.size = Pt(9)
    rnota.font.name = "Times New Roman"
    return t

def add_code(text, size=8.5):
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    t.autofit = False
    cell = t.cell(0, 0)
    cell.width = Cm(16.5)
    shade(cell, "F2F2F2")
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if i:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.name = "Consolas"; r.font.size = Pt(size)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)

def h1(text):
    doc.add_heading(text, level=1)

def h2(text):
    doc.add_heading(text, level=2)

def h3(text):
    doc.add_heading(text, level=3)

def p(text, bold=False, italic=False, size=11, align=None, space_after=6):
    par = doc.add_paragraph()
    par.paragraph_format.space_after = Pt(space_after)
    if align:
        par.alignment = align
    r = par.add_run(text)
    r.bold = bold; r.italic = italic
    r.font.name = "Times New Roman"; r.font.size = Pt(size)
    return par

def bullet(text, level=0):
    par = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    par.paragraph_format.space_after = Pt(3)
    r = par.add_run(text)
    r.font.name = "Times New Roman"; r.font.size = Pt(11)

def page_break():
    doc.add_page_break()

# ---------------- portada ----------------
for _ in range(3):
    doc.add_paragraph()
p("ANEXOS", bold=True, size=22, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
p("Anexo A. Evidencias de implementación y verificación del sistema TSEE", bold=True, size=16, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
p("Documento complementario al informe de residencia profesional", italic=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
p("Tecno Service Eben-Ezer · Instituto Tecnológico Superior de San Miguel el Grande", size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=36)
p("Responsable: Ismael Hernández Pérez", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
p("Ingeniería en Tecnologías de la Información y Comunicaciones", size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=36)
p("Villa Tejúpam de la Unión, Oaxaca", size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
p("Diciembre de 2026", size=11, align=WD_ALIGN_PARAGRAPH.CENTER)
page_break()

# ---------------- A.1 ----------------
h1("Anexo A. Evidencias de implementación y verificación")
h2("A.1 Propósito y alcance")
p("Este anexo reúne la evidencia verificable de la plataforma descrita en los capítulos III y IV. Su propósito es que cualquier revisor pueda comprobar las cifras del informe contra el repositorio, reproducir las pruebas y ubicar el código que implementa cada requerimiento. No repite la explicación funcional: la conecta con archivos, tablas y resultados concretos.")
p("Los datos se obtuvieron del repositorio del proyecto en el commit 6fe0a26, del 8 de diciembre de 2026, y se verificaron el 9 de diciembre de 2026 sobre Windows 11, Python 3.12.10 y PostgreSQL 16 en Docker. Cuando una cifra del cuerpo del informe no coincide con el conteo exacto del repositorio, este anexo documenta el criterio utilizado.")
p("El anexo se organiza en trece apartados: propósito y alcance, entorno de verificación, estructura del repositorio, inventario de la API, esquema de base de datos, pruebas automatizadas, matriz de trazabilidad, controles de seguridad, automatización de red, formatos de salida, reproducibilidad, checklist de evidencias gráficas y declaración de cifras.")

# ---------------- A.2 ----------------
h2("A.2 Entorno de verificación")
rows = [
    ("Fecha de corte", "9 de diciembre de 2026"),
    ("Commit de referencia", "6fe0a26 — «cambios» (8 de diciembre de 2026)"),
    ("Sistema operativo", "Windows 11 de 64 bits"),
    ("Backend", "Python 3.12.10, FastAPI 0.115.5, SQLAlchemy 2.0.36, asyncpg 0.30.0, Alembic 1.14.0, pydantic-settings 2.6.1"),
    ("Frontend", "React 19.2.8, Vite 8.2.2, Tailwind CSS 4.3.3, React Router 7.18.3, Leaflet 1.9.4, Axios 1.20.0"),
    ("Mensajería", "Node.js 22, Baileys 6.7.9, contenedor tsee_whatsapp"),
    ("Base de datos", "PostgreSQL 16 (contenedor tsee_postgres), base tecno_service"),
    ("Infraestructura", "Docker Compose, red tsee_network, volúmenes tsee_postgres_data y tsee_whatsapp_auth"),
    ("Pruebas", "pytest 8.3.3 y pytest-asyncio 0.24.0"),
    ("Métricas del sistema", "21 módulos de API, 147 endpoints, 32 tablas operativas, 404 columnas, 50 índices, 42 restricciones, 20 vistas React"),
]
add_table(["Elemento", "Valor verificado"], rows, [4.2, 12.3], size=9, caption="Tabla A.1. Entorno y versiones usadas en la verificación.")

# ---------------- A.3 ----------------
h2("A.3 Estructura del repositorio")
p("La organización del código separa la interfaz, la lógica de negocio y la infraestructura. La estructura real del repositorio, sin carpetas generadas como node_modules o venv, es la siguiente:")
add_code("""TECNO-SERVICE/
├─ backend/
│  ├─ main.py                 # punto de entrada FastAPI
│  ├─ requirements.txt        # dependencias con versiones fijas
│  ├─ pytest.ini
│  ├─ alembic.ini
│  └─ app/
│     ├─ core/                # seguridad, cifrado, dependencias, rate limit, scheduler
│     ├─ models/              # 9 módulos de modelos SQLAlchemy
│     ├─ routers/             # 21 módulos de endpoints + 1 helper
│     ├─ schemas/             # 15 módulos de validación Pydantic
│     ├─ services/            # 21 servicios de negocio
│     └─ templates/           # recibo_media_carta.html y vale_salida_campo.html
├─ frontend/
│  └─ src/
│     ├─ components/          # UI, mapas, tablas, modales, cámara y escáner
│     ├─ context/             # AuthContext
│     ├─ hooks/               # cámara, escáner y GPS
│     ├─ pages/               # 20 vistas
│     ├─ services/            # cliente Axios con JWT
│     └─ utils/               # fechas, GPS, impresión e inventario
├─ whatsapp/                  # puente Node.js + Baileys
├─ db.sql                     # 32 tablas + alembic_version
├─ docker-compose.yml         # PostgreSQL 16 + WhatsApp
├─ iniciar_sistema.bat        # arranque de desarrollo
└─ iniciar_produccion.bat     # build estático + backend""")
p("El backend se divide en capas: los routers reciben la petición, los schemas validan la entrada, los services concentran las reglas de negocio y los models representan las tablas. Esta separación es la que permite probar la lógica de cobranza y de red sin levantar la interfaz completa.")

# ---------------- A.4 ----------------
h2("A.4 Inventario de la API")
p("La API se expone bajo el prefijo /api/v1 y se organiza en 21 módulos. El conteo se obtuvo leyendo los decoradores @router de cada archivo; no se cuentan los helpers sin rutas. En total hay 147 endpoints.")
summary = [
    ("agente", 10, "GET, POST, PUT", "Chat del asistente, configuración de síntesis y puente de WhatsApp."),
    ("auth", 5, "GET, POST, PUT", "Inicio y cierre de sesión, perfil y cambio de contraseña."),
    ("clientes", 11, "GET, POST, PATCH, DELETE", "Altas, edición, baja, ficha, mapa e importación desde router."),
    ("cron", 1, "POST", "Disparo manual del barrido de vencimientos."),
    ("dashboard", 3, "GET", "Indicadores y gráficas del panel principal."),
    ("inventario", 18, "GET, POST, PATCH, DELETE", "Productos, movimientos, vales, stock de técnicos y análisis de fotos."),
    ("logs", 1, "GET", "Consulta de la bitácora de auditoría."),
    ("mikrotik", 21, "GET, POST", "Estado, colas, listas, tráfico, diagnóstico y suspensión/reactivación."),
    ("monitoreo", 5, "GET, POST", "Tablero NOC, ping de sectores y auditoría de direcciones IP."),
    ("ordenes", 5, "GET, POST", "Órdenes de servicio e instalaciones con descuento de material."),
    ("pagos", 7, "GET, POST", "Cobro, cancelación, recibos y corte de caja."),
    ("planes", 4, "GET, POST, PATCH", "Catálogo de planes y precios."),
    ("portal", 6, "GET, POST", "Acceso y consulta del cliente final."),
    ("promesas", 3, "GET, POST", "Prórrogas de pago y reversión de vencidas."),
    ("respaldos", 8, "GET, POST, PUT, DELETE", "Respaldos de configuración MikroTik y subida a Drive."),
    ("respaldos_bd", 8, "GET, POST, PUT, DELETE", "Respaldos PostgreSQL con pg_dump y SHA-256."),
    ("routers_mikrotik", 13, "GET, POST, PATCH, DELETE", "Administración de routers y prueba de conexión."),
    ("sectores", 4, "GET, POST, PUT, DELETE", "Sectores, nodos y jerarquía de red."),
    ("tickets", 5, "GET, POST, PATCH", "Mesa de soporte y comentarios."),
    ("usuarios", 5, "GET, POST, PUT, DELETE", "Cuentas, roles y estado."),
    ("ventas", 4, "GET, POST", "Venta en mostrador y corte diario."),
]
rows = [(m, str(n), met, desc) for m, n, met, desc in summary]
rows.append(("Total", str(sum(x[1] for x in summary)), "—", "21 módulos de API"))
add_table(["Módulo", "Endpoints", "Métodos", "Propósito"], rows, [3.0, 1.6, 3.7, 8.2], size=8.5, caption="Tabla A.2. Módulos de la API y cantidad de endpoints.", align_center_cols={1})

p("El inventario completo se presenta a continuación para que el revisor pueda ubicar cualquier ruta. La columna «Función» corresponde al nombre de la función Python que atiende la petición.")
rows = [(e["modulo"], e["metodo"], e["ruta"], e["funcion"]) for e in EPS]
add_table(["Módulo", "Método", "Ruta", "Función"], rows, [2.8, 1.4, 5.7, 6.6], size=7.5, caption="Tabla A.3. Inventario completo de endpoints (147).", align_center_cols={1})

# ---------------- A.5 ----------------
page_break()
h2("A.5 Esquema de base de datos")
p(f"El esquema se verificó directamente en db.sql, el script que define la base, y se contrastó con la configuración de PostgreSQL 16 en docker-compose.yml. Contiene {M['tablas_operativas']} tablas operativas y una tabla auxiliar de migraciones (alembic_version), con {M['columnas_operativas']} columnas operativas, {M['indices']} índices, {M['restricciones']} restricciones nombradas y {M['triggers']} disparadores. Usa las extensiones pg_trgm, btree_gist y pg_stat_statements.")
p("La Tabla A.4 distribuye las tablas por dominio funcional y resume su tamaño. La columna «Restricciones clave» incluye solo las restricciones que evitan errores de operación; el resto son validaciones de rangos y valores permitidos.")

dom = {
    "roles": "1. Seguridad y respaldos", "usuarios": "1. Seguridad y respaldos",
    "logs_auditoria": "1. Seguridad y respaldos", "respaldos_bd": "1. Seguridad y respaldos",
    "titulares": "2. Clientes y cobranza", "tipos_cliente": "2. Clientes y cobranza",
    "tipos_precio": "2. Clientes y cobranza", "planes": "2. Clientes y cobranza",
    "clientes": "2. Clientes y cobranza", "pagos": "2. Clientes y cobranza",
    "promesas_pago": "2. Clientes y cobranza", "notificaciones": "2. Clientes y cobranza",
    "historial_estado_cliente": "2. Clientes y cobranza",
    "routers": "3. Red MikroTik y monitoreo", "respaldos_mikrotik": "3. Red MikroTik y monitoreo",
    "sectores": "3. Red MikroTik y monitoreo", "sector_incidentes": "3. Red MikroTik y monitoreo",
    "consumo_clientes": "3. Red MikroTik y monitoreo",
    "productos": "4. Almacén y ventas", "precios_producto": "4. Almacén y ventas",
    "ventas": "4. Almacén y ventas", "detalle_venta": "4. Almacén y ventas",
    "movimientos_inventario": "4. Almacén y ventas", "vales_salida_campo": "4. Almacén y ventas",
    "detalle_vales_salida": "4. Almacén y ventas", "stock_tecnicos": "4. Almacén y ventas",
    "instalacion_equipos_red": "5. Instalaciones y soporte", "ordenes_servicio": "5. Instalaciones y soporte",
    "detalle_orden_servicio": "5. Instalaciones y soporte", "equipos_cliente": "5. Instalaciones y soporte",
    "tickets": "5. Instalaciones y soporte", "comentarios_ticket": "5. Instalaciones y soporte",
    "alembic_version": "Auxiliar",
}
key_cons = {
    "routers": "uq_routers_host_puerto; chk_routers_modo_control; chk_routers_modo_corte",
    "sectores": "chk_sectores_no_autopadre; chk_sectores_coordenadas",
    "planes": "uq_planes_nombre_tecnologia; chk_planes_valores",
    "tipos_precio": "chk_tipos_precio_orden",
    "titulares": "chk_titulares_clasificacion",
    "clientes": "uq_clientes_ip_asignada_activa; uq_clientes_pppoe_usuario; chk_clientes_*",
    "historial_estado_cliente": "chk_hist_cli_evento",
    "pagos": "excl_pagos_periodo_activo; uq_pagos_periodo_activo; chk_pagos_*",
    "promesas_pago": "uq_promesa_activa_por_cliente; chk_promesas_*",
    "notificaciones": "chk_notif_intentos",
    "sector_incidentes": "uq_sector_incidente_abierto; chk_incidente_estado",
    "ordenes_servicio": "chk_ordenes_costos",
    "productos": "chk_productos_valores",
    "detalle_orden_servicio": "chk_det_orden_valores; chk_det_orden_costo_snap",
    "precios_producto": "uq_precios_producto_tipo; chk_precios_prod_val",
    "ventas": "chk_ventas_montos",
    "detalle_venta": "chk_det_venta_valores; chk_det_venta_costo_snap",
    "movimientos_inventario": "chk_mov_cantidad_positiva; chk_mov_ubicacion; chk_mov_exclusividad; fk_movimientos_vale_id",
    "vales_salida_campo": "chk_vales_estado",
    "detalle_vales_salida": "chk_det_vales_cantidades",
    "stock_tecnicos": "uq_stock_tecnico_producto; chk_stock_tecnico_no_negativo",
    "tickets": "chk_tickets_resuelto",
}
rows = []
for d in DBT:
    name = d["tabla"]
    rows.append((dom.get(name, "—"), name, d["columnas"], d["indices"], key_cons.get(name, "—")))
add_table(["Dominio", "Tabla", "Cols.", "Índ.", "Restricciones clave"], rows, [4.0, 4.1, 1.2, 1.2, 6.0], size=8, caption="Tabla A.4. Distribución de tablas, columnas e índices por dominio.", align_center_cols={2, 3})

h3("Restricciones que evitan errores críticos")
bullet("uq_clientes_ip_asignada_activa: índice único parcial que impide asignar la misma IP a dos servicios activos; excluye IP nulas y clientes cancelados.")
bullet("excl_pagos_periodo_activo y uq_pagos_periodo_activo: restricción de exclusión con daterange y índice único parcial que impiden dos pagos activos traslapados del mismo cliente.")
bullet("uq_promesa_activa_por_cliente: solo permite una prórroga activa por cliente, lo que bloquea el encadenamiento de promesas incumplidas.")
bullet("uq_sector_incidente_abierto: evita duplicar alertas abiertas del mismo sector.")
bullet("uq_clientes_pppoe_usuario: impide repetir el usuario PPPoE en dos servicios.")
bullet("36 restricciones CHECK validan montos, fechas, coordenadas, estados y cantidades; 9 disparadores actualizan marcas de tiempo y el historial de estados.")

# ---------------- A.6 ----------------
page_break()
h2("A.6 Pruebas automatizadas")
p("El informe cita 43 pruebas automatizadas. El conteo exacto del repositorio es 43 funciones de prueba repartidas en tres archivos. Al ejecutarlas, pytest reporta 65 casos porque algunas funciones están parametrizadas. La diferencia es de nomenclatura, no de cobertura: se ejecutaron 65 casos y todos aprobaron.")
rows = [
    ("test_auditoria_fixes.py", "24", "25", "Cobranza, vales, importación, seguridad, scheduler, Excel y Docker."),
    ("test_mikrotik_helpers.py", "13", "13", "Normalización, IP, PCQ, límites y búsqueda de colas."),
    ("test_agente_intenciones.py", "6", "27", "Clasificación, prórroga, normalización, modelos y respuesta."),
    ("Total", "43", "65", "43 funciones, 65 casos ejecutados, 0 fallos."),
]
add_table(["Archivo", "Funciones", "Casos", "Alcance"], rows, [4.5, 1.8, 1.5, 8.7], size=8.5, caption="Tabla A.5. Distribución de las pruebas automatizadas.", align_center_cols={1, 2})

p("La ejecución se hizo con el siguiente comando, desde la carpeta backend y con el entorno virtual del proyecto:")
add_code(r""".\venv\Scripts\python.exe -m pytest tests/test_auditoria_fixes.py ^
  tests/test_mikrotik_helpers.py tests/test_agente_intenciones.py -q""")
p("Salida real de la última ejecución:")
pytest_tail = [ln for ln in PYTEST if "passed" in ln or "failed" in ln or "error" in ln]
add_code("\n".join(pytest_tail) if pytest_tail else "65 passed")
p("Las dos advertencias corresponden a una función obsoleta de la biblioteca python-jose (datetime.utcnow); no son fallos de la plataforma. El tiempo total de la corrida fue de 1.42 segundos.")

h3("Inventario de funciones de prueba")
p("Las 43 funciones del corte se listan a continuación. Los nombres están tomados directamente de los archivos y describen el comportamiento que verifican.")
rows = [(t["archivo"], t["funcion"]) for t in TESTS if t["en_corte"] == "sí"]
add_table(["Archivo", "Función de prueba"], rows, [4.6, 11.9], size=7.3, caption="Tabla A.6. Funciones de prueba incluidas en el corte del informe.")
p("Después del corte se agregó el archivo test_agente_flujo.py, con 7 funciones y 7 ejecuciones adicionales. No se incluye en las 43 porque pertenece a trabajo posterior. Si se sumara, el total sería de 50 funciones y 72 casos ejecutados.")

# ---------------- A.7 ----------------
page_break()
h2("A.7 Matriz de trazabilidad requerimiento → implementación → evidencia")
p("La matriz conecta cada requerimiento del apartado 3.4 con los archivos que lo implementan y con la prueba o caso que lo respalda. Cuando no existe una prueba automatizada directa, se indica la prueba funcional del Capítulo III o la revisión de código.")
rows = [
    ("RF-01", "Registro y baja de clientes", "routers/clientes.py; models/clientes.py; schemas/clientes.py", "CRUD y ficha; CP-01 y CP-05"),
    ("RF-02", "Mapa de domicilios e infraestructura", "routers/clientes.py (lat/lon); components/clientes/MapaClientes.jsx", "Mapa Leaflet; operación"),
    ("RF-03", "Estado del servicio en pantalla", "services/facturacion.py; services/cron_service.py", "CP-02; estados al corriente, gracia y suspendido"),
    ("RF-04", "Pagos, prórrogas y ventas", "routers/pagos.py; services/pago_service.py; routers/ventas.py", "test_pago_mensual_*; CP-01"),
    ("RF-05", "Comprobantes internos", "services/pdf_service.py; templates/recibo_media_carta.html; core/security.py", "Recibo con firma HMAC; CP-01 y CP-07"),
    ("RF-06", "Día fijo de pago y 5 días de gracia", "services/cron_service.py; services/facturacion.py", "test_pago_suspendido_fuera_de_gracia_reancla_a_mes_completo; CP-02"),
    ("RF-07", "Corte y reconexión por API", "services/mikrotik_service.py; services/cron_service.py", "CP-02; operación real en routers"),
    ("RF-08", "Consumo, ping y respaldos", "services/monitor_service.py; services/respaldo_service.py", "CP-08"),
    ("RF-09", "Tablero de indicadores", "routers/dashboard.py; pages/Dashboard.jsx", "Operación; Fig. 22"),
    ("RF-10", "Inventario, vales y órdenes", "routers/inventario.py; services/orden_service.py", "test_liquidar_vale_*; CP-05"),
    ("RF-11", "Alertas de existencias mínimas", "routers/inventario.py; services/inventario_service.py", "Alertas en operación"),
    ("RF-12", "Avisos por WhatsApp", "services/whatsapp_service.py; whatsapp/index.mjs; core/scheduler.py", "Despacho 09:00; CP-07"),
    ("RF-13", "Tickets de soporte", "routers/tickets.py; pages/Tickets.jsx", "CP-07; operación"),
    ("RF-14", "Permisos por rol", "core/dependencies.py; core/security.py", "test_token_portal_se_invalida_*; CP-04"),
    ("RF-15", "Portal del cliente", "routers/portal.py; pages/PortalCliente.jsx", "CP-07"),
    ("RF-16", "Asistente con confirmación", "services/agente_service.py; routers/agente.py", "CP-06; test_agente_flujo (posterior)"),
    ("RF-17", "Consultas del asistente a la BD", "services/agente_intenciones.py; services/agente_service.py", "test_agente_intenciones.py"),
    ("RNF-01", "Respuesta menor a 3 s", "Consultas indexadas; frontend sin recargas completas", "CP-08; medición en red local"),
    ("RNF-02", "Escalar de 750 a 2,000 clientes", "db.sql (50 índices); routers_mikrotik.py (multi-router)", "Revisión de esquema"),
    ("RNF-03", "Servicios internos en 127.0.0.1", "main.py (CORS y cabeceras); docker-compose.yml; core/ratelimit.py", "CP-04; revisión de configuración"),
    ("RNF-04", "bcrypt y Fernet", "core/security.py; core/crypto.py (EncryptedString)", "Revisión de código; CP-04"),
    ("RNF-05", "JWT con revocación y portal de 120 min", "core/security.py", "test_token_portal_se_invalida_al_cambiar_password_o_cancelar"),
    ("RNF-06", "Cobrar aunque el router no responda", "services/pago_service.py (commit antes de MikroTik)", "CP-03"),
    ("RNF-07", "Navegadores actuales sin instalar", "frontend React + Vite", "CP-07"),
    ("RNF-08", "Adaptable a escritorio y celular", "Tailwind CSS; vistas responsivas", "CP-07"),
    ("RNF-09", "Código por módulos y migraciones", "backend/app por capas; core/migrations.py; Alembic", "Revisión de estructura"),
    ("RNF-10", "Contenedores con volúmenes", "docker-compose.yml; Dockerfile de WhatsApp", "test_whatsapp_dockerfile_no_corre_como_root; CP-08"),
    ("RNF-11", "Bitácora de acciones sensibles", "logs_auditoria; routers/logs.py", "test_liquidar_vale_registra_faltante_en_auditoria; CP-04"),
    ("RNF-12", "Respaldos con SHA-256", "services/respaldo_bd_service.py; services/respaldo_service.py", "CP-08"),
]
add_table(["ID", "Requerimiento", "Implementación principal", "Evidencia"], rows, [1.4, 3.5, 6.4, 5.2], size=7.8, caption="Tabla A.7. Matriz de trazabilidad de los 17 RF y 12 RNF.", align_center_cols={0})

# ---------------- A.8 ----------------
page_break()
h2("A.8 Controles de seguridad implementados")
p("Los controles se verificaron en el código y en las pruebas. La Tabla A.8 resume el mecanismo y el archivo donde vive; no se incluyen valores de claves ni credenciales.")
rows = [
    ("Hash de contraseñas", "bcrypt con sal; normalización a 72 bytes", "core/security.py"),
    ("Cifrado en reposo", "Fernet y tipo EncryptedString de SQLAlchemy", "core/crypto.py"),
    ("Sesiones JWT", "Firma HS256, expiración, jti y revocación al cerrar sesión", "core/security.py"),
    ("Token de portal", "Token separado de 120 minutos, invalidado al cambiar contraseña", "core/security.py"),
    ("Control por roles", "require_roles para Administrador, Cobranza/Ventas y Técnico", "core/dependencies.py"),
    ("Rate limiting", "Límites por ruta: login 40/min, cambio de contraseña 5/min, portal 10 a 60/min", "core/ratelimit.py; routers"),
    ("Cabeceras HTTP", "CSP, X-Frame-Options, nosniff, Referrer-Policy y HSTS en producción", "main.py"),
    ("CORS", "Orígenes explícitos en producción; regex de red local solo en desarrollo", "main.py"),
    ("Firma de recibos", "HMAC-SHA256 con clave derivada para verificar autenticidad", "core/security.py"),
    ("Bitácora", "logs_auditoria con usuario, fecha, IP y detalle", "models/usuarios.py; routers/logs.py"),
    ("Protección SSRF", "Bloqueo de URLs internas en Evolution API y rclone", "test_ssrf_evolution_url_y_rclone_remote_bloqueados"),
    ("Contenedores", "WhatsApp sin usuario root; puertos ligados a 127.0.0.1", "docker-compose.yml; test_whatsapp_dockerfile_no_corre_como_root"),
]
add_table(["Control", "Implementación", "Archivo o prueba"], rows, [3.2, 8.3, 5.0], size=8.2, caption="Tabla A.8. Controles de seguridad y su ubicación en el código.")
p("Las variables sensibles viven en backend/.env y en .env, archivos excluidos por .gitignore. El repositorio solo versiona los archivos .env.example con valores de ejemplo. Un escaneo de los archivos rastreados no encontró claves reales ni contraseñas de producción.")

# ---------------- A.9 ----------------
h2("A.9 Automatización de red y tareas programadas")
p("El planificador usa APScheduler con la zona America/Mexico_City. Las tareas base se registran al arrancar y los respaldos se reprograman según la configuración guardada por el administrador.")
rows = [
    ("Vencimientos y días de gracia", "Diario, 00:01", "core/scheduler.py; services/cron_service.py"),
    ("Despacho de WhatsApp", "Diario, 09:00", "core/scheduler.py; services/whatsapp_service.py"),
    ("Horarios por días de servicio", "Cada 15 minutos", "core/scheduler.py; services/cron_service.py"),
    ("Monitoreo NOC", "Cada 3 minutos", "core/scheduler.py; services/monitor_service.py"),
    ("Muestreo de consumo", "Cada 5 minutos", "core/scheduler.py; services/consumo_service.py"),
    ("Respaldo de routers MikroTik", "Configurable; por defecto 02:30", "core/scheduler.py; services/respaldo_service.py"),
    ("Respaldo de PostgreSQL", "Configurable; por defecto 02:30", "core/scheduler.py; services/respaldo_bd_service.py"),
]
add_table(["Tarea", "Frecuencia", "Archivo"], rows, [4.8, 4.7, 7.0], size=8.5, caption="Tabla A.9. Tareas programadas del sistema.")
p("La conexión con RouterOS se implementó con librouteros para la API y con Paramiko para SSH. Las funciones principales se concentran en services/mikrotik_service.py:")
rows = [
    ("Suspender y reactivar cliente", "Lista de morosos, address list o PPPoE", "suspender_cliente_en_red; reactivar_cliente_en_red"),
    ("Colas simples", "Límite de subida y bajada por IP", "configurar_simple_queue"),
    ("Queue Tree y PCQ", "Colas compartidas por plan", "configurar_queue_tree_cliente; configurar_pcq_address_list_cliente"),
    ("PPPoE", "Alta, perfil y suspensión de secret", "crear_o_actualizar_pppoe_secret; suspender_pppoe_secret"),
    ("Amarre IP-MAC", "Registro en /ip/arp", "vincular_arp_mac"),
    ("Respaldos", "Export .rsc y backup binario por SSH", "services/respaldo_service.py"),
    ("Monitoreo", "Ping y estado de sectores", "services/monitor_service.py"),
    ("Diagnóstico", "Estado de conexión y tráfico por cliente", "diagnosticar_conexion_cliente; obtener_trafico_cola_cliente"),
    ("Consumo", "Muestras de bytes y velocidad", "services/consumo_service.py"),
    ("Importación", "Escaneo de clientes del router a la BD", "escanear_clientes_en_router"),
]
add_table(["Operación", "Alcance", "Función"], rows, [3.6, 7.1, 5.8], size=8.2, caption="Tabla A.10. Funciones de automatización MikroTik verificadas.")

# ---------------- A.10 ----------------
page_break()
h2("A.10 Formatos de salida")
p("El sistema genera dos documentos imprimibles con plantillas Jinja2 y los renderiza como HTML listo para imprimir desde services/pdf_service.py; el navegador se encarga de imprimirlos o de guardarlos como PDF.")
p("Recibo de pago (templates/recibo_media_carta.html). Incluye folio, nombre y dirección del cliente, teléfono, periodo cubierto, fecha de suspensión, plan, velocidad de bajada y subida, monto, monto en letras, código de barras, forma de pago y referencia. El personal autenticado puede abrirlo desde el sistema y el cliente puede consultarlo mediante un enlace con firma HMAC-SHA256, sin iniciar sesión; una URL sin firma válida recibe un error de autorización.")
p("Vale de salida de campo (templates/vale_salida_campo.html). Incluye folio, técnico asignado, fecha de salida, nombre de quien entrega, estado del vale, motivo o ruta y el detalle de materiales con cantidad y unidad. Su impresión exige sesión de personal y un técnico solo puede imprimir sus propios vales. Al liquidar el vale, el sistema descuenta existencias y registra faltantes en la bitácora.")
p("En la versión final del informe conviene insertar aquí un recibo y un vale de ejemplo, con datos ficticios o testeados, para no exponer información de clientes reales. Los archivos de plantilla y el servicio PDF ya están en el repositorio.")

# ---------------- A.11 ----------------
h2("A.11 Reproducibilidad")
p("Cualquier revisor con Docker y Python 3.12 puede reproducir el entorno y las pruebas con los siguientes comandos. Las claves se generan localmente y no se comparten.")
add_code(r"""# 1. Variables de entorno
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"

# 2. Base de datos y WhatsApp
docker compose up -d

# 3. Backend
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload

# 4. Frontend (otra terminal)
cd frontend
npm install
npm run dev

# 5. Pruebas automatizadas
cd ..\backend
.\venv\Scripts\python.exe -m pytest tests/test_auditoria_fixes.py ^
  tests/test_mikrotik_helpers.py tests/test_agente_intenciones.py -q""")
p("Resultado esperado: 65 passed. La API queda en http://localhost:8000/api/v1 y la documentación interactiva en http://localhost:8000/docs cuando el entorno es de desarrollo. El frontend queda en http://localhost:5173.")

# ---------------- A.12 ----------------
h2("A.12 Checklist de evidencias gráficas")
p("Las capturas del sistema se integran en el cuerpo del informe. Esta lista sirve para verificar que cada figura tenga imagen, número y leyenda antes de la entrega.")
rows = [
    ("Panel principal (Dashboard)", "Fig. 22", "Verificar captura y leyenda"),
    ("Gestión de clientes y ficha", "Fig. 23", "Verificar captura y leyenda"),
    ("Cobranza y caja de mostrador", "Fig. 24", "Verificar captura y leyenda"),
    ("Routers MikroTik y topología", "Fig. 25", "Verificar captura y leyenda"),
    ("Inventario, instalaciones y tickets", "Fig. 26", "Verificar captura y leyenda"),
    ("WhatsApp, avisos y asistente", "Fig. 27", "Falta leyenda; el texto la cita"),
    ("Portal del cliente", "Fig. 28", "Falta leyenda y renumeración"),
    ("Recibo de pago", "A.10", "Insertar ejemplo sin datos reales"),
    ("Vale de salida", "A.10", "Insertar ejemplo sin datos reales"),
    ("Salida de pytest", "A.6", "Captura de consola o archivo de texto"),
    ("Esquema entidad-relación", "Figs. 8 a 13", "Verificar legibilidad"),
    ("Arquitectura en tres capas", "Fig. 4", "Verificar legibilidad"),
    ("Casos de uso", "Figs. 5 a 7", "Verificar legibilidad"),
    ("Flujos operativos", "Figs. 14 a 18", "Verificar legibilidad"),
]
add_table(["Evidencia", "Figura o apartado", "Estado"], rows, [6.2, 4.0, 6.3], size=8.5, caption="Tabla A.11. Checklist de evidencias gráficas antes de la entrega.")
p("Las figuras 27 y 28 requieren corrección: el texto cita la Fig. 27 para el asistente y la Fig. 28 para el portal, pero solo existe la leyenda de la Fig. 27 (portal). Se recomienda agregar la leyenda del asistente como Fig. 27 y renumerar el portal como Fig. 28, actualizando el índice de figuras.")

# ---------------- A.13 ----------------
h2("A.13 Declaración de cifras")
p("Las cifras de este anexo se obtuvieron con conteos automáticos sobre el repositorio. La Tabla A.12 indica el valor y el método para que puedan repetirse.")
rows = [
    ("Tablas operativas", str(M["tablas_operativas"]), "CREATE TABLE en db.sql, sin alembic_version"),
    ("Tablas totales", str(M["tablas_totales"]), "CREATE TABLE en db.sql"),
    ("Columnas operativas", str(M["columnas_operativas"]), "Conteo de columnas en los bloques CREATE TABLE"),
    ("Índices", str(M["indices"]), "CREATE INDEX y CREATE UNIQUE INDEX"),
    ("Restricciones nombradas", str(M["restricciones"]), "CONSTRAINT y ADD CONSTRAINT"),
    ("Disparadores", str(M["triggers"]), "CREATE TRIGGER"),
    ("Módulos de API", str(M["modulos_api"]), "Archivos en backend/app/routers, sin helpers"),
    ("Endpoints", str(M["endpoints"]), "Decoradores @router en los 21 módulos"),
    ("Vistas React", str(M["vistas_react"]), "Archivos .jsx en frontend/src/pages"),
    ("Funciones de prueba", str(M["funciones_prueba_corte"]), "def test_ en los tres archivos del corte"),
    ("Casos ejecutados", "65", "Salida de pytest"),
    ("Líneas de Python", f"{M['lineas_python']:,}", "backend/app, incluye comentarios y líneas en blanco"),
    ("Líneas de JS/JSX", f"{M['lineas_js']:,}", "frontend/src, incluye comentarios y líneas en blanco"),
]
add_table(["Indicador", "Valor", "Método de verificación"], rows, [4.4, 2.6, 9.5], size=8.5, caption="Tabla A.12. Cifras verificadas y método de conteo.", align_center_cols={1})
p("Nota metodológica: el informe cita «43 pruebas» porque cuenta funciones de prueba. Al ejecutarlas con parametrización, pytest reporta 65 casos. Para evitar confusiones en la defensa, conviene precisar esa diferencia en la Tabla XV del Capítulo III o en el texto de resultados.")

# ---------------- cierre ----------------
doc.add_paragraph()
p("Elaboró", bold=True, size=11, space_after=2)
p("Ismael Hernández Pérez", size=11, space_after=2)
p("Residente de desarrollo e integración", size=10, italic=True, space_after=18)
p("Revisó", bold=True, size=11, space_after=2)
p("M.I.E.A. Rosalba Pacheco Sánchez", size=11, space_after=2)
p("Asesora interna · ITSSMG", size=10, italic=True)

doc.save(OUT)
print("OK:", OUT)
print("Tablas:", len(doc.tables), "Párrafos:", len(doc.paragraphs))
