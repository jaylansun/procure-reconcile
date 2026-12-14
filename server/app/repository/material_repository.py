"""物料的数据库访问。"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entity.material_do import MaterialDO


class MaterialRepository:
    """使用调用方的 Session 查询和保存物料。"""

    def save(self, session: Session, material: MaterialDO) -> None:
        """保存物料，并刷新数据库生成的字段。"""
        session.add(material)
        session.flush()

    def get(self, session: Session, material_id: UUID) -> MaterialDO | None:
        """根据 ID 查询物料。"""
        return session.get(MaterialDO, material_id)

    def get_for_update(self, session: Session, material_id: UUID) -> MaterialDO | None:
        """取得待修改记录的行锁，持续至当前事务结束。"""
        return session.scalar(
            select(MaterialDO).where(MaterialDO.id == material_id).with_for_update()
        )

    def list(
        self,
        session: Session,
        *,
        offset: int,
        limit: int,
    ) -> list[MaterialDO]:
        """按创建时间和 ID 倒序分页查询。"""
        return list(
            session.scalars(
                select(MaterialDO)
                .order_by(
                    MaterialDO.created_at.desc(),
                    MaterialDO.id.desc(),
                )
                .offset(offset)
                .limit(limit)
            ).all()
        )
