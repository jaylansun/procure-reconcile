"""仅返回可安全导出的版本、环境类型和任务计数。"""

from pydantic import BaseModel, Field


class DiagnosticsVO(BaseModel):
    """当前采购 API 契约和兼容性所需的最少信息。"""

    contract: str
    api_version: str
    app_version: str
    schema_heads: list[str] = Field(alias="schema")
    postgres_major: int
    checkpoint_versions: list[int]
    environment: str
    jobs: dict[str, int]
