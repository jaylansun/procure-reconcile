"""单服务有界任务调度。用 PG 锁和租约领取，耗时阶段不持有业务事务。"""

import logging
import subprocess
from contextlib import contextmanager
from datetime import timedelta
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import func, select

from app.common.ai.candidates import CandidateLimitError, extract
from app.common.documents.reader import isolated_parse
from app.common.errors import AppError
from app.common.storage.file_store import FileStore
from app.config.import_settings import ImportSettings
from app.entity.job_do import JobDO
from app.entity.stored_file_do import StoredFileDO
from app.repository.job_repository import JobRepository
from app.service.job_service import transition

logger = logging.getLogger(__name__)


def _checkpoint(state, job):
    from app.common.ai.review import checkpoint

    url = state.database.engine.url.set(drivername="postgresql")
    return checkpoint(url.render_as_string(hide_password=False), job)


def _valid(job, attempt, version):
    return bool(
        job and job.status == "running" and job.attempt_id == attempt and job.version == version
    )


@contextmanager
def _transaction(state):
    """领取、检查点、写回都受发布门禁保护。中间的计算不修改文件和数据库。"""
    with state.maintenance_gate.writer(), state.database.sessions.begin() as session:
        yield session


def _finish(state, identity, result, error=None):
    """旧进程、迟到结果、重复到达均不得覆盖已撤销或新版本。"""
    job_id, attempt, version = identity
    with _transaction(state) as session:
        job = session.get(JobDO, job_id, with_for_update=True)
        if not _valid(job, attempt, version):
            return False
        if error:
            transition(job, "failed", error)
        else:
            job.previews = result.pop("previews")
            job.result = result
            checks = _checkpoint(state, job)
            job.result = {**result, "issues": result["issues"] + checks}
            transition(job, "review")
        return True


def _renew(state, identity, stop):
    """进程退出或维护期间不再续租。其他 worker 可在短租约到期后恢复。"""
    job_id, attempt, version = identity
    while not stop.wait(12):
        try:
            with _transaction(state) as session:
                job = session.get(JobDO, job_id, with_for_update=True)
                if not _valid(job, attempt, version):
                    return
                job.lease_until = session.scalar(select(func.now())) + timedelta(seconds=45)
        except Exception:
            return


def run_one(state):
    """领取一次处理；任务原件按内容哈希不可变，输入版本由最近入队序号标识。"""
    with _transaction(state) as session:
        job = JobRepository.next_job(session)
        if job is None:
            return False
        if job.pending_resume:
            try:
                _checkpoint(state, job)
            except Exception as error:
                # 独立连接临时故障不应阻塞其他任务，已提交的人审结果继续有效。
                logger.warning("import_resume_unavailable type=%s", type(error).__name__)
                job.lease_until = session.scalar(select(func.now())) + timedelta(seconds=60)
                return False
            job.pending_resume = False
            job.lease_until = None
            return True
        if job.status == "running" and all(e["status"] == "running" for e in job.events[-3:]):
            transition(job, "failed", "连续三次执行中断，请检查资源后手动重试")
            return True
        job.attempt_id = uuid4()
        job.lease_until = session.scalar(select(func.now())) + timedelta(seconds=45)
        transition(job, "running")
        identity = job.id, job.attempt_id, job.version
        filename = job.filename
        sha = session.get(StoredFileDO, job.file_id).sha256
        # 租约恢复可以复用已持久化的成功提取，避免因检查点重放重复调用。
        cached = job.result
        if cached:
            cached = {**cached, "previews": job.previews}
    stop = Event()
    renewal = Thread(target=_renew, args=(state, identity, stop), daemon=True)
    renewal.start()
    try:
        if not cached:
            settings = state.import_settings
            store = FileStore(state.settings.files_dir, max_bytes=state.settings.max_file_bytes)
            try:
                with store.open(sha) as stream:
                    result = isolated_parse(stream.read(), filename, settings)
            except subprocess.TimeoutExpired:
                return _finish(state, identity, None, "解析超时，请分拆后导入")
            except ValueError as error:
                return _finish(state, identity, None, str(error)[:120])
            # 取消或维护时不发起新的外部调用。
            with _transaction(state) as session:
                if not _valid(session.get(JobDO, identity[0]), *identity[1:]):
                    return False
            result = extract(result, settings)
            with _transaction(state) as session:
                job = session.get(JobDO, identity[0], with_for_update=True)
                if not _valid(job, *identity[1:]):
                    return False
                job.result = {k: v for k, v in result.items() if k != "previews"}
                job.previews = result["previews"]
        else:
            result = cached
        return _finish(state, identity, result)
    except CandidateLimitError as error:
        return _finish(state, identity, None, str(error))
    except AppError:
        raise
    except Exception as error:
        logger.warning("import_processing_error type=%s", type(error).__name__)
        return _finish(state, identity, None, "处理未完成，请重试或检查服务日志")
    finally:
        stop.set()
        renewal.join(timeout=1)


def _loop(state, stop):
    """只在后端运行，桌面端断线不中止已接受的任务。"""
    while not stop.wait(1.0):
        try:
            if not state.maintenance_gate.is_maintenance():
                run_one(state)
        except AppError:
            continue
        except Exception as error:
            logger.warning("import_worker_unavailable type=%s", type(error).__name__)
            stop.wait(5)


@contextmanager
def run_jobs(state):
    """FastAPI 生命周期钩子。测试通过 run_one 显式控制崩溃与恢复时刻。"""
    testing = state.settings.environment == "test"
    state.import_settings = ImportSettings(_env_file=None) if testing else ImportSettings()
    if testing:
        state.import_settings.model_endpoint = ""
    stop = Event()
    thread = None
    if state.database.sessions and not testing and state.settings.instance_id:
        thread = Thread(target=_loop, args=(state, stop), daemon=True, name="procure-imports")
        thread.start()
    try:
        yield
    finally:
        stop.set()
        if thread:
            thread.join(timeout=4)
