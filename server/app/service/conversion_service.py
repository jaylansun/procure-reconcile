"""物料换算的确认、查询及版本控制。"""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.common.order_fields import decimal_text
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.confirm_conversion_dto import ConfirmConversionDTO
from app.domain.qo.conversion_list_qo import ConversionListQO
from app.entity.conversion_do import ConversionDO
from app.entity.material_do import MaterialDO
from app.entity.unit_do import UnitDO
from app.repository.conversion_repository import ConversionRepository


class ConversionService:
    """仅直接、同物料、已确认的关系可用于自动换算。"""

    @staticmethod
    def _output(row: ConversionDO) -> dict:
        return {
            "id": str(row.id),
            "material_id": str(row.material_id),
            "from_unit_id": str(row.from_unit_id),
            "to_unit_id": str(row.to_unit_id),
            "factor": decimal_text(row.factor),
            "version": row.version,
            "created_at": row.created_at.isoformat(),
        }

    @staticmethod
    def find(
        session: Session, material_id: UUID, from_unit_id: UUID, to_unit_id: UUID
    ) -> dict | None:
        row = ConversionRepository.latest(session, material_id, from_unit_id, to_unit_id)
        return ConversionService._output(row) if row else None

    @classmethod
    def confirm(cls, context: CommandContext, command: ConfirmConversionDTO) -> CommandResultDTO:
        session = context.session
        if command.from_unit_id == command.to_unit_id:
            raise AppError(422, "same_unit", "换算两端必须使用不同的单位")
        if not session.get(MaterialDO, command.material_id):
            raise AppError(404, "material_not_found", "物料不存在")
        if not all(
            session.get(UnitDO, identifier)
            for identifier in (command.from_unit_id, command.to_unit_id)
        ):
            raise AppError(404, "unit_not_found", "换算单位不存在")
        before = cls.find(session, command.material_id, command.from_unit_id, command.to_unit_id)
        version = before["version"] if before else 0
        context.expect_version(version, command.expected_version)
        row = ConversionDO(
            material_id=command.material_id,
            from_unit_id=command.from_unit_id,
            to_unit_id=command.to_unit_id,
            factor=Decimal(command.factor),
            version=version + 1,
        )
        session.add(row)
        session.flush()
        result = cls._output(row)
        context.audit(
            AuditChangeDTO(
                "conversion",
                str(row.id),
                version,
                row.version,
                details={"before": before, "after": result},
            )
        )
        return CommandResultDTO(201, result)

    @classmethod
    def list(cls, session: Session, query: ConversionListQO) -> dict:
        return {
            "items": [cls._output(row) for row in ConversionRepository.list(session, query)],
            "offset": query.offset,
            "limit": query.limit,
        }
