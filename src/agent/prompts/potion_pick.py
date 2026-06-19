"""Prompt template for potion selection decisions."""

POTION_PICK_PROMPT = """你需要建议玩家如何处理一瓶新获得的药水。

## 当前状态
{context}

## 新药水
{new_potion}

## 已持有药水
{current_potions}

## 分析要求
请使用工具查询药水评分，然后：
1. 如果药水栏有空位，直接建议拾取
2. 如果药水栏已满，推荐丢弃最弱的那瓶
3. 考虑当前Boss和血量对药水需求的影响

请输出：
**建议**: (拾取/丢弃XX/保留所有)
**理由**: (简明分析)"""
