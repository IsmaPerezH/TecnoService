import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.core import scheduler as scheduler_mod  # noqa: E402
from app.models.routers import RespaldoMikrotik  # noqa: E402
from app.routers import respaldos as respaldos_router  # noqa: E402
from app.schemas.routers import RespaldoMikrotikConfigSchema, RouterConexionDTO  # noqa: E402
from app.services import respaldo_service  # noqa: E402


class TestConfiguracionYSeguridadRespaldos:
    def test_guardar_y_leer_configuracion(self, tmp_path, monkeypatch):
        cfg_file = tmp_path / "respaldos_config.json"
        monkeypatch.setattr(respaldo_service, "CONFIG_PATH", str(cfg_file))

        guardado = respaldo_service.guardar_configuracion_respaldos({
            "habilitado": True,
            "frecuencia": "semanal",
            "hora_ejecucion": "03:15",
            "dia_semana": 2,
            "incluir_binario": True,
            "incluir_sensibles": False,
            "retencion_dias": 45,
            "drive_habilitado": True,
            "rclone_remote": "gdrive:",
            "rclone_carpeta": "/Backups/TSEE/",
        })
        assert guardado["rclone_remote"] == "gdrive"
        assert guardado["rclone_carpeta"] == "Backups/TSEE"
        assert guardado["frecuencia"] == "semanal"

        leido = respaldo_service.obtener_configuracion_respaldos()
        assert leido["hora_ejecucion"] == "03:15"
        assert leido["retencion_dias"] == 45
        assert leido["drive_habilitado"] is True

    def test_rechaza_nombre_remoto_y_carpeta_inseguros(self):
        with pytest.raises(ValueError):
            respaldo_service.limpiar_nombre_remote("gdrive; rm -rf /")
        with pytest.raises(ValueError):
            respaldo_service.limpiar_carpeta_drive("carpeta$(whoami)")
        assert respaldo_service.limpiar_carpeta_drive("../privado/MikroTik") == "privado/MikroTik"

    def test_resolver_archivo_bloquea_path_traversal(self, tmp_path, monkeypatch):
        backup_root = tmp_path / "backups"
        carpeta = backup_root / "1_Core"
        carpeta.mkdir(parents=True)
        archivo_valido = carpeta / "core.rsc"
        archivo_valido.write_text("# RouterOS export\n", encoding="utf-8")

        secreto_fuera = tmp_path / "secreto.txt"
        secreto_fuera.write_text("no debe leerse", encoding="utf-8")

        monkeypatch.setattr(respaldo_service, "obtener_directorio_respaldos", lambda: str(backup_root))

        bueno = RespaldoMikrotik(
            router_nombre="Core",
            router_host="192.168.10.1",
            subcarpeta="1_Core",
            archivo_rsc="core.rsc",
        )
        ruta, nombre = respaldo_service.resolver_archivo_respaldo(bueno, "rsc")
        assert nombre == "core.rsc"
        assert os.path.isfile(ruta)

        malo = RespaldoMikrotik(
            router_nombre="Core",
            router_host="192.168.10.1",
            subcarpeta="..",
            archivo_rsc="secreto.txt",
        )
        with pytest.raises(FileNotFoundError):
            respaldo_service.resolver_archivo_respaldo(malo, "rsc")


