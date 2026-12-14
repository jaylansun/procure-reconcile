"""候选与复核共享结构。"""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.dto.candidate_line_dto import CandidateLineDTO, Text

MAX_CANDIDATE_LINES = 500


class CandidateDTO(BaseModel):
    """候选仅保存名称与原文证据，关联主数据仍由用户选择。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    supplier: Text = ""
    number: Text = ""
    document_date: Text = ""
    lines: list[CandidateLineDTO] = Field(default_factory=list, max_length=MAX_CANDIDATE_LINES)
    evidence_ids: list[Text] = Field(default_factory=list, max_length=100)
