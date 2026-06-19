"""Prompt template for relic selection decisions."""

RELIC_PICK_PROMPT = """你需要在以下可选遗物中做出选择。请结合当前已有遗物和卡组给出建议。

## 当前状态
{context}

## 可选遗物
{options}

## 分析要求
请使用工具查询每个遗物的评分和协同信息，然后：
1. 分析每个遗物与当前卡组的协同度
2. 考虑遗物之间的配合（如 Dead Branch + Corruption）
3. 给出排名和推荐

请输出：
**推荐**: {relic_name}
**排名**: 1. XXX  2. XXX  3. XXX
**理由**: (简明扼要)"""
