#include "game_internal.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/*
 * game_core.c
 * Owns configuration validation, lifecycle, board memory access helpers,
 * board rendering, and generic utility functions shared by other modules.
 */

int game_validate_config(const GameConfig *config) {
    /* Centralized guardrail: keep all user-provided options within supported limits. */
    if (!config) {
        return 0;
    }

    if (config->rows < 7 || config->rows > 25) {
        return 0;
    }
    if (config->cols < 7 || config->cols > 25) {
        return 0;
    }
    if (config->connect_n < 3 || config->connect_n > 7) {
        return 0;
    }
    if (config->connect_n > config->rows || config->connect_n > config->cols) {
        return 0;
    }

    if (config->ai_type != MINIMAX && config->ai_type != MINIMAX_ALPHA_BETA) {
        return 0;
    }
    if (config->ai_search_depth < 1 || config->ai_search_depth > 10) {
        return 0;
    }

    if (config->bombs_enabled != 0 && config->bombs_enabled != 1) {
        return 0;
    }
    if (config->bombs_enabled) {
        if (config->max_bombs_per_player < 1 || config->max_bombs_per_player > 3) {
            return 0;
        }
        if (config->bomb_radius < 1 || config->bomb_radius > 5) {
            return 0;
        }
    }

    if (config->neutral_cells_enabled != 0 && config->neutral_cells_enabled != 1) {
        return 0;
    }
    if (config->neutral_cells_enabled) {
        if (config->neutral_density_percent < 5 || config->neutral_density_percent > 30) {
            return 0;
        }
    }

    if (config->extract_enabled != 0 && config->extract_enabled != 1) {
        return 0;
    }
    if (config->extract_enabled) {
        if (config->extract_actions_per_player < 1 || config->extract_actions_per_player > 5) {
            return 0;
        }
    }

    if (config->anvil_enabled != 0 && config->anvil_enabled != 1) {
        return 0;
    }
    if (config->anvil_enabled) {
        if (config->anvil_actions_per_player < 1 || config->anvil_actions_per_player > 3) {
            return 0;
        }
    }

    if (config->rotate_enabled != 0 && config->rotate_enabled != 1) {
        return 0;
    }
    if (config->rotate_enabled) {
        if (config->rotate_actions_per_player < 1 || config->rotate_actions_per_player > 3) {
            return 0;
        }
    }

    return 1;
}

void game_set_random_seed(unsigned int seed) {
    srand(seed);
}

int game_board_index(const Game *game, int row, int col) {
    return row * game->config.cols + col;
}

int game_board_get(const Game *game, int row, int col) {
    return game->board[game_board_index(game, row, col)];
}

void game_board_set(Game *game, int row, int col, int value) {
    game->board[game_board_index(game, row, col)] = value;
}

int game_neutral_get(const Game *game, int row, int col) {
    return game->neutral_cells[game_board_index(game, row, col)];
}

int game_opponent_of(int player) {
    return (player == PLAYER_ONE) ? PLAYER_TWO : PLAYER_ONE;
}

int game_ordered_column(int index, int cols) {
    /* Prefer center-first column order to improve move quality and pruning. */
    int center = cols / 2;
    int offset;

    if (index == 0) {
        return center;
    }

    offset = (index + 1) / 2;
    if (index % 2 == 1) {
        return center - offset;
    }
    return center + offset;
}

int game_find_landing_row(const Game *game, int col) {
    if (col < 0 || col >= game->config.cols) {
        return -1;
    }

    for (int row = game->config.rows - 1; row >= 0; row--) {
        if (game_board_get(game, row, col) == EMPTY) {
            return row;
        }
    }
    return -1;
}

int game_column_has_token(const Game *game, int col) {
    for (int row = game->config.rows - 1; row >= 0; row--) {
        if (game_board_get(game, row, col) != EMPTY) {
            return 1;
        }
    }
    return 0;
}

int game_bottom_token_owner(const Game *game, int col) {
    if (col < 0 || col >= game->config.cols) {
        return EMPTY;
    }

    for (int row = game->config.rows - 1; row >= 0; row--) {
        int token = game_board_get(game, row, col);
        if (token != EMPTY) {
            return token;
        }
    }

    return EMPTY;
}

void game_collapse_column(Game *game, int col) {
    /*
     * Stable gravity pass: compact non-empty tokens downward while preserving
     * their relative vertical order.
     */
    int write_row = game->config.rows - 1;

    for (int row = game->config.rows - 1; row >= 0; row--) {
        int token = game_board_get(game, row, col);
        if (token != EMPTY) {
            if (write_row != row) {
                game_board_set(game, write_row, col, token);
                game_board_set(game, row, col, EMPTY);
            }
            write_row--;
        }
    }

    while (write_row >= 0) {
        game_board_set(game, write_row, col, EMPTY);
        write_row--;
    }
}

