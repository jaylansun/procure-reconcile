"""原件候选、修正历史及页级预览索引。"""

from app.domain.dto.candidate_dto import CandidateDTO
from app.domain.dto.evidence_dto import EvidenceDTO
from app.domain.vo.job_vo import JobVO


class JobDetailVO(JobVO):
    """页面预览独立加载，任务详情保留证据标识、重试历史与复核版本。"""

    provider: str
    parser_version: str | None = None
    evidence: list[EvidenceDTO]
    candidate: CandidateDTO
    pages: list[dict]
    issues: list[str]
    events: list[dict]
    history: list[dict]
    call: dict | None = None
