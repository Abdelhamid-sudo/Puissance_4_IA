# GAME RULES

This document describes the current implemented game behavior.
It is based on the active engine and terminal game loop.

## 1. Game Mode and Objective

- The playable mode is Human vs AI.
- Objective: form an unbroken line of length connect_n.
- Valid line directions: horizontal, vertical, diagonal down-right, diagonal down-left.

## 2. Game Setup

At startup, the game asks for configuration values.
The engine accepts only these ranges:

| Setting | Allowed values |
|---|---|
| Board rows | 7 to 25 |
| Board columns | 7 to 25 |
| Connect length | 3 to 7, and must be less than or equal to board rows and board columns |
| AI type | 1 (MINIMAX) or 2 (MINIMAX_ALPHA_BETA) |
| AI search depth | 1 to 10 |

Special-rule configuration:

| Setting | Allowed values |
|---|---|
| Bomb rule enabled | 0 or 1 |
| Bombs per player | 1 to 3, only used if bomb rule is enabled |
| Bomb blast radius | 1 to 5, only used if bomb rule is enabled |
| Neutral cells enabled | 0 or 1 |
| Neutral cell density percent | 5 to 30, only used if neutral cells are enabled |
| Extract rule enabled | 0 or 1 |
| Extract actions per player | 1 to 5, only used if extract rule is enabled |
| Anvil rule enabled | 0 or 1 |
| Anvil actions per player | 1 to 3, only used if anvil rule is enabled |
| Rotate rule enabled | 0 or 1 |
| Rotate actions per player | 1 to 3, only used if rotate rule is enabled |

## 3. Game Initialisation

After successful game setup:

- Board and neutral map are allocated and zero-initialized.
- Winner is reset.
- Per-player special resources are initialized from config.
- If neutral cells are enabled, random neutral positions are assigned.
- Starting player is chosen randomly each match.

## 4. Board Representation and Symbols

- Empty cell: .
- Player 1 token: X
- Player 2 token: O
- Neutral-marked cell: $

Important implementation detail:

- Neutral markers are stored separately from tokens.
- Rendering shows $ for any neutral-marked coordinate, even if a token exists there.

## 5. Turn Flow

Each loop iteration:

- Current active rules/resources are printed.
- Current player chooses or computes an action.
- If action is invalid, that same player retries.
- After a valid action, board is printed.
- Winner check runs.
- If no winner, draw check runs.
- If no terminal state, turn switches to the other player.

Terminal states:

- Win: current player has a valid connect_n line.
- Draw: top row is full in all columns.

## 6. Standard Action: Drop

- A token falls to the lowest empty row in the chosen column.
- Move is invalid if column is full or column index is out of bounds.

## 7. Special Rule: Bomb

Availability:

- Only if bombs are enabled.
- Active player must have bombs remaining.
- Chosen column must allow a normal landing.

Effect:

- Bomb is first dropped like a normal token.
- Bomb count of active player decreases by 1.
- Explosion clears all tokens in a square area centered at landing cell.
- Area bounds are clamped to board edges.
- After clearing, each affected column is collapsed downward (gravity compaction).

Neutral behavior with bombs:

- Neutral markers are not removed.
- Tokens at neutral-marked coordinates can be removed by explosion.

## 8. Special Rule: Extract

Availability:

- Only if extract is enabled.
- Active player must have extracts remaining.
- Chosen column must contain at least one token.
- The bottommost token in that column must belong to the active player.

Effect:

- That bottommost token is removed.
- All cells above in that column shift down by one.
- Top cell becomes empty.
- Extract count of active player decreases by 1.

## 9. Special Rule: Anvil

Availability:

- Only if anvil is enabled.
- Active player must have anvils remaining.
- Chosen column must contain at least one token.

Effect:

- Entire selected column is cleared.
- Anvil count of active player decreases by 1.

## 10. Special Rule: Rotate

Availability:

- Only if rotate is enabled.
- Active player must have rotates remaining.
- Active player chooses one direction: 90 degrees left or 90 degrees right.

Effect:

- Board is rotated 90 degrees in the chosen direction.
- Board dimensions are swapped: rows become old columns, columns become old rows.
- Tokens then follow gravity on the new board and fall downward.
- Rotate count of active player decreases by 1.

Neutral behavior with rotate:

- Neutral markers rotate with the board geometry.
- Neutral markers do not fall with gravity (only tokens fall).

## 11. Win Evaluation Rules

- Win scan checks every board coordinate and 4 directions.
- A candidate line is valid only if all involved cells are in bounds, non-empty, owned by the same player, and not neutral-marked.

Neutral interaction:

- Neutral-marked cells never count toward a winning line.
- Neutral-marked cells act as blockers that break line continuity.

## 12. AI Behavior

AI move set:

- AI can choose any currently legal action among drop, bomb, extract, anvil, rotate left, rotate right.
- Legal actions are generated per column and filtered by rule/resource conditions.

AI types:

- MINIMAX
- MINIMAX_ALPHA_BETA
