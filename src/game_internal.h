#ifndef GAME_INTERNAL_H
#define GAME_INTERNAL_H

/*
 * Private engine internals.
 * This header is for engine modules only and must not be used by app code.
 */

#include "game.h"

typedef struct {
    MoveType action;
    int col;
} Move;

int game_validate_config(const GameConfig *config);

int game_board_index(const Game *game, int row, int col);
int game_board_get(const Game *game, int row, int col);
void game_board_set(Game *game, int row, int col, int value);
int game_neutral_get(const Game *game, int row, int col);

int game_opponent_of(int player);
int game_ordered_column(int index, int cols);
int game_find_landing_row(const Game *game, int col);
int game_column_has_token(const Game *game, int col);
int game_bottom_token_owner(const Game *game, int col);
void game_collapse_column(Game *game, int col);
int game_clone(const Game *src, Game *dst);

int game_encode_move(int action, int col, int cols);

int game_effective_search_depth(const Game *game, const AiConfig *config);
int game_evaluate_board(const Game *game, int player);

#endif