class TestExtraccionSSHYSFTP:
    def test_extraccion_rsc_y_backup_con_fallback_ros6(self, tmp_path, monkeypatch):
        monkeypatch.setattr(respaldo_service, "obtener_directorio_respaldos", lambda: str(tmp_path))

        comandos_ejecutados = []
        archivos_sftp_eliminados = []

        class _FakeChan:
            def settimeout(self, t):
                pass

        class _FakeStream:
            def __init__(self, contenido: bytes):
                self._contenido = contenido
                self.channel = _FakeChan()

            def read(self):
                return self._contenido

        class _FakeSFTP:
            def stat(self, path):
                if path.endswith(".backup"):
                    return SimpleNamespace(st_size=128)
                raise OSError("not found")

            def get(self, remote_path, local_path):
                with open(local_path, "wb") as f:
                    f.write(b"MIKROTIK_BINARY_BACKUP_DATA")

            def remove(self, remote_path):
                archivos_sftp_eliminados.append(remote_path)

            def close(self):
                pass

        class _FakeSSH:
            def set_missing_host_key_policy(self, policy):
                pass

            def connect(self, **kwargs):
                assert kwargs["port"] == 2222

            def exec_command(self, cmd, timeout=45):
                comandos_ejecutados.append(cmd)
                if cmd == "/export show-sensitive":
                    return None, _FakeStream(b"expected end of command (line 1 column 9)"), _FakeStream(b"")
                if cmd == "/export":
                    return None, _FakeStream(b"# by RouterOS 6.49\n/interface ethernet\nset ether1 name=WAN\n"), _FakeStream(b"")
                return None, _FakeStream(b"Configuration backup saved"), _FakeStream(b"")

            def open_sftp(self):
                return _FakeSFTP()

            def close(self):
                pass

        monkeypatch.setattr(respaldo_service.paramiko, "SSHClient", _FakeSSH)

        dto = RouterConexionDTO(id=3, host="10.0.0.1", puerto=8728, puerto_ssh=2222, usuario="admin", password="123")
        res = respaldo_service._extraer_archivos_router_sync(
            dto,
            subcarpeta="3_Core",
            prefijo_archivo="20261116_Core",
            incluir_binario=True,
            incluir_sensibles=True,
        )

        assert "/export show-sensitive" in comandos_ejecutados
        assert "/export" in comandos_ejecutados
        assert res["archivo_rsc"] == "20261116_Core.rsc"
        assert res["archivo_backup"] == "20261116_Core.backup"
        assert os.path.isfile(res["ruta_rsc"])
        assert os.path.isfile(res["ruta_backup"])
        assert len(res["sha256_rsc"]) == 64
        assert len(archivos_sftp_eliminados) == 1
        assert res["error_parcial"] is None


class TestRcloneYGoogleDrive:
    def test_estado_rclone_detecta_binario_y_remotos(self, monkeypatch):
        monkeypatch.setattr(respaldo_service, "_encontrar_rclone", lambda: r"C:\rclone\rclone.exe")

        def _fake_run(cmd, **kwargs):
            if cmd[1] == "version":
                return SimpleNamespace(returncode=0, stdout="rclone v1.68.2\n- os/version: windows", stderr="")
            if cmd[1] == "listremotes":
                return SimpleNamespace(returncode=0, stdout="gdrive:\nrespaldos_nube:\n", stderr="")
            return SimpleNamespace(returncode=1, stdout="", stderr="unknown")

        monkeypatch.setattr(respaldo_service.subprocess, "run", _fake_run)

        estado = respaldo_service.obtener_estado_rclone("gdrive")
        assert estado["instalado"] is True
        assert estado["remotos"] == ["gdrive", "respaldos_nube"]
        assert estado["remoto_configurado_ok"] is True

        estado_falta = respaldo_service.obtener_estado_rclone("otro_remoto")
        assert estado_falta["remoto_configurado_ok"] is False

    def test_subida_rclone_construye_comando_seguro(self, tmp_path, monkeypatch):
        rsc = tmp_path / "core.rsc"
        rsc.write_text("# export", encoding="utf-8")
        monkeypatch.setattr(respaldo_service, "_encontrar_rclone", lambda: "/usr/bin/rclone")

        invocaciones = []

        def _fake_run(cmd, **kwargs):
            invocaciones.append(cmd)
            assert "shell" not in kwargs
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(respaldo_service.subprocess, "run", _fake_run)

        ok, destino, err = respaldo_service._subir_archivos_rclone_sync(
            [str(rsc)],
            remote="gdrive:",
            carpeta="/Respaldos-MikroTik/",
            subcarpeta="1_Core",
        )
        assert ok is True
        assert err is None
        assert destino == "gdrive:Respaldos-MikroTik/1_Core"
        assert invocaciones[0][:4] == ["/usr/bin/rclone", "copy", str(rsc), "gdrive:Respaldos-MikroTik/1_Core"]


