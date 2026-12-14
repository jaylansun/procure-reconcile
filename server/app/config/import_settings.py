"""导入资源和联网模型配置。"""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ImportSettings(BaseSettings):
    """模型使用服务端私有配置。未配置时只产生规则候选。"""

    model_config = SettingsConfigDict(env_prefix="PROCURE_", env_file=".env", extra="ignore")
    pages: int = Field(default=24, ge=1, le=100, validation_alias="PROCURE_IMPORT_PAGES")
    pixels: int = Field(
        default=24_000_000, ge=50000, le=50_000_000, validation_alias="PROCURE_IMPORT_PIXELS"
    )
    cells: int = Field(default=12000, ge=10, le=50000, validation_alias="PROCURE_IMPORT_CELLS")
    timeout: int = Field(default=120, ge=10, le=600, validation_alias="PROCURE_IMPORT_TIMEOUT")
    model_endpoint: str = ""
    model_name: str = ""
    model_key: SecretStr = SecretStr("")
    model_vision: bool = False

    @property
    def configured(self):
        return bool(
            self.model_key.get_secret_value()
            and self.model_name.strip()
            and self.model_endpoint.startswith("https://")
        )
