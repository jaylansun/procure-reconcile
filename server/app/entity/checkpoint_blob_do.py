"""映射 LangGraph PostgreSQL 检查点适配器持有的表。"""

from sqlalchemy import Column, Index, LargeBinary, Text

from app.entity.base_do import BaseDO


class CheckpointBlobDO(BaseDO):
    """记录 checkpoint_blobs，结构随适配器迁移受控升级。"""

    __tablename__ = "checkpoint_blobs"
    __table_args__ = (Index("checkpoint_blobs_thread_id_idx", "thread_id"),)
    thread_id = Column("thread_id", Text, primary_key=True)
    checkpoint_ns = Column("checkpoint_ns", Text, primary_key=True, server_default="")
    channel = Column("channel", Text, primary_key=True)
    version = Column("version", Text, primary_key=True)
    type = Column("type", Text, nullable=False)
    blob = Column("blob", LargeBinary)
