import re
from typing import Self

from pydantic import (
    AnyHttpUrl,
    Field,
    FiniteFloat,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from edstem_mcp import keychain
from edstem_mcp.errors import AuthError

_UNSET_TOKEN = SecretStr("")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EDSTEM_", hide_input_in_errors=True)

    base_url: AnyHttpUrl = AnyHttpUrl("https://au.edstem.org/api")
    timeout_s: FiniteFloat = Field(default=15, gt=0)
    token: SecretStr = Field(default_factory=lambda: _UNSET_TOKEN)

    @property
    def credential_url(self) -> str:
        return str(self.base_url).rstrip("/")

    @field_validator("base_url")
    @classmethod
    def require_https(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if url.scheme != "https":
            raise ValueError("EDSTEM_BASE_URL must use HTTPS.")
        return url

    @model_validator(mode="after")
    def load_and_validate_token(self) -> Self:
        # Keep an explicitly empty EDSTEM_TOKEN distinct from an omitted one.
        value = self.token.get_secret_value()
        if self.token is _UNSET_TOKEN:
            value = keychain.load_token(self.credential_url)
        if not value:
            raise AuthError(
                "Set EDSTEM_TOKEN to your personal Ed API key or run setup on macOS."
            )
        if not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", value):
            raise AuthError(
                "The EdStem key is not a valid Bearer token. Check EDSTEM_TOKEN or run setup."
            )
        self.token = SecretStr(value)
        return self
