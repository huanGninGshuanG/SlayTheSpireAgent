"""Decision trigger: monitors events and triggers LangGraph workflow."""

import asyncio
import logging
from typing import Optional, Callable

from ..models.events import (
    GameEvent, StateChangeEvent, CardRewardEvent, RelicChoiceEvent,
    PotionChoiceEvent, MapOpenEvent, ShopEnterEvent,
    CardPlayedEvent, CardPickedEvent,
)
from ..models.game_state import GameState
from ..context.builder import build_context, build_combat_context
from ..agent.graph.workflow import build_workflow, create_agent_state
from ..agent.prompts.system import SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class DecisionTrigger:
    """Listens for decision-level events and invokes LangGraph workflow."""

    def __init__(self, model_name: str = "deepseek-chat", api_key: str = None,
                 base_url: str = None):
        self.workflow = build_workflow(
            model_name=model_name, api_key=api_key, base_url=base_url
        )
        self._state_tracker = None
        self._display: Optional[Callable] = None
        self._idle_timer: Optional[asyncio.Task] = None

    def set_state_tracker(self, tracker):
        self._state_tracker = tracker

    def set_display(self, display_callback: Callable):
        self._display = display_callback

    async def on_event(self, event: GameEvent):
        if not self._state_tracker:
            return

        state = self._state_tracker.snapshot()

        # Decision events
        if isinstance(event, CardRewardEvent) and event.cards:
            known_cards = [c for c in event.cards if c.get("name", "?") != "?"]
            if known_cards and len(known_cards) >= 1:
                await self._trigger("card_pick", state, known_cards)
            # Skip face-down cards entirely — wait for reveal

        elif isinstance(event, RelicChoiceEvent) and event.relics:
            await self._trigger("relic_pick", state, event.relics)

        elif isinstance(event, PotionChoiceEvent) and event.potion:
            opts = [{"name": event.potion, "slots": event.current_slots}]
            await self._trigger("potion_pick", state, opts)

        elif isinstance(event, MapOpenEvent):
            await self._route_advice(state, event)

        elif isinstance(event, ShopEnterEvent):
            await self._shop_advice(state, event)

    async def on_diff(self, event: GameEvent):
        """Handle diff events for combat triggers."""
        from .state_tracker import DiffEvent
        state = self._state_tracker.snapshot()
        if isinstance(event, DiffEvent) and event.action == "cards_drawn":
            if state.in_combat and state.combat_hand:
                self._start_idle_timer(8)
        elif isinstance(event, CardPlayedEvent) and state.in_combat:
            self._start_idle_timer(8)

    async def _maybe_combat_advice(self, state: GameState):
        """Give combat advice when idle timer fires (8s of no activity)."""
        if not state.in_combat or not state.combat_hand or state.combat_energy <= 0:
            return

        context = build_combat_context(state)
        hand_text = "\n".join(
            f"  [{i+1}] {c.get('name','?')} ({c.get('cost',0)}费, {c.get('id','?')})"
            for i, c in enumerate(state.combat_hand)
        )

        from ..agent.prompts.combat_play import COMBAT_PLAY_PROMPT
        prompt = COMBAT_PLAY_PROMPT.format(
            context=context,
            energy=state.combat_energy,
            hand_cards=hand_text,
        )

        agent_state = create_agent_state("combat_play", context, state.combat_hand)
        await self._invoke_and_display(agent_state, prompt)

    def _start_idle_timer(self, seconds: float = 8.0):
        """Start idle timer: if no card played for N seconds, call LLM."""
        self._cancel_idle_timer()
        self._idle_timer = asyncio.ensure_future(self._idle_check(seconds))

    def _cancel_idle_timer(self):
        if self._idle_timer and not self._idle_timer.done():
            self._idle_timer.cancel()
            self._idle_timer = None

    async def _idle_check(self, seconds: float):
        """Wait N seconds, then check if player is still idle and give advice."""
        try:
            await asyncio.sleep(seconds)
            state = self._state_tracker.snapshot()
            if state.in_combat and state.combat_hand and state.combat_energy > 0:
                await self._maybe_combat_advice(state)
        except asyncio.CancelledError:
            pass

    async def _shop_advice(self, state: GameState, event: ShopEnterEvent):
        """Generate shop purchase/card removal advice."""
        context = build_context(state)
        deck_names = ", ".join(state.deck_names)

        # Format shop items
        cards_text = ""
        for i, c in enumerate(event.cards):
            if isinstance(c, dict):
                cards_text += f"  [{i+1}] {c.get('name','?')} ({c.get('rarity','?')}) — {c.get('price','?')}金币\n"
            else:
                cards_text += f"  [{i+1}] {c}\n"
        if not cards_text:
            cards_text = "  (无卡牌)"

        relics_text = ""
        for i, r in enumerate(event.relics):
            if isinstance(r, dict):
                relics_text += f"  [{i+1}] {r.get('name','?')} ({r.get('tier','?')}) — {r.get('price','?')}金币\n"
            else:
                relics_text += f"  [{i+1}] {r}\n"
        if not relics_text:
            relics_text = "  (无遗物)"

        potions_text = ""
        for i, p in enumerate(event.potions):
            if isinstance(p, dict):
                potions_text += f"  [{i+1}] {p.get('name','?')} — {p.get('price','?')}金币\n"
            else:
                potions_text += f"  [{i+1}] {p}\n"
        if not potions_text:
            potions_text = "  (无药水)"

        prompt = f"""## 当前状态
{context}

## 卡组
{deck_names}

## 商店物品
金币: {event.gold} | 删牌费用: {event.purge_cost}金币

卡牌:
{cards_text}
遗物:
{relics_text}
药水:
{potions_text}

## 任务
根据当前金币、卡组构成和Boss，给出商店建议：
1. 建议购买哪张卡牌/遗物/药水？（考虑预算）
2. 是否建议删牌？删哪张？（基础打击/防御优先）
3. 哪些物品不值得买？

请输出：
**购买**: 具体物品名称（如果不买就写"不买"）
**删牌**: 具体卡牌名称（如果不删就写"不删"）
**理由**: 一句话说明"""

        agent_state = create_agent_state("shop", context, [])
        await self._invoke_and_display(agent_state, prompt)

    async def _route_advice(self, state: GameState, event: MapOpenEvent):
        """Generate route planning advice with full map context."""
        context = build_context(state)
        deck_names = ", ".join(state.deck_names)

        # Build map from raw event data
        map_nodes = event.raw.get("game_state", {}).get("map", [])
        if not map_nodes:
            map_nodes = event.nodes

        map_text = _format_map(map_nodes)

        prompt = f"""## 当前状态
{context}

## 卡组
{deck_names}

## 地图
{map_text}

## 节点类型
M=战斗 E=精英 ?=问号 R=火堆 $=商店 T=宝箱

## 任务
根据地图连线结构，推荐一条或多条具体路径（用坐标序列表示，如 (0,0)M → (1,1)M → ...）。
需考虑：卡组强度、血量、Boss、精英分布、火堆位置、商店时机。

请输出：
**推荐路径**: (0,0)M → (1,1)R → ...
**理由**: (简短分析)"""

        # Show map before AI recommendation
        map_header = f"\n{'─'*40}\n  地图\n{'─'*40}\n{map_text}\n{'─'*40}"
        if self._display:
            self._display(map_header)
        else:
            print(map_header)

        agent_state = create_agent_state("route_plan", context, [])
        await self._invoke_and_display(agent_state, prompt)

    async def _deck_advice(self, state: GameState, decision_type: str):
        """Give deck analysis when card names are unknown (face-down rewards)."""
        context = build_context(state)
        deck_names = ", ".join(state.deck_names)
        prompt = f"""当前游戏状态:
{context}

卡组包含: {deck_names}

这是选牌画面，但卡牌尚未翻面。请根据当前卡组构成和Boss，给出选牌方向建议：
**卡组缺什么**: (AOE? 单体输出? 格挡? 过牌? 费用?)
**优先找什么牌**: (具体类型的卡牌)
**Boss对策**: (针对{state.act_boss}需要什么)"""

        agent_state = create_agent_state(decision_type, context, [])
        await self._invoke_and_display(agent_state, prompt)

    async def _trigger(self, decision_type: str, game_state: GameState, options: list):
        logger.info(f"Decision triggered: {decision_type}")
        context = build_context(game_state)
        agent_state = create_agent_state(decision_type=decision_type,
                                          context=context, options=options)

        # Use fast path (single LLM call) to avoid LangGraph graph complexity
        options_text = _format_opts(decision_type, options)
        prompt = _make_prompt(decision_type, context, options_text)
        await self._invoke_and_display(agent_state, prompt)

    async def _invoke_and_display(self, agent_state, extra_prompt: str = None):
        """Invoke LLM with retry on timeout, then display result."""
        from ..agent.graph.nodes import _make_llm
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = _make_llm()
        dtype = agent_state["decision_type"]
        ctx = agent_state["context"]
        opts = agent_state.get("options", [])

        options_text = _format_opts(dtype, opts)
        prompt_text = extra_prompt or _make_prompt(dtype, ctx, options_text)

        # Show prompt preview to user
        prompt_preview = prompt_text[:1200] + ("..." if len(prompt_text) > 1200 else "")
        if self._display:
            preview_msg = f"\n{'─'*40}\n  AI [{dtype}] — 发送给模型的上下文:\n{'─'*40}\n{prompt_preview}\n{'─'*40}"
            if asyncio.iscoroutinefunction(self._display):
                asyncio.ensure_future(self._display(preview_msg))
            else:
                self._display(preview_msg)
        else:
            print(f"\n[AI context] {prompt_preview[:300]}")

        # Retry loop with generous timeouts (deepseek can be slow)
        for attempt in range(3):
            try:
                timeout = 60 + attempt * 30  # 60s, 90s, 120s
                response = await asyncio.wait_for(
                    llm.ainvoke([SystemMessage(content=SYSTEM_PROMPT),
                                 HumanMessage(content=prompt_text)]),
                    timeout=timeout
                )
                recommendation = response.content

                if self._display:
                    msg = (
                        f"\n{'─'*40}\n"
                        f"  AI [{dtype}]: \n"
                        f"{'─'*40}\n"
                        f"{recommendation}\n"
                        f"{'─'*40}\n"
                    )
                    if asyncio.iscoroutinefunction(self._display):
                        await self._display(msg)
                    else:
                        self._display(msg)
                return

            except asyncio.TimeoutError:
                if attempt < 2:
                    logger.warning(f"LLM timeout for {dtype} (attempt {attempt+1}/3), retrying...")
                else:
                    logger.warning(f"LLM timeout for {dtype} after 3 attempts")
            except Exception as e:
                logger.exception(f"LLM error for {dtype}: {e}")
                return


