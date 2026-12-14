"""导入列表过滤和分页。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["queued", "running", "cancelled", "failed", "review", "reviewed", "linked"]


class JobListQO(BaseModel):
    """可按状态过滤已复核、待转单的任务。"""

    model_config = ConfigDict(extra="forbid")
    status: JobStatus | None = None
    offset: int = Field(default=0, ge=0, le=2**63 - 1)
    limit: int = Field(default=100, ge=1, le=100)
