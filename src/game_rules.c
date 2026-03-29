#include "game_internal.h"

/*
 * game_rules.c
 * Contains winner detection logic for dynamic connect length while honoring
 * neutral-cell blocker semantics.
 */

int check_winner(Game *game) {
    /* Direction vectors: horizontal, vertical, descending, ascending diagonal. */
    static const int directions[4][2] = {
        {0, 1},
        {1, 0},
        {1, 1},
        {1, -1}
    };

    int rows = game->config.rows;
    int cols = game->config.cols;
    int connect_n = game->config.connect_n;

    for (int row = 0; row < rows; row++) {
        for (int col = 0; col < cols; col++) {
            int token = game_board_get(game, row, col);

            if (token == EMPTY || game_neutral_get(game, row, col)) {
                continue;
            }

            for (int d = 0; d < 4; d++) {
                int dr = directions[d][0];
                int dc = directions[d][1];
                int end_row = row + (connect_n - 1) * dr;
                int end_col = col + (connect_n - 1) * dc;
                int matches = 1;

                if (end_row < 0 || end_row >= rows || end_col < 0 || end_col >= cols) {
                    continue;
                }

                for (int step = 1; step < connect_n; step++) {
                    int r = row + step * dr;
                    int c = col + step * dc;

                    /* Neutral cells are blockers and never count for a line. */
                    if (game_neutral_get(game, r, c) || game_board_get(game, r, c) != token) {
                        matches = 0;
                        break;
                    }
                }

                if (matches) {
                    return token;
                }
            }
        }
    }

    return 0;
}