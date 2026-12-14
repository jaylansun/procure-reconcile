"""创建独立导入批次。"""

from uuid import UUID

from app.domain.dto.command_dto import CommandDTO


class CreateJobDTO(CommandDTO):
    """原件先经过上传校验，再按文件标识排队。"""

    file_id: UUID