class TestSchedulerYEndpointsRespaldo:
    def test_construir_trigger_frecuencias(self):
        trig_diario = scheduler_mod._construir_trigger_respaldos({"frecuencia": "diario", "hora_ejecucion": "04:15"})
        assert "hour='4'" in str(trig_diario)
        assert "minute='15'" in str(trig_diario)

        trig_12h = scheduler_mod._construir_trigger_respaldos({"frecuencia": "cada_12h", "hora_ejecucion": "02:30"})
        assert "hour='2,14'" in str(trig_12h)

        trig_sem = scheduler_mod._construir_trigger_respaldos({"frecuencia": "semanal", "hora_ejecucion": "01:00", "dia_semana": 6})
        assert "day_of_week='sun'" in str(trig_sem) or "day_of_week='6'" in str(trig_sem)

    @pytest.mark.asyncio
    async def test_endpoint_descargar_y_subir_drive(self, tmp_path, monkeypatch):
        backup_root = tmp_path / "backups"
        carpeta = backup_root / "1_Core"
        carpeta.mkdir(parents=True)
        archivo = carpeta / "core.rsc"
        archivo.write_text("# RouterOS", encoding="utf-8")
        monkeypatch.setattr(respaldo_service, "obtener_directorio_respaldos", lambda: str(backup_root))

        respaldo_obj = RespaldoMikrotik(
            id=11,
            router_id=1,
            router_nombre="Core",
            router_host="192.168.10.1",
            origen="manual",
            estado="ok",
            subcarpeta="1_Core",
            archivo_rsc="core.rsc",
            tamano_rsc_bytes=10,
            drive_estado="omitido",
            creado_en=datetime.now(timezone.utc),
        )

        mock_db = AsyncMock()
        mock_db.get.return_value = respaldo_obj
        admin = SimpleNamespace(id=1, rol_id=1)

        resp = await respaldos_router.descargar_archivo_respaldo(11, "rsc", admin, mock_db)
        assert resp.filename == "core.rsc"

        monkeypatch.setattr(
            respaldo_service,
            "_subir_archivos_rclone_sync",
            lambda *args, **kwargs: (False, "gdrive:Respaldos-MikroTik/1_Core", "rclone no configurado"),
        )
        with pytest.raises(HTTPException) as exc:
            await respaldos_router.reintentar_subida_drive(11, admin, mock_db)
        assert exc.value.status_code == 502

    @pytest.mark.asyncio
    async def test_retencion_conserva_ultimo_respaldo_bueno(self, tmp_path, monkeypatch):
        backup_root = tmp_path / "backups"
        carpeta = backup_root / "1_Core"
        carpeta.mkdir(parents=True)
        f1 = carpeta / "nuevo.rsc"
        f2 = carpeta / "antiguo.rsc"
        f1.write_text("# nuevo", encoding="utf-8")
        f2.write_text("# antiguo", encoding="utf-8")
        monkeypatch.setattr(respaldo_service, "obtener_directorio_respaldos", lambda: str(backup_root))

        ahora = datetime.now(timezone.utc)
        ultimo_bueno_pero_antiguo = RespaldoMikrotik(
            id=1,
            router_id=1,
            router_nombre="Core",
            router_host="10.0.0.1",
            estado="ok",
            subcarpeta="1_Core",
            archivo_rsc="nuevo.rsc",
            creado_en=ahora - timedelta(days=40),
        )
        segundo_antiguo = RespaldoMikrotik(
            id=2,
            router_id=1,
            router_nombre="Core",
            router_host="10.0.0.1",
            estado="ok",
            subcarpeta="1_Core",
            archivo_rsc="antiguo.rsc",
            creado_en=ahora - timedelta(days=45),
        )

        mock_res = MagicMock()
        mock_res.scalars.return_value.all.return_value = [ultimo_bueno_pero_antiguo, segundo_antiguo]
        mock_db = AsyncMock()
        mock_db.execute.return_value = mock_res

        eliminados = await respaldo_service.aplicar_retencion_local(mock_db, 30)
        assert eliminados == 1
        assert os.path.isfile(f1)
        assert not os.path.isfile(f2)
