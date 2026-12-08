import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from app.config import settings
from app.database import AsyncSessionLocal

TABLAS_OPERATIVAS = [
    "comentarios_ticket",
    "tickets",
    "detalle_orden_servicio",
    "ordenes_servicio",
    "equipos_cliente",
    "detalle_vales_salida",
    "vales_salida_campo",
    "stock_tecnicos",
    "detalle_venta",
    "ventas",
    "movimientos_inventario",
    "precios_producto",
    "productos",
    "promesas_pago",
    "notificaciones",
    "pagos",
    "consumo_clientes",
    "historial_estado_cliente",
    "clientes",
    "titulares",
    "sector_incidentes",
    "sectores",
    "respaldos_mikrotik",
    "respaldos_bd",
    "routers",
    "planes",
    "logs_auditoria",
]


async def limpiar_bd() -> None:
    async with AsyncSessionLocal() as sesion:
        tablas_existentes = (
            await sesion.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        ).scalars().all()

        a_truncar = [t for t in TABLAS_OPERATIVAS if t in tablas_existentes]
        if a_truncar:
            sql_truncate = f"TRUNCATE TABLE {', '.join(a_truncar)} RESTART IDENTITY CASCADE;"
            await sesion.execute(text(sql_truncate))

        await sesion.execute(
            text("DELETE FROM usuarios WHERE nombre_usuario NOT IN ('admin', 'sistema');")
        )
        await sesion.execute(
            text("UPDATE usuarios SET activo = TRUE WHERE nombre_usuario IN ('admin', 'sistema');")
        )
        await sesion.execute(
            text("SELECT setval(pg_get_serial_sequence('usuarios', 'id'), COALESCE((SELECT MAX(id) FROM usuarios), 1), true);")
        )

        await sesion.commit()

        print("Resumen de base de datos limpia:")
        for t in sorted(tablas_existentes):
            cnt = (await sesion.execute(text(f'SELECT COUNT(*) FROM "{t}"'))).scalar()
            print(f"  {t}: {cnt} registros")

        admin = (
            await sesion.execute(
                text("SELECT id, nombre_usuario, nombre, apellido, rol_id, activo FROM usuarios")
            )
        ).all()
        print("Usuarios restantes:", admin)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vacía tablas operativas de la BD TSEE conservando admin y sistema.")
    parser.add_argument(
        "--confirmar",
        action="store_true",
        help="Requerido para confirmar el borrado destructivo de datos operativos.",
    )
    parser.add_argument(
        "--forzar-produccion",
        action="store_true",
        help="Permite ejecutar el borrado aun cuando ENVIRONMENT != development.",
    )
    args = parser.parse_args()
    if not args.confirmar:
        print("Operación abortada: debes pasar --confirmar para ejecutar el truncado.")
        sys.exit(1)
    if not settings.is_development and not args.forzar_produccion:
        print("Operación abortada: entorno no es 'development'. Usa --forzar-produccion si estás seguro.")
        sys.exit(1)
    asyncio.run(limpiar_bd())
