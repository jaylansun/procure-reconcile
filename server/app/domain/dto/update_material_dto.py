"""修改物料的命令传输对象。"""

from uuid import UUID

from app.domain.dto.material_dto import MaterialDTO
from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class UpdateMaterialDTO(VersionedCommandDTO):
    """接收物料 ID、预期版本和修改后的完整资料。"""

    material_id: UUID
    data: MaterialDTO
