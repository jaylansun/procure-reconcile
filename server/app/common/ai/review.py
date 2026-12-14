"""LangGraph 人审中断和恢复。检查点只保存提取结果及复核依据，不包含密钥或原件。"""

from typing import TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.common.ai.candidates import verify


class _ReviewState(TypedDict, total=False):
    candidate: dict
    issues: list[str]
    revision: int
    reviewed: dict


def build_graph(saver, evidence):
    """业务结果独立持久化，图的结束节点无付款或对账写入副作用。"""

    def validate(state):
        return {"issues": verify(state["candidate"], evidence)}

    def human(state):
        return interrupt({"issues": state["issues"]})

    graph = StateGraph(_ReviewState)
    graph.add_node("validate", validate)
    graph.add_node("human", human)
    graph.add_edge(START, "validate")
    graph.add_edge("validate", "human")
    graph.add_edge("human", END)
    return graph.compile(checkpointer=saver)


def checkpoint(url, job):
    """使用独立连接。业务事务回滚或崩溃后，根据同一线程的图状态补齐。"""
    input_revision = max(event["seq"] for event in job.events if event["status"] == "queued")
    config = {"configurable": {"thread_id": f"import:{job.id}:{input_revision}"}}
    with PostgresSaver.from_conn_string(url) as saver:
        graph = build_graph(saver, job.result["evidence"])
        snapshot = graph.get_state(config)
        if not snapshot.values and not snapshot.next:
            graph.invoke({"candidate": job.result["candidate"]}, config, durability="sync")
        elif snapshot.next and not snapshot.interrupts:
            graph.invoke(None, config, durability="sync")
        snapshot = graph.get_state(config)
        if job.reviewed is not None:
            version = max(entry["version"] for entry in job.history if "fields" in entry)
            patch = {"revision": version, "reviewed": job.reviewed}
            if snapshot.interrupts:
                graph.invoke(Command(resume=patch), config, durability="sync")
            elif snapshot.values.get("revision", 0) < version:
                graph.update_state(config, patch, as_node="human")
            snapshot = graph.get_state(config)
            if snapshot.values.get("revision") != version or snapshot.next:
                raise RuntimeError("检查点未恢复到预期修订")
        elif not snapshot.interrupts:
            raise RuntimeError("未建立人审检查点")
        return snapshot.values["issues"]
