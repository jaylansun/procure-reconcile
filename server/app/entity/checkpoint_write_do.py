"""映射 LangGraph PostgreSQL 检查点适配器持有的表。"""

from sqlalchemy import Column, Index, Integer, LargeBinary, Text

from app.entity.base_do import BaseDO


class CheckpointWriteDO(BaseDO):
    """记录 checkpoint_writes，结构随适配器迁移受控升级。"""

    __tablename__ = "checkpoint_writes"
    __table_args__ = (Index("checkpoint_writes_thread_id_idx", "thread_id"),)
    thread_id = Column("thread_id", Text, primary_key=True)
    checkpoint_ns = Column("checkpoint_ns", Text, primary_key=True, server_default="")
    checkpoint_id = Column("checkpoint_id", Text, primary_key=True)
    task_id = Column("task_id", Text, primary_key=True)
    idx = Column("idx", Integer, primary_key=True)
    channel = Column("channel", Text, nullable=False)
    type = Column("type", Text)
    blob = Column("blob", LargeBinary, nullable=False)
    task_path = Column("task_path", Text, nullable=False, server_default="")
