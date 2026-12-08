"""Generación de reportes de Corte de Caja en formato Excel (.xlsx)."""

from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# Paleta sobria institucional TSEE
_NAVY = "0F1D33"
_SLATE_DARK = "0F172A"
_SLATE_TEXT = "1E293B"
_SLATE_MUTED = "64748B"
_SLATE_BORDER = "CBD5E1"
_LINEA_FILA = "E2E8F0"
_ZEBRA = "F8FAFC"
_HEADER_BG = "F1F5F9"
_TOTAL_BG = "EEF2F7"

_SIDE_FINO = Side(style="thin", color=_LINEA_FILA)
_SIDE_SUAVE = Side(style="thin", color=_SLATE_BORDER)
_SIDE_NAVY = Side(style="medium", color=_NAVY)
_SIDE_DOBLE = Side(style="double", color=_NAVY)

_BORDE_TARJETA_TOP = Border(left=_SIDE_SUAVE, right=_SIDE_SUAVE, top=_SIDE_SUAVE)
_BORDE_TARJETA_BOT = Border(left=_SIDE_SUAVE, right=_SIDE_SUAVE, bottom=_SIDE_SUAVE)
_BORDE_TH = Border(top=_SIDE_SUAVE, bottom=_SIDE_NAVY)
_BORDE_FILA = Border(bottom=_SIDE_FINO)
_BORDE_TOTAL = Border(top=_SIDE_SUAVE, bottom=_SIDE_DOBLE)

_FILL_NAVY = PatternFill(start_color=_NAVY, end_color=_NAVY, fill_type="solid")
_FILL_HEADER = PatternFill(start_color=_HEADER_BG, end_color=_HEADER_BG, fill_type="solid")
_FILL_ZEBRA = PatternFill(start_color=_ZEBRA, end_color=_ZEBRA, fill_type="solid")
_FILL_BLANCO = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
_FILL_TOTAL = PatternFill(start_color=_TOTAL_BG, end_color=_TOTAL_BG, fill_type="solid")

_FONT_BRAND = Font(name="Calibri", size=14, bold=True, color=_NAVY)
_FONT_BRAND_DOC = Font(name="Calibri", size=11, bold=True, color=_NAVY)
_FONT_BRAND_SUB = Font(name="Calibri", size=9, color=_SLATE_MUTED)
_BORDE_HEADER_BOT = Border(bottom=Side(style="medium", color=_NAVY))
_FONT_META = Font(name="Calibri", size=10, bold=True, color=_SLATE_TEXT)
_FONT_META_SUB = Font(name="Calibri", size=9, color=_SLATE_MUTED)
_FONT_CARD_LBL = Font(name="Calibri", size=9, color=_SLATE_MUTED)
_FONT_CARD_LBL_TOT = Font(name="Calibri", size=9, bold=True, color=_NAVY)
_FONT_CARD_VAL = Font(name="Calibri", size=12, bold=True, color=_SLATE_DARK)
_FONT_CARD_VAL_TOT = Font(name="Calibri", size=12.5, bold=True, color=_NAVY)
_FONT_SECCION = Font(name="Calibri", size=10.5, bold=True, color=_SLATE_DARK)
_FONT_TH = Font(name="Calibri", size=9.5, bold=True, color=_NAVY)
_FONT_DATA = Font(name="Calibri", size=10, color=_SLATE_TEXT)
_FONT_DATA_BOLD = Font(name="Calibri", size=10, bold=True, color=_SLATE_DARK)
_FONT_TOTAL = Font(name="Calibri", size=10.5, bold=True, color=_NAVY)

_FMT_MONEDA = '"$"#,##0.00'


def _estilizar_rango(ws, rango: str, *, fill=None, border=None, font=None, alignment=None) -> None:
    """Aplica relleno, borde, fuente y alineación a todas las celdas de un rango."""
    for fila in ws[rango]:
        for celda in fila:
            if fill is not None:
                celda.fill = fill
            if border is not None:
                celda.border = border
            if font is not None:
                celda.font = font
            if alignment is not None:
                celda.alignment = alignment


def _configurar_impresion(ws, horizontal: bool = False, filas_titulo: str | None = None) -> None:
    """Configura orientación, márgenes y ajuste a una página de ancho para impresión."""
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE if horizontal else ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = 0.45
    ws.page_margins.right = 0.45
    ws.page_margins.top = 0.5
    ws.page_margins.bottom = 0.5
    if filas_titulo:
        ws.print_title_rows = filas_titulo


