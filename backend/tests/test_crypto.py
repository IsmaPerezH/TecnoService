import os
import pytest
from cryptography.fernet import Fernet

_TEST_KEY = Fernet.generate_key().decode()
os.environ["ENCRYPTION_KEY"] = _TEST_KEY
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_only_not_for_production")

from app.core.crypto import encrypt_secret, decrypt_secret, is_encrypted  # noqa: E402


class TestEncryptDecrypt:
    def test_round_trip_contrasena_simple(self):
        original = "mikrotik_pass_123"
        assert decrypt_secret(encrypt_secret(original)) == original

    def test_round_trip_contrasena_especiales(self):
        original = "P@$$w0rd!#%^&*()"
        assert decrypt_secret(encrypt_secret(original)) == original

    def test_round_trip_unicode(self):
        original = "contraseña_áéíóú_ñ"
        assert decrypt_secret(encrypt_secret(original)) == original

    def test_round_trip_pppoe_secret(self):
        original = "cliente_internet_001"
        assert decrypt_secret(encrypt_secret(original)) == original

    def test_string_vacio_no_se_cifra(self):
        assert encrypt_secret("") == ""
        assert decrypt_secret("") == ""

    def test_token_diferente_cada_vez(self):
        original = "misma_contrasena"
        t1 = encrypt_secret(original)
        t2 = encrypt_secret(original)
        assert t1 != t2
        assert decrypt_secret(t1) == original
        assert decrypt_secret(t2) == original

    def test_token_no_es_texto_plano(self):
        original = "secreto_router"
        token = encrypt_secret(original)
        assert token != original
        assert len(token) > len(original)


class TestIsEncrypted:
    def test_token_real_detectado(self):
        token = encrypt_secret("valor_cualquiera")
        assert is_encrypted(token) is True

    def test_texto_plano_no_detectado(self):
        assert is_encrypted("mi_contrasena_plana") is False

    def test_string_vacio_es_false(self):
        assert is_encrypted("") is False

    def test_none_es_false(self):
        assert is_encrypted(None) is False  # type: ignore[arg-type]

    def test_prefijo_fernet_correcto(self):
        token = encrypt_secret("prueba")
        assert token.startswith("gAAAAA")


class TestDecryptErrors:
    def test_token_corrupto_lanza_value_error(self):
        with pytest.raises(ValueError, match="No se pudo descifrar"):
            decrypt_secret("gAAAAA_token_invalido_completamente")

    def test_texto_plano_como_token_lanza_value_error(self):
        with pytest.raises(ValueError):
            decrypt_secret("esto_no_es_un_token_fernet")

    def test_token_truncado_lanza_value_error(self):
        token = encrypt_secret("algo_para_truncar")
        with pytest.raises(ValueError):
            decrypt_secret(token[:15])