def _format_map(nodes: list) -> str:
    """Format map as a chain-forward-star graph showing nodes and connections."""
    if not nodes:
        return "(无地图数据)"

    TYPE_NAMES = {"M": "战斗", "E": "精英", "?": "问号", "R": "火堆", "$": "商店", "T": "宝箱"}

    node_map = {(n["x"], n["y"]): n for n in nodes}

    # BFS depth from y=0
    from collections import deque
    depth_map = {}
    for n in nodes:
        if n.get("y", 0) == 0:
            depth_map[(n["x"], n["y"])] = 0
            q = deque([n])
            visited = set()
            while q:
                cur = q.popleft()
                key = (cur["x"], cur["y"])
                if key in visited:
                    continue
                visited.add(key)
                d = depth_map[key]
                for child in cur.get("children", []):
                    ckey = (child["x"], child["y"])
                    if ckey not in depth_map:
                        depth_map[ckey] = d + 1
                        cn = node_map.get(ckey)
                        if cn:
                            q.append(cn)

    # Build edge list per level: for each node, show what it connects to
    levels = {}
    for n in nodes:
        d = depth_map.get((n["x"], n["y"]), n.get("y", -1))
        if d not in levels:
            levels[d] = []
        levels[d].append(n)
    for lvl in levels:
        levels[lvl].sort(key=lambda n: n["x"])

    lines = []
    # Legend
    lines.append("节点: M=战斗 E=精英 ?=问号 R=火堆 $=商店 T=宝箱")
    lines.append("")

    # Show per-level summary (concise format to avoid prompt bloat)
    for d in sorted(levels.keys()):
        lvl_nodes = levels[d]
        type_counts = {}
        for n in lvl_nodes:
            s = n.get("symbol", "?")
            type_counts[s] = type_counts.get(s, 0) + 1
        parts = ", ".join(f"{TYPE_NAMES.get(s,s)}{c}" for s, c in sorted(type_counts.items()))
        # Mark levels with elites/campfires/shops for attention
        highlights = []
        if "E" in type_counts:
            highlights.append("注意精英")
        if "R" in type_counts:
            highlights.append("有火堆")
        if "$" in type_counts:
            highlights.append("有商店")
        h = f"  ← {' / '.join(highlights)}" if highlights else ""
        lines.append(f"  L{d}: {parts}{h}")

    lines.append("")
    lines.append("每层可选1个节点。精英层(E)风险高但奖励遗物，火堆(R)可休息或强化。")
    lines.append("请推荐具体路线，如: L0战斗 → L1商店 → L2战斗 → L3战斗 → L4问号 → L5精英(火堆后) → ...")

    return "\n".join(lines)


def _format_opts(dtype: str, opts: list) -> str:
    if not opts:
        return ""
    lines = []
    for i, o in enumerate(opts):
        if isinstance(o, dict) and o.get("name"):
            lines.append(f"[{i+1}] {o['name']}")
        elif isinstance(o, str):
            lines.append(f"[{i+1}] {o}")
    return "\n".join(lines)


def _make_prompt(dtype: str, context: str, options_text: str) -> str:
    return f"""游戏状态:
{context}

可选项目:
{options_text}

请给出推荐选择。"""
