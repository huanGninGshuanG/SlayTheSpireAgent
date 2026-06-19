"""Post-game retrospective analyzer using LLM + structured JSON output."""

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Optional

from ..agent.graph.nodes import _make_llm

logger = logging.getLogger(__name__)

RETROSPECT_PROMPT = """你是一位《杀戮尖塔》资深复盘分析师。根据以下一局完整的游戏数据，分析成败原因。

## 游戏数据
{run_data}

## 分析要求
1. **关键转折点**: 找出本局最重要的时刻（大掉血的战斗、关键遗物/卡牌获取、违背建议的决策）
2. **根因分析**:
   - 如果通关：核心制胜构建是什么？
   - 如果失败：根本原因（缺防御/AOE/过牌？路线问题？Boss对策？）
3. **多维评分** (1-10):
   - deck_quality: 卡组质量（费用曲线、攻防平衡、协同度）
   - pathing: 路线选择（精英、火堆、商店规划）
   - combat_execution: 战斗操作（战损控制、药水使用）
   - relic_utilization: 遗物利用度
   - decision_quality: 决策质量（选牌、选遗物、事件选择）
4. **改进建议**: 给出 3 条具体的改进方向

请输出纯 JSON（不要 markdown 标记）:
{{
  "turning_points": [{{"floor": N, "type": "...", "description": "..."}}],
  "root_cause_analysis": {{
    "primary_cause": "...",
    "secondary_causes": ["...", "..."],
    "detailed_analysis": "..."
  }},
  "dimension_scores": {{
    "deck_quality": N,
    "pathing": N,
    "combat_execution": N,
    "relic_utilization": N,
    "decision_quality": N
  }},
  "improvement_suggestions": ["...", "...", "..."]
}}"""


class RetrospectAnalyzer:
    """Analyzes a completed run and generates a JSON retrospective report."""

    def __init__(self, model_name: str = "deepseek-chat", api_key: str = None,
                 base_url: str = None):
        self.model_name = model_name
        self.api_key = api_key
        self.base_url = base_url

    async def analyze(self, run_data: dict) -> dict:
        """Run LLM analysis on collected run data and produce a full report."""
        # Build summary text for LLM
        summary = self._format_run_summary(run_data)

        prompt = RETROSPECT_PROMPT.format(run_data=summary)

        llm = _make_llm()
        if llm is None:
            # Fallback: no LLM, return data-only report
            logger.warning("No LLM available for retrospective, using data-only report")
            return self._data_only_report(run_data)

        try:
            from langchain_core.messages import HumanMessage
            response = await asyncio.wait_for(
                llm.ainvoke([HumanMessage(content=prompt)]), timeout=45
            )
            analysis = self._parse_llm_response(response.content)
        except asyncio.TimeoutError:
            logger.warning("Retrospect LLM timeout")
            analysis = {}
        except Exception as e:
            logger.exception(f"Retrospect LLM error: {e}")
            analysis = {}

        return self._build_report(run_data, analysis)

    def _format_run_summary(self, data: dict) -> str:
        meta = data.get("metadata", {})
        outcome = data.get("outcome", {})
        summary = data.get("summary", {})
        floors = data.get("floors", [])
        combats = data.get("combats", [])
        decisions = data.get("decisions", [])

        lines = [
            f"角色: {meta.get('character','?')} | 进阶: {meta.get('ascension',0)}",
            f"结果: {'胜利' if outcome.get('victory') else '失败'} | 分数: {outcome.get('score',0)}",
            f"到达: Floor {outcome.get('floor_reached',0)}",
        ]
        if outcome.get("killed_by"):
            lines.append(f"死于: {outcome['killed_by']}")

        lines.append("")
        lines.append(f"总战斗: {summary.get('total_combats',0)} | 精英: {summary.get('elites_killed',0)}")
        lines.append(f"总受伤: {summary.get('total_damage_taken',0)} | 出牌: {summary.get('total_cards_played',0)}")

        # Combat details
        lines.append("\n--- 战斗记录 ---")
        for i, c in enumerate(combats):
            enemies = ", ".join(c.get("enemies", []))
            tags = []
            if c.get("is_elite"): tags.append("ELITE")
            if c.get("is_boss"): tags.append("BOSS")
            tag_str = f"[{' '.join(tags)}]" if tags else ""
            lines.append(
                f"  Floor {c['floor']}: vs {enemies} {tag_str} | "
                f"伤={c.get('damage_taken',0)} | 回合={c.get('turns_taken',0)} | "
                f"出牌={len(c.get('cards_played',[]))} | 用药={len(c.get('potions_used',[]))}"
            )

        # Floor path
        lines.append("\n--- 路线 ---")
        path = " → ".join(f"F{f['floor']}({f['node_type']})" for f in floors[:20])
        if len(floors) > 20:
            path += f" ... (+{len(floors)-20} more)"
        lines.append(path)

        # Decisions
        lines.append(f"\n--- 决策记录 ({len(decisions)}) ---")
        for d in decisions[:15]:
            lines.append(f"  Floor {d.get('floor','?')}: {d['type']} | {_decision_summary(d)}")

        return "\n".join(lines)

    def _parse_llm_response(self, text: str) -> dict:
        """Extract JSON from LLM response."""
        text = text.strip()
        # Find JSON block
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        # Try parsing
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find first { and last }
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start:end+1])
                except json.JSONDecodeError:
                    pass
        return {}

    def _build_report(self, run_data: dict, analysis: dict) -> dict:
        return {
            "run_id": run_data.get("run_id", ""),
            "generated_at": datetime.now().isoformat(),
            "metadata": run_data.get("metadata", {}),
            "outcome": run_data.get("outcome", {}),
            "summary": run_data.get("summary", {}),
            "turning_points": analysis.get("turning_points", []),
            "root_cause_analysis": analysis.get("root_cause_analysis", {}),
            "dimension_scores": analysis.get("dimension_scores", {}),
            "improvement_suggestions": analysis.get("improvement_suggestions", []),
            "combats": run_data.get("combats", []),
            "decisions": run_data.get("decisions", []),
            "floors": run_data.get("floors", []),
        }

    def _data_only_report(self, run_data: dict) -> dict:
        return self._build_report(run_data, {})

    def export_report(self, report: dict, output_dir: str = "reports") -> str:
        os.makedirs(output_dir, exist_ok=True)
        run_id = report.get("run_id", "unknown")
        char = (report.get("metadata", {}).get("character") or "unknown").lower()
        path = os.path.join(output_dir, f"run_{run_id}_{char}_retrospect.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        return path


def _decision_summary(d: dict) -> str:
    if d["type"] == "card_pick":
        return f"选了 {d.get('chosen','?')} ({d.get('rarity','?')})"
    elif d["type"] == "card_reward_display":
        return f"可选: {', '.join(d.get('options',[])[:3])}"
    elif d["type"] == "relic_choice":
        return f"可选遗物: {', '.join(d.get('options',[]))}"
    elif d["type"] == "potion_choice":
        return f"药水: {d.get('potion','?')}"
    elif d["type"] == "rest_site":
        return f"HP={d.get('hp')}/{d.get('max_hp')}"
    elif d["type"] == "event":
        return d.get("event_name", "?")
    elif d["type"] == "shop":
        return f"金币={d.get('gold')}"
    return str(d)
