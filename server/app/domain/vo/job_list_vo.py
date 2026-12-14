"""导入列表结果。"""

from pydantic import BaseModel

from app.domain.vo.job_vo import JobVO


class JobListVO(BaseModel):
    """返回当前分页。"""

    items: list[JobVO]
    offset: int
    limit: int
