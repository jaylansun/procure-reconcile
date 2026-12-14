"""读取经确认的有向换算关系。"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.qo.conversion_list_qo import ConversionListQO
from app.entity.conversion_do import ConversionDO


class ConversionRepository:
    """用版本取得最新记录，避免通过名称推导换算。"""

    @staticmethod
    def latest(
        session: Session, material_id: UUID, from_unit_id: UUID, to_unit_id: UUID
    ) -> ConversionDO | None:
        return session.scalar(
            select(ConversionDO)
            .where(
                ConversionDO.material_id == material_id,
                ConversionDO.from_unit_id == from_unit_id,
                ConversionDO.to_unit_id == to_unit_id,
            )
            .order_by(ConversionDO.version.desc())
            .limit(1)
        )

    @staticmethod
    def list(session: Session, query: ConversionListQO) -> list[ConversionDO]:
        stmt = select(ConversionDO)
        if query.material_id is not None:
            stmt = stmt.where(ConversionDO.material_id == query.material_id)
        if not query.history:
            ranked = select(
                ConversionDO.id,
                func.row_number()
                .over(
                    partition_by=(
                        ConversionDO.material_id,
                        ConversionDO.from_unit_id,
                        ConversionDO.to_unit_id,
                    ),
                    order_by=ConversionDO.version.desc(),
                )
                .label("rank"),
            ).subquery()
            stmt = stmt.join(ranked, ConversionDO.id == ranked.c.id).where(ranked.c.rank == 1)
        return list(
            session.scalars(
                stmt.order_by(ConversionDO.created_at.desc(), ConversionDO.id.desc())
                .offset(query.offset)
                .limit(query.limit)
            )
        )
