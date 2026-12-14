"""映射 LangGraph PostgreSQL 检查点适配器持有的表。"""

from sqlalchemy import Column, Index, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.entity.base_do import BaseDO


class CheckpointDO(BaseDO):
    """记录 checkpoints，结构随适配器迁移受控升级。"""

    __tablename__ = "checkpoints"
    __table_args__ = (Index("checkpoints_thread_id_idx", "thread_id"),)
    thread_id = Column("thread_id", Text, primary_key=True)
    checkpoint_ns = Column("checkpoint_ns", Text, primary_key=True, server_default="")
    checkpoint_id = Column("checkpoint_id", Text, primary_key=True)
    parent_checkpoint_id = Column("parent_checkpoint_id", Text)
    type = Column("type", Text)
    checkpoint = Column("checkpoint", JSONB, nullable=False)
    meta = Column("metadata", JSONB, nullable=False, server_default="{}")
