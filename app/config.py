from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    youtube_client_id: str = ""
    youtube_client_secret: SecretStr = SecretStr("")
    youtube_redirect_uri: str = "http://localhost:8765/"
    youtube_refresh_token: SecretStr = SecretStr("")
    api_auth_token: SecretStr = SecretStr("")
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = ""
    max_upload_bytes: int = Field(default=104857600, gt=0)

    @property
    def youtube_configured(self) -> bool:
        return all((
            self.youtube_client_id,
            self.youtube_client_secret.get_secret_value(),
            self.youtube_refresh_token.get_secret_value(),
        ))


settings = Settings()
