"""新增物料的命令传输对象。"""

from app.domain.dto.command_dto import CommandDTO
from app.domain.dto.material_dto import MaterialDTO


class CreateMaterialDTO(CommandDTO):
    """接收命令编号和待新增的物料资料。"""

    data: MaterialDTO
