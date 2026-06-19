# Slay the Spire Agent - Architecture

## Overview

An AI-powered assistant agent for Slay the Spire that connects to the game in real-time via Communication Mod WebSocket, provides intelligent recommendations using LangChain/LangGraph, and generates post-run retrospective analysis.

## Features

1. **Card Selection**: Recommend cards after combat, events, and shops based on deck, relics, and boss
2. **Relic Selection**: Recommend relics based on current relics and cards
3. **Route Planning**: Plan optimal path considering events, elites, campfires (upgrade/rest)
4. **Potion Selection**: Recommend potions ranked by strength
5. **Run Retrospective**: Record all actions, analyze win/loss causes, generate JSON report

## Architecture Layers

```
                         ┌──────────────┐
                         │   GameClient  │
                         │  (WebSocket)  │
                         └──────┬───────┘
                                │ event stream
                 ┌──────────────▼──────────────┐
                 │        EventParser           │
                 │   Parse + normalize events    │
                 └──────┬──────────┬────────────┘
                        │          │
           ┌────────────▼──┐  ┌───▼──────────────┐
           │ StateTracker   │  │   RunRecorder     │
           │ Real-time state│  │  Full event log   │
           └──────┬─────────┘  └───┬──────────────┘
                  │                │
        ┌─────────▼─────────┐      │ game_over
        │ DecisionTrigger   │      │
        └─────────┬─────────┘      │
                  │                │
        ┌─────────▼─────────┐  ┌───▼──────────────┐
        │ LangGraph Decision │  │ RetrospectAnalyzer│
        │ Workflow           │  │ LangGraph subgraph│
        └─────────┬─────────┘  └───┬──────────────┘
                  │                │
        ┌─────────▼─────────┐  ┌───▼──────────────┐
        │     Display        │  │  JSON Report      │
        └───────────────────┘  └──────────────────┘
```

## Directory Structure

```
SlayTheSpireAgent/
├── src/
│   ├── models/                    # Data models
│   │   ├── card.py
│   │   ├── relic.py
│   │   ├── potion.py
│   │   ├── enemy.py
│   │   ├── map_graph.py
│   │   ├── game_state.py
│   │   ├── events.py
│   │   └── run_record.py
│   ├── knowledge/                 # Static game data + tier lists
│   │   ├── data/
│   │   │   ├── cards_db.json
│   │   │   ├── relics_db.json
│   │   │   ├── potions_db.json
│   │   │   ├── bosses_db.json
│   │   │   └── tier_lists.json
│   │   └── loader.py
│   ├── context/                   # Context builder for LLM
│   │   ├── builder.py
│   │   └── formatter.py
│   ├── agent/                     # LangChain + LangGraph core
│   │   ├── tools/
│   │   │   ├── card_tool.py
│   │   │   ├── relic_tool.py
│   │   │   ├── potion_tool.py
│   │   │   └── map_tool.py
│   │   ├── prompts/
│   │   │   ├── card_pick.py
│   │   │   ├── relic_pick.py
│   │   │   ├── potion_pick.py
│   │   │   ├── route_plan.py
│   │   │   └── system.py
│   │   └── graph/
│   │       ├── state.py
│   │       ├── nodes.py
│   │       ├── routing.py
│   │       └── workflow.py
│   ├── recorder/                  # Run recording
│   │   └── run_recorder.py
│   ├── retrospect/                # Retrospective analysis
│   │   ├── state.py
│   │   ├── nodes.py
│   │   ├── prompts.py
│   │   ├── workflow.py
│   │   └── report_generator.py
│   └── interface/                 # Real-time interaction
│       ├── game_client.py
│       ├── event_parser.py
│       ├── state_tracker.py
│       ├── decision_trigger.py
│       ├── display.py
│       └── cli.py
├── reports/                       # Retrospective JSON output
├── tests/
├── requirements.txt
└── ARCHITECTURE.md
```

## Data Flow

### Real-time Decision Flow

```
Game Event -> EventParser -> StateTracker -> DecisionTrigger
                                                      |
                                              Build AgentState
                                                      |
                                              LangGraph Workflow
                                            classify → fetch_kb →
                                            build_ctx → analyze →
                                            rank → Display
```

### Retrospective Flow

```
Game Over Event -> RunRecorder aggregates -> RetrospectAnalyzer
                                                  |
                                            collect → identify
                                            turning_pts →
                                            analyze_cause →
                                            evaluate →
                                            generate_json
                                                  |
                                            reports/*.json
```

## LangGraph Decision Workflow

### AgentState

```
game_state: PlayerState
decision_type: card_pick | relic_pick | potion_pick | route_plan
available_options: list
knowledge_context: str
formatted_context: str
analysis: str
recommendations: list[dict]
reasoning: str
```

### Nodes

1. **classify** - Determine decision type from event
2. **fetch_kb** - Query knowledge base via LangChain tools
3. **build_ctx** - Assemble full context for LLM
4. **analyze** - LLM evaluates each option
5. **rank** - LLM ranks and outputs recommendations

## Implementation Phases

| Phase | Modules | Description |
|-------|---------|-------------|
| 1 | models + knowledge + interface | Data models, knowledge base, game client, event capture |
| 2 | agent/tools + agent/prompts | LangChain tools, prompt templates |
| 3 | context + agent/graph | Context builder, LangGraph decision workflow |
| 4 | interface (decision_trigger + display) | Decision trigger, display layer |
| 5 | recorder | Run recording system |
| 6 | retrospect | Retrospective analysis and JSON report |
| 7 | integration + cli | Full pipeline, CLI entry, E2E tests |
