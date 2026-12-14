"""导入任务摘要。"""

from pydantic import BaseModel

from app.domain.dto.candidate_dto import CandidateDTO
from app.domain.qo.job_list_qo import JobStatus


class JobVO(BaseModel):
    """任务公开状态，文件和业务单据仅通过稳定 ID 关联。"""

    id: str
    file_id: str
    filename: str
    status: JobStatus
    version: int
    error: str | None
    document_id: str | None
    created_at: str
    reviewed: CandidateDTO | None
