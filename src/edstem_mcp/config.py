import re

from pydantic import AnyHttpUrl, Field, FiniteFloat, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from edstem_mcp.errors import AuthError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EDSTEM_", hide_input_in_errors=True)

    token: SecretStr = SecretStr("")
    base_url: AnyHttpUrl = AnyHttpUrl("https://au.edstem.org/api")
    timeout_s: FiniteFloat = Field(default=15, gt=0)

    @field_validator("base_url")
    @classmethod
    def require_https(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if url.scheme != "https":
            raise ValueError("EDSTEM_BASE_URL must use HTTPS.")
        return url

    @field_validator("token")
    @classmethod
    def validate_token(cls, token: SecretStr) -> SecretStr:
        value = token.get_secret_value()
        if not value:
            raise AuthError("Set EDSTEM_TOKEN to your personal Ed API key.")
        if not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", value):
            raise AuthError("EDSTEM_TOKEN is not a valid Bearer token.")
        return token