int game_clone(const Game *src, Game *dst) {
    /* Deep-copy board state so AI search branches can mutate safely. */
    int total_cells;

    if (!src || !dst) {
        return -1;
    }

    total_cells = src->config.rows * src->config.cols;

    *dst = *src;
    dst->board = (int *)malloc((size_t)total_cells * sizeof(int));
    if (!dst->board) {
        return -1;
    }

    dst->neutral_cells = (int *)malloc((size_t)total_cells * sizeof(int));
    if (!dst->neutral_cells) {
        free(dst->board);
        dst->board = NULL;
        return -1;
    }

    memcpy(dst->board, src->board, (size_t)total_cells * sizeof(int));
    memcpy(dst->neutral_cells, src->neutral_cells, (size_t)total_cells * sizeof(int));

    return 0;
}

int game_encode_move(int action, int col, int cols) {
    /* The same cols value must be used for both encode and decode of a move code. */
    return action * cols + col;
}

int decode_move_action(const Game *game, int move_code) {
    if (!game || move_code < 0 || game->config.cols <= 0) {
        return -1;
    }
    return move_code / game->config.cols;
}

int decode_move_column(const Game *game, int move_code) {
    int col;

    if (!game || move_code < 0 || game->config.cols <= 0) {
        return -1;
    }

    col = move_code % game->config.cols;
    if (col < 0 || col >= game->config.cols) {
        return -1;
    }
    return col;
}

int init_game(Game *game, const GameConfig *config) {
    int total_cells;

    if (!game || !game_validate_config(config)) {
        return -1;
    }

    total_cells = config->rows * config->cols;

    game->board = (int *)malloc((size_t)total_cells * sizeof(int));
    if (!game->board) {
        return -1;
    }

    game->neutral_cells = (int *)malloc((size_t)total_cells * sizeof(int));
    if (!game->neutral_cells) {
        free(game->board);
        game->board = NULL;
        return -1;
    }

    game->config = *config;
    memset(game->board, 0, (size_t)total_cells * sizeof(int));
    memset(game->neutral_cells, 0, (size_t)total_cells * sizeof(int));

    game->current_player = PLAYER_ONE;
    game->winner = 0;

    game->bombs_remaining[PLAYER_ONE] = config->bombs_enabled ? config->max_bombs_per_player : 0;
    game->bombs_remaining[PLAYER_TWO] = config->bombs_enabled ? config->max_bombs_per_player : 0;

    game->extracts_remaining[PLAYER_ONE] = config->extract_enabled ? config->extract_actions_per_player : 0;
    game->extracts_remaining[PLAYER_TWO] = config->extract_enabled ? config->extract_actions_per_player : 0;

    game->anvils_remaining[PLAYER_ONE] = config->anvil_enabled ? config->anvil_actions_per_player : 0;
    game->anvils_remaining[PLAYER_TWO] = config->anvil_enabled ? config->anvil_actions_per_player : 0;

    game->rotates_remaining[PLAYER_ONE] = config->rotate_enabled ? config->rotate_actions_per_player : 0;
    game->rotates_remaining[PLAYER_TWO] = config->rotate_enabled ? config->rotate_actions_per_player : 0;

    if (config->neutral_cells_enabled) {
        /* Best-effort random placement; capped retries avoid pathological loops. */
        int target = (total_cells * config->neutral_density_percent) / 100;
        int placed = 0;
        int max_tries = total_cells * 20;

        for (int tries = 0; tries < max_tries && placed < target; tries++) {
            int idx = rand() % total_cells;
            if (game->neutral_cells[idx] == 0) {
                game->neutral_cells[idx] = 1;
                placed++;
            }
        }
    }

    return 0;
}

void free_game(Game *game) {
    if (!game) {
        return;
    }

    free(game->board);
    free(game->neutral_cells);

    game->board = NULL;
    game->neutral_cells = NULL;
}

void print_board(Game *game) {
    /* Fixed-width cells keep board symbols and column indices visually aligned. */
    for (int row = 0; row < game->config.rows; row++) {
        for (int col = 0; col < game->config.cols; col++) {
            char piece;
            int token = game_board_get(game, row, col);

            if (game_neutral_get(game, row, col)) {
                piece = '$';
            } else if (token == EMPTY) {
                piece = '.';
            } else if (token == PLAYER_ONE) {
                piece = 'X';
            } else {
                piece = 'O';
            }
            printf("%2c ", piece);
        }
        printf("\n");
    }

    for (int col = 0; col < game->config.cols; col++) {
        printf("%2d ", col + 1);
    }
    printf("\n");
}

int is_full(Game *game) {
    for (int col = 0; col < game->config.cols; col++) {
        if (game_board_get(game, 0, col) == EMPTY) {
            return 0;
        }
    }
    return 1;
}
