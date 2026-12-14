"""物料新增、修改、详情和列表业务。"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.create_material_dto import CreateMaterialDTO
from app.domain.dto.update_material_dto import UpdateMaterialDTO
from app.entity.material_do import MaterialDO
from app.repository.material_repository import MaterialRepository


class MaterialService:
    """处理物料业务，通过公共命令执行器保存变更与审计。"""

    def __init__(self, repository: MaterialRepository) -> None:
        self.repository = repository

    @staticmethod
    def _material_output(material: MaterialDO) -> dict[str, object]:
        """转换为可以保存为命令快照并返回的 JSON 数据。"""
        return {
            "id": str(material.id),
            "name": material.name,
            "specification": material.specification,
            "version": material.version,
            "created_at": material.created_at.isoformat(),
            "updated_at": material.updated_at.isoformat(),
        }

    def create_material(
        self,
        context: CommandContext,
        command: CreateMaterialDTO,
    ) -> CommandResultDTO:
        """新增物料，并记录创建后的资料快照。"""
        material = MaterialDO(name=command.data.name, specification=command.data.specification)

        # 刷新后才能取得 ID、初始版本和数据库生成的时间。
        self.repository.save(context.session, material)
        result = self._material_output(material)

        context.audit(
            AuditChangeDTO(
                target_type="material",
                target_id=str(material.id),
                after_version=material.version,
                details={"after": result},
            )
        )
        return CommandResultDTO(201, result)

    def update_material(
        self,
        context: CommandContext,
        command: UpdateMaterialDTO,
    ) -> CommandResultDTO:
        """锁定物料，校验版本，再保存资料和变更审计。"""
        material = self.repository.get_for_update(
            context.session,
            command.material_id,
        )
        if material is None:
            raise AppError(
                404,
                "material_not_found",
                "物料不存在",
            )
        # 比较页面读到的版本与数据库当前版本。
        context.expect_version(
            material.version,
            command.expected_version,
        )

        # PostgreSQL BIGINT 的最大值为 2**63 - 1。
        if material.version >= 2**63 - 1:
            raise AppError(
                409,
                "material_version_exhausted",
                "物料版本已达到上限",
            )

        before = self._material_output(material)
        previous_version = material.version

        material.name = command.data.name
        material.specification = command.data.specification
        material.version += 1
        material.updated_at = datetime.now(UTC)

        self.repository.save(context.session, material)
        after = self._material_output(material)

        context.audit(
            AuditChangeDTO(
                target_type="material",
                target_id=str(material.id),
                before_version=previous_version,
                after_version=material.version,
                details={"before": before, "after": after},
            )
        )
        return CommandResultDTO(200, after)

    def get_material(
        self,
        session: Session,
        material_id: UUID,
    ) -> dict[str, object]:
        """查询物料详情，记录缺失时返回明确错误。"""
        material = self.repository.get(session, material_id)

        if material is None:
            raise AppError(
                404,
                "material_not_found",
                "物料不存在",
            )
        return self._material_output(material)

    def list_materials(
        self,
        session: Session,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> dict[str, object]:
        """校验分页条件，返回当前页的物料资料。"""
        # type 检查同时排除 bool，偏移量上限对齐 PostgreSQL BIGINT。
        if (
            type(offset) is not int
            or not 0 <= offset <= 2**63 - 1
            or type(limit) is not int
            or not 1 <= limit <= 100
        ):
            raise AppError(
                422,
                "invalid_pagination",
                "分页参数不合法",
            )
        materials = self.repository.list(
            session,
            offset=offset,
            limit=limit,
        )

        return {
            "items": [self._material_output(material) for material in materials],
            "offset": offset,
            "limit": limit,
        }
