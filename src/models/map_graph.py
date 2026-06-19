from __future__ import annotations

from enum import Enum
from dataclasses import dataclass, field
from typing import List, Optional


class NodeType(str, Enum):
    ENEMY = "enemy"
    ELITE = "elite"
    REST = "rest"
    EVENT = "event"      # ? room
    SHOP = "shop"
    BOSS = "boss"
    TREASURE = "treasure"


@dataclass
class MapNode:
    node_id: int
    floor: int
    node_type: NodeType
    x: float = 0.0
    y: float = 0.0
    children: List[int] = field(default_factory=list)
    parents: List[int] = field(default_factory=list)


@dataclass
class MapGraph:
    act: int
    nodes: List[MapNode] = field(default_factory=list)
    boss_name: str = ""

    def get_all_paths(self, start_id: int, end_id: Optional[int] = None) -> List[List[int]]:
        """DFS to enumerate all paths from start_id through the map."""
        paths: List[List[int]] = []
        stack = [(start_id, [start_id])]
        if end_id is None:
            boss_nodes = [n for n in self.nodes if n.node_type == NodeType.BOSS]
            end_id = boss_nodes[0].node_id if boss_nodes else None

        while stack:
            node_id, path = stack.pop()
            if node_id == end_id:
                paths.append(path)
                continue
            node = self._find_node(node_id)
            if node is None:
                continue
            if not node.children:  # leaf without matching end_id
                if end_id is None:
                    paths.append(path)
                continue
            for child in node.children:
                if child not in path:
                    stack.append((child, path + [child]))
        return paths

    def get_node(self, node_id: int) -> Optional[MapNode]:
        return self._find_node(node_id)

    def _find_node(self, node_id: int) -> Optional[MapNode]:
        for n in self.nodes:
            if n.node_id == node_id:
                return n
        return None