def _ajustar_columnas(ws, anchos_min: dict[int, int] | None = None, ancho_max: int = 44) -> None:
    """Calcula el ancho de cada columna según el texto más largo respetando mínimos y máximos."""
    anchos_min = anchos_min or {}
    for col in range(1, ws.max_column + 1):
        letra = get_column_letter(col)
        largo = 0
        for fila in range(5, ws.max_row + 1):
            val = ws.cell(row=fila, column=col).value
            if val is None or (isinstance(val, str) and val.startswith("=")):
                continue
            largo = max(largo, len(str(val)))
        minimo = anchos_min.get(col, 12)
        ws.column_dimensions[letra].width = max(minimo, min(ancho_max, largo + 4))


def generar_excel_corte(
    corte: dict[str, Any],
    *,
    titulo_documento: str = "Corte de Caja",
    columna_persona: str = "Cliente",
    periodo_texto: str | None = None,
) -> bytes:
    """Construye un libro .xlsx con diseño ejecutivo limpio, resumen y movimientos."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Corte de Caja"
    ws.views.sheetView[0].showGridLines = False

    periodo = periodo_texto or str(corte.get("fecha") or "")
    multi_dia = int(corte.get("dias") or 1) > 1
    totales = corte.get("totales_por_metodo") or {}
    movimientos = corte.get("movimientos") or []
    total_ops = int(corte.get("total_operaciones") or 0)

    # Encabezado institucional limpio sobre fondo blanco (filas 1-2)
    ws.merge_cells("A1:D1")
    ws.merge_cells("E1:F1")
    ws.merge_cells("A2:F2")
    _estilizar_rango(ws, "A1:F2", fill=_FILL_BLANCO)
    _estilizar_rango(ws, "A2:F2", border=_BORDE_HEADER_BOT)

    ws["A1"] = "TECNO SERVICE EBEN-EZER"
    ws["A1"].font = _FONT_BRAND
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")

    ws["E1"] = titulo_documento.upper()
    ws["E1"].font = _FONT_BRAND_DOC
    ws["E1"].alignment = Alignment(horizontal="right", vertical="center")

    ws["A2"] = "Insurgentes 2 Prim sección · Villa Tejúpam de la Unión · RFC: CUPL901126IF7 · Tel: 9531281949 y 9512871670"
    ws["A2"].font = _FONT_BRAND_SUB
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center")

    ws.row_dimensions[1].height = 26
    ws.row_dimensions[2].height = 18
    ws.row_dimensions[3].height = 8

    # Metadatos del periodo (fila 4)
    ws.merge_cells("A4:D4")
    ws.merge_cells("E4:F4")
    ws["A4"] = f"Periodo: {periodo}   ·   Operaciones: {total_ops}"
    ws["A4"].font = _FONT_META
    ws["A4"].alignment = Alignment(horizontal="left", vertical="center")

    ws["E4"] = f"Emitido: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    ws["E4"].font = _FONT_META_SUB
    ws["E4"].alignment = Alignment(horizontal="right", vertical="center")
    ws.row_dimensions[4].height = 20
    ws.row_dimensions[5].height = 6

    # Resumen de totales de borde a borde A6:F7
    spei_y_otros = float(totales.get("spei_total") or 0) + float(totales.get("otros_total") or 0)
    etiqueta_spei = "SPEI / Depósitos" if float(totales.get("otros_total") or 0) > 0 else "Transferencias SPEI"
    tarjetas = [
        ("A6:B6", "A7:B7", "A6", "A7", "Efectivo", float(totales.get("efectivo_total") or 0), False),
        ("C6:C6", "C7:C7", "C6", "C7", etiqueta_spei, spei_y_otros, False),
        ("D6:D6", "D7:D7", "D6", "D7", "Tarjetas", float(totales.get("tarjeta_total") or 0), False),
        (
            "E6:F6",
            "E7:F7",
            "E6",
            "E7",
            "Total del periodo" if multi_dia else "Total del día",
            float(corte.get("gran_total") or 0),
            True,
        ),
    ]
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 26

    for rng_lbl, rng_val, cel_lbl, cel_val, etiqueta, monto, es_total in tarjetas:
        if ":" in rng_lbl and rng_lbl.split(":")[0] != rng_lbl.split(":")[1]:
            ws.merge_cells(rng_lbl)
            ws.merge_cells(rng_val)
        fondo = _FILL_TOTAL if es_total else _FILL_BLANCO
        _estilizar_rango(ws, rng_lbl, fill=fondo, border=_BORDE_TARJETA_TOP)
        _estilizar_rango(ws, rng_val, fill=fondo, border=_BORDE_TARJETA_BOT)

        ws[cel_lbl] = etiqueta
        ws[cel_lbl].font = _FONT_CARD_LBL_TOT if es_total else _FONT_CARD_LBL
        ws[cel_lbl].alignment = Alignment(horizontal="right" if es_total else "left", vertical="bottom", indent=1)

        ws[cel_val] = monto
        ws[cel_val].font = _FONT_CARD_VAL_TOT if es_total else _FONT_CARD_VAL
        ws[cel_val].number_format = _FMT_MONEDA
        ws[cel_val].alignment = Alignment(horizontal="right" if es_total else "left", vertical="center", indent=1)

    ws.row_dimensions[8].height = 12

    # Tabla de movimientos (sin freeze_panes para scroll libre)
    ws.merge_cells("A9:F9")
    ws["A9"] = "Detalle de movimientos"
    ws["A9"].font = _FONT_SECCION
    ws["A9"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[9].height = 20

    headers = [
        "Fecha y hora" if multi_dia else "Hora",
        "Folio",
        columna_persona,
        "Concepto",
        "Método",
        "Monto",
    ]
    fila_header = 10
    ws.row_dimensions[fila_header].height = 24
    for col_idx, texto in enumerate(headers, start=1):
        celda = ws.cell(row=fila_header, column=col_idx, value=texto)
        celda.font = _FONT_TH
        celda.fill = _FILL_HEADER
        celda.border = _BORDE_TH
        celda.alignment = Alignment(
            horizontal="right" if col_idx == 6 else "left",
            vertical="center",
        )

    def _texto_seguro(val) -> str:
        txt = str(val or "")
        return f"'{txt}" if txt and txt[0] in ("=", "+", "-", "@", "\t", "\r") else txt

    fila_inicio_datos = fila_header + 1
    fila_actual = fila_inicio_datos
    for idx_mov, mov in enumerate(movimientos):
        fecha_hora = (
            f"{mov.get('fecha', '')} {mov.get('hora', '')}".strip()
            if multi_dia
            else str(mov.get("hora") or "")
        )
        valores = [
            _texto_seguro(fecha_hora),
            _texto_seguro(mov.get("folio")),
            _texto_seguro(mov.get("cliente")),
            _texto_seguro(mov.get("concepto")),
            _texto_seguro(str(mov.get("metodo") or "").capitalize()),
            float(mov.get("monto") or 0),
        ]
        fondo_fila = _FILL_ZEBRA if idx_mov % 2 == 1 else _FILL_BLANCO
        ws.row_dimensions[fila_actual].height = 20

        for col_idx, val in enumerate(valores, start=1):
            celda = ws.cell(row=fila_actual, column=col_idx, value=val)
            celda.font = _FONT_DATA_BOLD if col_idx in (2, 6) else _FONT_DATA
            celda.fill = fondo_fila
            celda.border = _BORDE_FILA
            if col_idx == 6:
                celda.number_format = _FMT_MONEDA
                celda.alignment = Alignment(horizontal="right", vertical="center")
            else:
                celda.alignment = Alignment(horizontal="left", vertical="center")
        fila_actual += 1

    if movimientos:
        ws.row_dimensions[fila_actual].height = 24
        for col_idx in range(1, 7):
            c = ws.cell(row=fila_actual, column=col_idx)
            c.fill = _FILL_TOTAL
            c.border = _BORDE_TOTAL

        ws.cell(row=fila_actual, column=5, value="TOTAL").font = _FONT_TOTAL
        ws.cell(row=fila_actual, column=5).alignment = Alignment(horizontal="right", vertical="center")

        celda_suma = ws.cell(
            row=fila_actual,
            column=6,
            value=f"=SUM(F{fila_inicio_datos}:F{fila_actual - 1})",
        )
        celda_suma.font = _FONT_TOTAL
        celda_suma.number_format = _FMT_MONEDA
        celda_suma.alignment = Alignment(horizontal="right", vertical="center")
        ws.auto_filter.ref = f"A{fila_header}:F{fila_actual - 1}"
    else:
        ws.merge_cells(f"A{fila_actual}:F{fila_actual}")
        ws.row_dimensions[fila_actual].height = 26
        celda_vacio = ws.cell(
            row=fila_actual,
            column=1,
            value="Sin movimientos registrados en este periodo.",
        )
        celda_vacio.font = _FONT_META_SUB
        celda_vacio.alignment = Alignment(horizontal="center", vertical="center")

    _ajustar_columnas(
        ws,
        anchos_min={1: 18, 2: 16, 3: 26, 4: 32, 5: 14, 6: 17},
        ancho_max=46,
    )
    _configurar_impresion(ws, horizontal=False, filas_titulo=f"{fila_header}:{fila_header}")

    # Hoja 2: Totales por Día (solo cuando el corte abarca varios días)
    totales_dia = corte.get("totales_por_dia") or []
    if multi_dia and totales_dia:
        ws_dias = wb.create_sheet(title="Totales por Día")
        ws_dias.views.sheetView[0].showGridLines = False

        ws_dias.merge_cells("A1:C1")
        _estilizar_rango(ws_dias, "A1:C1", fill=_FILL_BLANCO, border=_BORDE_HEADER_BOT)
        ws_dias["A1"] = f"{titulo_documento.upper()} — TOTALES POR DÍA"
        ws_dias["A1"].font = _FONT_BRAND_DOC
        ws_dias["A1"].alignment = Alignment(horizontal="left", vertical="center")
        ws_dias.row_dimensions[1].height = 24

        ws_dias.merge_cells("A2:C2")
        ws_dias["A2"] = f"Periodo: {periodo}"
        ws_dias["A2"].font = _FONT_META_SUB
        ws_dias["A2"].alignment = Alignment(horizontal="left", vertical="center")
        ws_dias.row_dimensions[2].height = 18
        ws_dias.row_dimensions[3].height = 6

        ws_dias.row_dimensions[4].height = 24
        for col_idx, texto in enumerate(["Fecha", "Operaciones", "Total"], start=1):
            c = ws_dias.cell(row=4, column=col_idx, value=texto)
            c.font = _FONT_TH
            c.fill = _FILL_HEADER
            c.border = _BORDE_TH
            c.alignment = Alignment(horizontal="right" if col_idx > 1 else "left", vertical="center")

        fila_d = 5
        for idx_d, dia in enumerate(totales_dia):
            fondo_d = _FILL_ZEBRA if idx_d % 2 == 1 else _FILL_BLANCO
            ws_dias.row_dimensions[fila_d].height = 20
            c1 = ws_dias.cell(row=fila_d, column=1, value=str(dia.get("fecha") or ""))
            c2 = ws_dias.cell(row=fila_d, column=2, value=int(dia.get("operaciones") or 0))
            c3 = ws_dias.cell(row=fila_d, column=3, value=float(dia.get("total") or 0))
            c1.font = _FONT_DATA
            c2.font = _FONT_DATA
            c3.font = _FONT_DATA_BOLD
            c1.alignment = Alignment(horizontal="left", vertical="center")
            c2.alignment = Alignment(horizontal="right", vertical="center")
            c3.alignment = Alignment(horizontal="right", vertical="center")
            c3.number_format = _FMT_MONEDA
            for c in (c1, c2, c3):
                c.fill = fondo_d
                c.border = _BORDE_FILA
            fila_d += 1

        ws_dias.row_dimensions[fila_d].height = 24
        c_lbl = ws_dias.cell(row=fila_d, column=1, value="TOTAL")
        c_ops = ws_dias.cell(row=fila_d, column=2, value=f"=SUM(B5:B{fila_d - 1})")
        c_tot = ws_dias.cell(row=fila_d, column=3, value=f"=SUM(C5:C{fila_d - 1})")
        for c in (c_lbl, c_ops, c_tot):
            c.font = _FONT_TOTAL
            c.fill = _FILL_TOTAL
            c.border = _BORDE_TOTAL
        c_lbl.alignment = Alignment(horizontal="left", vertical="center")
        c_ops.alignment = Alignment(horizontal="right", vertical="center")
        c_tot.alignment = Alignment(horizontal="right", vertical="center")
        c_tot.number_format = _FMT_MONEDA

        _ajustar_columnas(ws_dias, anchos_min={1: 18, 2: 16, 3: 18}, ancho_max=28)
        _configurar_impresion(ws_dias, horizontal=False, filas_titulo="4:4")

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
