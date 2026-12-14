"""映射 LangGraph PostgreSQL 检查点适配器持有的表。"""

from sqlalchemy import Column, Integer

from app.entity.base_do import BaseDO


class CheckpointMigrationDO(BaseDO):
    """记录 checkpoint_migrations，结构随适配器迁移受控升级。"""

    __tablename__ = "checkpoint_migrations"
    v = Column("v", Integer, primary_key=True)
