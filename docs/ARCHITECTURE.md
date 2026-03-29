# Architecture

This document is the single architecture and maintenance reference for Connectrix.
It explains where logic lives, how source files interact, and how to extend the project without breaking boundaries.

## 1. Project Structure Overview

The runtime is split into a thin application layer and a game engine layer.

- Application layer: src/main.c
- Engine public API: include/game.h
- Engine implementation: src/game_core.c, src/game_actions.c, src/game_rules.c, src/game_ai.c
- Engine private shared declarations: src/game_internal.h

## 2. Source Files And Responsibilities

### src/main.c

Entry point and game loop orchestration.
It handles menu input, initializes the game, executes human and AI turns, and stops on win or draw.

### src/game_core.c

Core engine infrastructure.
This file validates configuration, owns lifecycle setup and teardown, and provides shared board utilities used across the engine.

### src/game_actions.c

Action execution layer.
It applies token drops and special-rule actions, including legality checks and resulting board and resource updates.
Rotate actions also live here; they rebuild board memory when dimensions swap.

### src/game_rules.c

Win-condition logic.
It scans the board for valid connect lines and enforces neutral-cell blocking semantics.

### src/game_ai.c

AI decision module.
It generates legal moves, evaluates positions, runs minimax or alpha-beta search, and selects the best-scored move.

## 3. Module Interaction

Typical turn flow:

1. src/main.c decides whose turn it is.
2. Human path calls action functions directly, AI path requests a move from src/game_ai.c.
3. Action execution mutates state through src/game_actions.c.
4. Winner evaluation runs through src/game_rules.c.
5. Utility/state helpers from src/game_core.c are used by engine modules throughout the flow.