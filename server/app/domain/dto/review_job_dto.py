"""字段复核输入。"""

from app.domain.dto.candidate_dto import CandidateDTO
from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class ReviewJobDTO(VersionedCommandDTO):
    """人工核对后的当前完整字段，不触发业务确认。"""

    data: CandidateDTO
