"""显式注册全部数据库映射，供应用和迁移使用同一份元数据。"""

from app.entity.adjustment_do import AdjustmentDO
from app.entity.administrator_do import AdministratorDO
from app.entity.allocation_do import AllocationDO
from app.entity.audit_event_do import AuditEventDO
from app.entity.auth_session_do import AuthSessionDO
from app.entity.base_do import BaseDO
from app.entity.checkpoint_blob_do import CheckpointBlobDO
from app.entity.checkpoint_do import CheckpointDO
from app.entity.checkpoint_migration_do import CheckpointMigrationDO
from app.entity.checkpoint_write_do import CheckpointWriteDO
from app.entity.command_record_do import CommandRecordDO
from app.entity.confirmation_do import ConfirmationDO
from app.entity.conversion_do import ConversionDO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.job_do import JobDO
from app.entity.material_do import MaterialDO
from app.entity.order_do import OrderDO
from app.entity.order_line_do import OrderLineDO
from app.entity.receipt_do import ReceiptDO
from app.entity.settlement_do import SettlementDO
from app.entity.stored_file_do import StoredFileDO
from app.entity.supplier_do import SupplierDO
from app.entity.unit_do import UnitDO

metadata = BaseDO.metadata

__all__ = [
    "AdjustmentDO",
    "AdministratorDO",
    "AllocationDO",
    "AuditEventDO",
    "AuthSessionDO",
    "BaseDO",
    "CheckpointBlobDO",
    "CheckpointDO",
    "CheckpointMigrationDO",
    "CheckpointWriteDO",
    "CommandRecordDO",
    "ConfirmationDO",
    "ConversionDO",
    "FulfilmentEventDO",
    "JobDO",
    "MaterialDO",
    "OrderDO",
    "OrderLineDO",
    "ReceiptDO",
    "SettlementDO",
    "StoredFileDO",
    "SupplierDO",
    "UnitDO",
    "metadata",
]
