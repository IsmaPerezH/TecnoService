"""Carga y centraliza la configuración del sistema desde las variables de entorno."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parámetros de conexión, seguridad, MikroTik, WhatsApp y portal."""
    PROJECT_NAME: str = "TSEE - Sistema de Gestion Integral"
    API_VERSION: str = "v1"
    ENVIRONMENT: str = "development"
    PORT: int = 8000

    DATABASE_URL: str
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALGORITHM: str = "HS256"
    ENCRYPTION_KEY: str

    MIKROTIK_HOST: str = "192.168.88.1"
    MIKROTIK_USER: str = "admin"
    MIKROTIK_PASSWORD: str = ""
    MIKROTIK_PORT: int = 8728
    BACKUPS_MIKROTIK_DIR: str = ""
    BACKUPS_BD_DIR: str = ""
    PG_DUMP_BIN: str = ""
    POSTGRES_DOCKER_CONTAINER: str = "tsee_postgres"
    RCLONE_BIN: str = ""

    WHATSAPP_API_URL: str = "http://localhost:8080"
    WHATSAPP_API_KEY: str = ""
    WHATSAPP_ADMIN_NUMEROS: str = ""

    DIAS_GRACIA: int = 5

    # Datos bancarios y soporte para el portal del cliente
    BANCO_NOMBRE: str = ""
    BANCO_TITULAR: str = ""
    BANCO_CLABE: str = ""
    BANCO_CUENTA: str = ""
    BANCO_SUCURSAL: str = ""
    WHATSAPP_SOPORTE: str = ""

    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    TRUSTED_PROXIES: str = ""

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def cors_origins(self) -> list[str]:
        """Devuelve la lista de direcciones web autorizadas para consumir la API."""
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        """Indica si el sistema está corriendo en modo de desarrollo."""
        return self.ENVIRONMENT == "development"

    @property
    def api_prefix(self) -> str:
        """Arma el prefijo base de las rutas de la API según la versión."""
        return f"/api/{self.API_VERSION}"


@lru_cache()
def get_settings() -> Settings:
    """Devuelve una única instancia en memoria de la configuración."""
    return Settings()


settings = get_settings()
