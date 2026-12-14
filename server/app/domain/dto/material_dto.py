from pydantic import BaseModel, ConfigDict, Field, field_validator


class MaterialDTO(BaseModel):
    """接收完整物料资料，校验名称和规格。"""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(min_length=1, max_length=200)
    specification: str | None = Field(default=None, max_length=200)

    @field_validator("name", "specification")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        """拒绝 PostgreSQL 无法保存的空字符和无效 Unicode。"""
        if value is None:
            return None

        if "\0" in value:
            raise ValueError("物料名称或规格不能包含空字符")

        try:
            value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise ValueError("物料名称或规格包含无效的 Unicode") from error
        return value
