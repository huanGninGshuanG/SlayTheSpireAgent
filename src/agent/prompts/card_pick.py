"""Prompt template for card selection decisions."""

CARD_PICK_PROMPT = """你需要在以下可选卡牌中做出选择。请结合当前卡组、遗物和Boss给出建议。

## 当前状态
{context}

## 可选卡牌
{options}

## 分析要求
请使用工具查询每张卡牌的评分、以及与当前卡组的协同度，然后：
1. 分析每张卡牌在当前环境下的优劣
2. 给出排名（1-{count}）
3. 推荐最佳选择，并解释为什么不选其他牌

请输出：
**推荐**: 第X张 {card_name}
**排名**: 1. XXX  2. XXX  3. XXX
**理由**: (简明扼要的分析)"""
