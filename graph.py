"""A constrained effect DAG: source components feed ordered blend nodes."""

from graphlib import CycleError, TopologicalSorter
from typing import Literal

from pydantic import Field

from schema import Component, Key, Model, resolve


class Node(Model):
    id: Key
    version: Literal["1"] = "1"
    component: Component | None = None
    inputs: list[Key] = Field(default_factory=list, max_length=16)


class Graph(Model):
    graph_version: Literal["1.0"]
    settings: dict
    nodes: list[Node] = Field(min_length=1, max_length=64)
    output: Key


def compile_graph(graph):
    nodes = {n.id: n for n in graph.nodes}
    if len(nodes) != len(graph.nodes) or graph.output not in nodes:
        raise ValueError("Duplicate node or missing output")
    if sum(len(n.inputs) for n in graph.nodes) > 128:
        raise ValueError("Too many edges")
    try:
        order = list(
            TopologicalSorter({n.id: n.inputs for n in graph.nodes}).static_order()
        )
    except CycleError as exc:
        raise ValueError("Cycle in graph") from exc
    compiled = {}
    for key in order:
        if key not in nodes:
            raise ValueError("Unknown input " + key)
        node = nodes[key]
        if bool(node.inputs) == bool(node.component):
            raise ValueError(f"{key}: choose component or ordered inputs")
        layers = (
            [node.component.model_dump()]
            if node.component
            else [layer for ref in node.inputs for layer in compiled[ref]]
        )
        if len(layers) > 16:
            raise ValueError("Too many layers")
        compiled[key] = layers
    reachable = {graph.output}
    for key in reversed(order):
        if key in reachable:
            reachable.update(nodes[key].inputs)
    if reachable != set(nodes):
        raise ValueError("Unconnected node")
    if "components" in graph.settings:
        raise ValueError("Use graph nodes for layers")
    return resolve(
        {**graph.settings, "components": compiled[graph.output]}
    ).model_dump()


def preset_to_graph(config: dict) -> dict[str, object]:
    """Build a versioned compositing graph from a preset."""
    cfg = resolve(config).model_dump()
    nodes = [
        {"id": f"layer_{i}", "component": c}
        for i, c in enumerate(cfg.pop("components"))
    ]
    nodes.append({"id": "out", "inputs": [n["id"] for n in nodes]})
    return Graph(
        graph_version="1.0", settings=cfg, nodes=nodes, output="out"
    ).model_dump()


def validate_graph(graph: Graph) -> dict[str, object]:
    """Resolve ordered blends to a preset; save_preset can store this config."""
    return compile_graph(graph)


def explain_graph(graph: Graph) -> list[str]:
    """Return the effective layer order from back to front."""
    return [c["id"] + ":" + c["type"] for c in compile_graph(graph)["components"]]
