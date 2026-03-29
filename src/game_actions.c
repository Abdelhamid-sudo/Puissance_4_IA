#include "game_internal.h"
#include <stdlib.h>

/*
 * game_actions.c
 * Implements state-mutating turn actions: token drop, bomb handling,
 * explosion effects, extract behavior, anvil behavior, and board rotation.
 */

int drop_piece(Game *game, int col) {
    int row;

    if (!game) {
        return -1;
    }

    row = game_find_landing_row(game, col);
    if (row < 0) {
        return -1;
    }

    game_board_set(game, row, col, game->current_player);
    return row;
}

static int rotate_board(Game *game, int clockwise) {
    int player;
    int old_rows;
    int old_cols;
    int new_rows;
    int new_cols;
    int total_new_cells;
    int *new_board;
    int *new_neutral;
    int *old_board;
    int *old_neutral;

    if (!game || !game->config.rotate_enabled) {
        return -1;
    }

    player = game->current_player;
    if (player != PLAYER_ONE && player != PLAYER_TWO) {
        return -1;
    }
    if (game->rotates_remaining[player] <= 0) {
        return -1;
    }

    old_rows = game->config.rows;
    old_cols = game->config.cols;
    new_rows = old_cols;
    new_cols = old_rows;
    total_new_cells = new_rows * new_cols;

    new_board = (int *)malloc((size_t)total_new_cells * sizeof(int));
    if (!new_board) {
        return -1;
    }

    new_neutral = (int *)malloc((size_t)total_new_cells * sizeof(int));
    if (!new_neutral) {
        free(new_board);
        return -1;
    }

    for (int i = 0; i < total_new_cells; i++) {
        new_board[i] = EMPTY;
        new_neutral[i] = 0;
    }

    for (int r = 0; r < old_rows; r++) {
        for (int c = 0; c < old_cols; c++) {
            int nr;
            int nc;
            int token = game_board_get(game, r, c);
            int neutral = game_neutral_get(game, r, c);

            if (clockwise) {
                nr = c;
                nc = old_rows - 1 - r;
            } else {
                nr = old_cols - 1 - c;
                nc = r;
            }

            new_board[nr * new_cols + nc] = token;
            new_neutral[nr * new_cols + nc] = neutral;
        }
    }

    /* Swap buffers first, then collapse on the new geometry only. */
    old_board = game->board;
    old_neutral = game->neutral_cells;

    game->board = new_board;
    game->neutral_cells = new_neutral;
    game->config.rows = new_rows;
    game->config.cols = new_cols;

    for (int c = 0; c < new_cols; c++) {
        game_collapse_column(game, c);
    }

    game->rotates_remaining[player]--;

    free(old_board);
    free(old_neutral);
    return 0;
}

int rotate_board_left(Game *game) {
    return rotate_board(game, 0);
}

int rotate_board_right(Game *game) {
    return rotate_board(game, 1);
}

void explode_bomb(Game *game, int row, int col, int radius) {
    /* Clear a square blast area, then re-apply gravity on affected columns. */
    int min_row;
    int max_row;
    int min_col;
    int max_col;

    if (!game) {
        return;
    }

    min_row = row - radius;
    max_row = row + radius;
    min_col = col - radius;
    max_col = col + radius;

    if (min_row < 0) min_row = 0;
    if (max_row >= game->config.rows) max_row = game->config.rows - 1;
    if (min_col < 0) min_col = 0;
    if (max_col >= game->config.cols) max_col = game->config.cols - 1;

    for (int r = min_row; r <= max_row; r++) {
        for (int c = min_col; c <= max_col; c++) {
            game_board_set(game, r, c, EMPTY);
        }
    }

    for (int c = min_col; c <= max_col; c++) {
        game_collapse_column(game, c);
    }
}

int drop_bomb(Game *game, int col) {
    /* Bomb consumes one resource from the current player on successful drop. */
    int player;
    int row;

    if (!game || !game->config.bombs_enabled) {
        return -1;
    }

    player = game->current_player;
    if (player != PLAYER_ONE && player != PLAYER_TWO) {
        return -1;
    }
    if (game->bombs_remaining[player] <= 0) {
        return -1;
    }

    row = drop_piece(game, col);
    if (row < 0) {
        return -1;
    }

    game->bombs_remaining[player]--;
    explode_bomb(game, row, col, game->config.bomb_radius);
    return row;
}

int drop_anvil(Game *game, int col) {
    int player;

    if (!game || !game->config.anvil_enabled) {
        return -1;
    }
    if (col < 0 || col >= game->config.cols) {
        return -1;
    }

    player = game->current_player;
    if (player != PLAYER_ONE && player != PLAYER_TWO) {
        return -1;
    }
    if (game->anvils_remaining[player] <= 0) {
        return -1;
    }
    if (!game_column_has_token(game, col)) {
        return -1;
    }

    for (int row = 0; row < game->config.rows; row++) {
        game_board_set(game, row, col, EMPTY);
    }

    game->anvils_remaining[player]--;
    return 0;
}

int extract_token_from_column(Game *game, int col) {
    /* Extract removes the current player's bottommost token in a column. */
    int player;
    int remove_row = -1;

    if (!game || !game->config.extract_enabled) {
        return -1;
    }
    if (col < 0 || col >= game->config.cols) {
        return -1;
    }

    player = game->current_player;
    if (player != PLAYER_ONE && player != PLAYER_TWO) {
        return -1;
    }
    if (game->extracts_remaining[player] <= 0) {
        return -1;
    }

    for (int row = game->config.rows - 1; row >= 0; row--) {
        if (game_board_get(game, row, col) != EMPTY) {
            remove_row = row;
            break;
        }
    }

    if (remove_row < 0) {
        return -1;
    }
    if (game_board_get(game, remove_row, col) != player) {
        return -1;
    }

    for (int row = remove_row; row > 0; row--) {
        game_board_set(game, row, col, game_board_get(game, row - 1, col));
    }
    game_board_set(game, 0, col, EMPTY);

    game->extracts_remaining[player]--;
    return 0;
}
