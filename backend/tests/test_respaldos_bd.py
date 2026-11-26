import gzip
import hashlib
import os
from types import SimpleNamespace
import pytest
from cryptography.fernet import Fernet

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://tsee_user:mi_clave%402026@localhost:5432/tecno_service")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.services import respaldo_bd_service  # noqa: E402


class TestRespaldosBaseDatos:
    def test_parsear_database_url_asyncpg(self):
        parsed = respaldo_bd_service.parsear_database_url(
            "postgresql+asyncpg://tsee_user:clave%40%232026@127.0.0.1:5433/tecno_service"
        )
        assert parsed["host"] == "127.0.0.1"
        assert parsed["port"] == 5433
        assert parsed["user"] == "tsee_user"
        assert parsed["password"] == "clave@#2026"
        assert parsed["database"] == "tecno_service"

    def test_guardar_y_leer_configuracion_bd_y_rechazar_inseguros(self, tmp_path, monkeypatch):
        cfg_file = tmp_path / "respaldos_bd_config.json"
        monkeypatch.setattr(respaldo_bd_service, "CONFIG_BD_PATH", str(cfg_file))

        guardado = respaldo_bd_service.guardar_configuracion_respaldos_bd({
            "habilitado": True,
            "frecuencia": "semanal",
            "hora_ejecucion": "04:15",
            "dia_semana": 2,
            "comprimir": True,
            "retencion_dias": 45,
            "drive_habilitado": True,
            "rclone_remote": "gdrive:",
            "rclone_carpeta": "TSEE/BackupsBD",
        })
        assert guardado["frecuencia"] == "semanal"
        assert guardado["rclone_remote"] == "gdrive"
        assert guardado["rclone_carpeta"] == "TSEE/BackupsBD"

        leido = respaldo_bd_service.obtener_configuracion_respaldos_bd()
        assert leido["hora_ejecucion"] == "04:15"
        assert leido["retencion_dias"] == 45

        with pytest.raises(ValueError):
            respaldo_bd_service.guardar_configuracion_respaldos_bd({"rclone_remote": "gdrive;rm -rf /"})
        with pytest.raises(ValueError):
            respaldo_bd_service.guardar_configuracion_respaldos_bd({"rclone_carpeta": "carpeta$(whoami)"})

    def test_resolver_archivo_respaldo_bd_bloquea_path_traversal(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            respaldo_bd_service.settings,
            "BACKUPS_BD_DIR",
            str(tmp_path),
            raising=False,
        )
        secreto = tmp_path.parent / "secreto.sql"
        secreto.write_text("-- secreto", encoding="utf-8")

        rsp_malo = SimpleNamespace(archivo="../secreto.sql")
        with pytest.raises(FileNotFoundError):
            respaldo_bd_service.resolver_archivo_respaldo_bd(rsp_malo)

    def test_generar_dump_sync_comprimido_con_mock_pg_dump(self, tmp_path, monkeypatch):
        sql_ejemplo = (
            "-- PostgreSQL database dump\n"
            "CREATE TABLE ejemplo (id integer PRIMARY KEY);\n"
            "INSERT INTO ejemplo VALUES (1);\n"
        ).encode("utf-8")

        monkeypatch.setattr(respaldo_bd_service, "_encontrar_pg_dump", lambda: "/usr/bin/pg_dump")

        llamadas = []

        def fake_run(cmd, capture_output=False, env=None, timeout=None):
            llamadas.append((cmd, env))
            return SimpleNamespace(returncode=0, stdout=sql_ejemplo, stderr=b"")

        monkeypatch.setattr(respaldo_bd_service.subprocess, "run", fake_run)

        destino = tmp_path / "20261119_080000_tecno_service.sql.gz"
        params = {
            "host": "127.0.0.1",
            "port": 5432,
            "user": "tsee_user",
            "password": "MiPasswordSecreta",
            "database": "tecno_service",
        }
        info = respaldo_bd_service._generar_dump_sync(params, str(destino), comprimir=True)

        assert info["metodo"] == "pg_dump"
        assert info["archivo"] == "20261119_080000_tecno_service.sql.gz"
        assert destino.is_file()
        crudo = destino.read_bytes()
        assert info["tamano_bytes"] == len(crudo)
        assert info["sha256"] == hashlib.sha256(crudo).hexdigest()
        assert gzip.decompress(crudo) == sql_ejemplo
        assert "MiPasswordSecreta" not in " ".join(llamadas[0][0])
        assert llamadas[0][1]["PGPASSWORD"] == "MiPasswordSecreta"

    def test_generar_dump_sync_fallback_docker(self, tmp_path, monkeypatch):
        sql_ejemplo = (
            "-- PostgreSQL database dump via docker\n"
            "CREATE TABLE clientes (id integer);\n"
        ).encode("utf-8")

        monkeypatch.setattr(respaldo_bd_service, "_encontrar_pg_dump", lambda: None)
        monkeypatch.setattr(respaldo_bd_service, "_encontrar_docker", lambda: "docker.exe")
        monkeypatch.setattr(respaldo_bd_service, "_contenedor_postgres_corriendo", lambda d, c: True)

        cmds = []

        def fake_run(cmd, capture_output=False, env=None, timeout=None):
            cmds.append(cmd)
            return SimpleNamespace(returncode=0, stdout=sql_ejemplo, stderr=b"")

        monkeypatch.setattr(respaldo_bd_service.subprocess, "run", fake_run)

        destino = tmp_path / "20261119_080100_tecno_service.sql"
        params = {
            "host": "localhost",
            "port": 5432,
            "user": "tsee_user",
            "password": "pwd",
            "database": "tecno_service",
        }
        info = respaldo_bd_service._generar_dump_sync(params, str(destino), comprimir=False)

        assert info["metodo"] == "docker_pg_dump"
        assert destino.read_bytes() == sql_ejemplo
        assert cmds[0][0] == "docker.exe"
        assert "tsee_postgres" in cmds[0]
