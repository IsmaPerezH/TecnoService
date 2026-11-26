import os, sys, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.clientes import Notificacion, Cliente

async def main():
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(Notificacion).order_by(Notificacion.id.desc()).limit(25))
        for n in res.scalars().all():
            c = await db.get(Cliente, n.cliente_id)
            print(f"#{n.id} cli={n.cliente_id} tel={c.telefono if c else '-'} tipo={n.tipo.value} estado={n.estado.value} "
                  f"intentos={n.intentos} prog={n.programado_en} env={n.enviado_en} err={(n.error_mensaje or '')[:60]}")

asyncio.run(main())
