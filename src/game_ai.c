#include "game_internal.h"
#include <stdlib.h>

/*
 * game_ai.c
 * Contains board evaluation, move generation, and search algorithms
 * (minimax and minimax with alpha-beta pruning).
 */

static int evaluate_window(const Game *game, int start_row, int start_col,
                           int dr, int dc, int player) {
    int player_count = 0;
    int opponent_count = 0;
    int empty_count = 0;
    int blocker_count = 0;
    int connect_n = game->config.connect_n;

    for (int i = 0; i < connect_n; i++) {
        int row = start_row + i * dr;
        int col = start_col + i * dc;

        if (game_neutral_get(game, row, col)) {
            blocker_count++;
            continue;
        }

        if (game_board_get(game, row, col) == player) {
            player_count++;
        } else if (game_board_get(game, row, col) == EMPTY) {
            empty_count++;
        } else {
            opponent_count++;
        }
    }

    if (blocker_count > 0) {
        /* Any neutral blocker makes this window strategically dead. */
        return 0;
    }

    if (opponent_count == 0 && player_count > 0) {
        int value = player_count * player_count * 4;
        if (player_count == connect_n - 1 && empty_count == 1) {
            value += 30;
        }
        return value;
    }

    if (player_count == 0 && opponent_count > 0) {
        int value = opponent_count * opponent_count * 4;
        if (opponent_count == connect_n - 1 && empty_count == 1) {
            value += 35;
        }
        return -value;
    }

    return 0;
}

typedef struct {
    Move move;
    int value;
} ScoredMove;

static AiSearchStats g_last_ai_search_stats = {0, 0};
static AiSearchStats *g_active_ai_search_stats = NULL;

static void stats_count_node(void) {
    if (g_active_ai_search_stats) {
        g_active_ai_search_stats->nodes_visited++;
    }
}

static void stats_count_cutoff(void) {
    if (g_active_ai_search_stats) {
        g_active_ai_search_stats->cutoffs++;
    }
}

static int compare_scored_move_desc(const void *a, const void *b) {
    const ScoredMove *ma = (const ScoredMove *)a;
    const ScoredMove *mb = (const ScoredMove *)b;

    if (ma->value < mb->value) {
        return 1;
    }
    if (ma->value > mb->value) {
        return -1;
    }
    return 0;
}

int game_evaluate_board(const Game *game, int player) {
    int score = 0;
    int rows = game->config.rows;
    int cols = game->config.cols;
    int connect_n = game->config.connect_n;
    int center_col = cols / 2;

    for (int row = 0; row < rows; row++) {
        /* Mild center bias encourages stronger positional play. */
        if (!game_neutral_get(game, row, center_col) && game_board_get(game, row, center_col) == player) {
            score += 3;
        }
    }

    for (int row = 0; row < rows; row++) {
        for (int col = 0; col <= cols - connect_n; col++) {
            score += evaluate_window(game, row, col, 0, 1, player);
        }
    }

    for (int col = 0; col < cols; col++) {
        for (int row = 0; row <= rows - connect_n; row++) {
            score += evaluate_window(game, row, col, 1, 0, player);
        }
    }

    for (int row = 0; row <= rows - connect_n; row++) {
        for (int col = 0; col <= cols - connect_n; col++) {
            score += evaluate_window(game, row, col, 1, 1, player);
        }
    }

    for (int row = 0; row <= rows - connect_n; row++) {
        for (int col = connect_n - 1; col < cols; col++) {
            score += evaluate_window(game, row, col, 1, -1, player);
        }
    }

    return score;
}

int game_effective_search_depth(const Game *game, const AiConfig *config) {
    /* Use configured depth directly; no board-size-based cap. */
    (void)game;
    int requested = config->search_depth;
    return requested;
}

static int apply_move(Game *game, Move move, int player) {
    game->current_player = player;

    if (move.action == MOVE_DROP) {
        return (drop_piece(game, move.col) >= 0) ? 0 : -1;
    }
    if (move.action == MOVE_BOMB) {
        return (drop_bomb(game, move.col) >= 0) ? 0 : -1;
    }
    if (move.action == MOVE_EXTRACT) {
        return extract_token_from_column(game, move.col);
    }
    if (move.action == MOVE_ANVIL) {
        return drop_anvil(game, move.col);
    }
    if (move.action == MOVE_ROTATE_LEFT) {
        return rotate_board_left(game);
    }
    if (move.action == MOVE_ROTATE_RIGHT) {
        return rotate_board_right(game);
    }

    return -1;
}

static int generate_moves(const Game *game, int player, Move *moves, int max_moves) {
    /* Generate all legal action variants for this turn and resource state. */
    int count = 0;

    for (int i = 0; i < game->config.cols; i++) {
        int col = game_ordered_column(i, game->config.cols);
        int has_drop = game_find_landing_row(game, col) >= 0;

        if (has_drop && count < max_moves) {
            moves[count].action = MOVE_DROP;
            moves[count].col = col;
            count++;
        }

        if (game->config.bombs_enabled && game->bombs_remaining[player] > 0 && has_drop && count < max_moves) {
            moves[count].action = MOVE_BOMB;
            moves[count].col = col;
            count++;
        }

        if (game->config.extract_enabled &&
            game->extracts_remaining[player] > 0 &&
            game_bottom_token_owner(game, col) == player &&
            count < max_moves) {
            moves[count].action = MOVE_EXTRACT;
            moves[count].col = col;
            count++;
        }

        if (game->config.anvil_enabled &&
            game->anvils_remaining[player] > 0 &&
            game_column_has_token(game, col) &&
            count < max_moves) {
            moves[count].action = MOVE_ANVIL;
            moves[count].col = col;
            count++;
        }
    }

    if (game->config.rotate_enabled && game->rotates_remaining[player] > 0) {
        if (count < max_moves) {
            moves[count].action = MOVE_ROTATE_LEFT;
            moves[count].col = 0;
            count++;
        }
        if (count < max_moves) {
            moves[count].action = MOVE_ROTATE_RIGHT;
            moves[count].col = 0;
            count++;
        }
    }

    return count;
}

static int minimax_plain(Game *game, int depth, int maximizing, int ai_player, int max_depth) {
    /* Reference implementation without pruning */
    int opponent = game_opponent_of(ai_player);
    int winner = check_winner(game);

    stats_count_node();

    if (winner == ai_player) {
        return INF_SCORE - (max_depth - depth);
    }
    if (winner == opponent) {
        return -INF_SCORE + (max_depth - depth);
    }
    if (is_full(game)) {
        return 0;
    }
    if (depth == 0) {
        return game_evaluate_board(game, ai_player) - game_evaluate_board(game, opponent);
    }

    {
        int max_moves = game->config.cols * 4 + 2;
        Move *moves = (Move *)malloc((size_t)max_moves * sizeof(Move));
        int move_count;
        int best_value;

        if (!moves) {
            return game_evaluate_board(game, ai_player) - game_evaluate_board(game, opponent);
        }

        move_count = generate_moves(game, maximizing ? ai_player : opponent, moves, max_moves);
        if (move_count == 0) {
            free(moves);
            return game_evaluate_board(game, ai_player) - game_evaluate_board(game, opponent);
        }

        best_value = maximizing ? -INF_SCORE : INF_SCORE;

        for (int i = 0; i < move_count; i++) {
            Game next;
            int value;

            if (game_clone(game, &next) != 0) {
                continue;
            }

            if (apply_move(&next, moves[i], maximizing ? ai_player : opponent) != 0) {
                free_game(&next);
                continue;
            }

            value = minimax_plain(&next, depth - 1, !maximizing, ai_player, max_depth);
            free_game(&next);

            if (maximizing) {
                if (value > best_value) {
                    best_value = value;
                }
            } else {
                if (value < best_value) {
                    best_value = value;
                }
            }
        }

        free(moves);
        return best_value;
    }
}

static int minimax_alpha_beta(Game *game, int depth, int alpha, int beta,
                              int maximizing, int ai_player, int max_depth) {
    /* Same objective as plain minimax, but prunes provably irrelevant branches. */
    int opponent = game_opponent_of(ai_player);
    int winner = check_winner(game);

    stats_count_node();

    if (winner == ai_player) {
        return INF_SCORE - (max_depth - depth);
    }
    if (winner == opponent) {
        return -INF_SCORE + (max_depth - depth);
    }
    if (is_full(game)) {
        return 0;
    }
    if (depth == 0) {
        return game_evaluate_board(game, ai_player) - game_evaluate_board(game, opponent);
    }

    {
        int max_moves = game->config.cols * 4 + 2;
        Move *moves = (Move *)malloc((size_t)max_moves * sizeof(Move));
        int move_count;

        if (!moves) {
            return game_evaluate_board(game, ai_player) - game_evaluate_board(game, opponent);
        }

        move_count = generate_moves(game, maximizing ? ai_player : opponent, moves, max_moves);
        if (move_count == 0) {
            free(moves);
            return game_evaluate_board(game, ai_player) - game_evaluate_board(game, opponent);
        }

        if (maximizing) {
            int best_value = -INF_SCORE;

            for (int i = 0; i < move_count; i++) {
                Game next;
                int value;

                if (game_clone(game, &next) != 0) {
                    continue;
                }

                if (apply_move(&next, moves[i], ai_player) != 0) {
                    free_game(&next);
                    continue;
                }

                value = minimax_alpha_beta(&next, depth - 1, alpha, beta, 0, ai_player, max_depth);
                free_game(&next);

                if (value > best_value) {
                    best_value = value;
                }
                if (value > alpha) {
                    alpha = value;
                }
                if (alpha >= beta) {
                    stats_count_cutoff();
                    break;
                }
            }

            free(moves);
            return best_value;
        } else {
            int best_value = INF_SCORE;

            for (int i = 0; i < move_count; i++) {
                Game next;
                int value;

                if (game_clone(game, &next) != 0) {
                    continue;
                }

                if (apply_move(&next, moves[i], opponent) != 0) {
                    free_game(&next);
                    continue;
                }

                value = minimax_alpha_beta(&next, depth - 1, alpha, beta, 1, ai_player, max_depth);
                free_game(&next);

                if (value < best_value) {
                    best_value = value;
                }
                if (value < beta) {
                    beta = value;
                }
                if (alpha >= beta) {
                    stats_count_cutoff();
                    break;
                }
            }

            free(moves);
            return best_value;
        }
    }
}

int get_ai_move(Game *game, const AiConfig *config) {
    int ai_player;
    int depth;
    int max_moves;
    Move *moves;
    int move_count;
    ScoredMove *scored_moves;
    int scored_count = 0;

    if (!game || !config) {
        return -1;
    }

    g_last_ai_search_stats.nodes_visited = 0;
    g_last_ai_search_stats.cutoffs = 0;
    g_active_ai_search_stats = &g_last_ai_search_stats;

    if (config->type != MINIMAX && config->type != MINIMAX_ALPHA_BETA) {
        g_active_ai_search_stats = NULL;
        return -1;
    }
    if (config->search_depth < 1 || config->search_depth > 10) {
        g_active_ai_search_stats = NULL;
        return -1;
    }

    ai_player = game->current_player;
    if (ai_player != PLAYER_ONE && ai_player != PLAYER_TWO) {
        ai_player = PLAYER_TWO;
    }

    depth = game_effective_search_depth(game, config);
    if (depth < 1) {
        depth = 1;
    }

    max_moves = game->config.cols * 4 + 2;
    moves = (Move *)malloc((size_t)max_moves * sizeof(Move));
    if (!moves) {
        g_active_ai_search_stats = NULL;
        return -1;
    }

    scored_moves = (ScoredMove *)malloc((size_t)max_moves * sizeof(ScoredMove));
    if (!scored_moves) {
        free(moves);
        g_active_ai_search_stats = NULL;
        return -1;
    }

    move_count = generate_moves(game, ai_player, moves, max_moves);
    if (move_count == 0) {
        free(scored_moves);
        free(moves);
        g_active_ai_search_stats = NULL;
        return -1;
    }

    for (int i = 0; i < move_count; i++) {
        Game next;
        int value;

        if (game_clone(game, &next) != 0) {
            continue;
        }

        if (apply_move(&next, moves[i], ai_player) != 0) {
            free_game(&next);
            continue;
        }

        if (config->type == MINIMAX) {
            value = minimax_plain(&next, depth - 1, 0, ai_player, depth);
        } else {
            value = minimax_alpha_beta(&next, depth - 1, -INF_SCORE, INF_SCORE, 0, ai_player, depth);
        }

        free_game(&next);

        scored_moves[scored_count].move = moves[i];
        scored_moves[scored_count].value = value;
        scored_count++;
    }

    if (scored_count == 0) {
        free(scored_moves);
        free(moves);
        g_active_ai_search_stats = NULL;
        return -1;
    }

    qsort(scored_moves, (size_t)scored_count, sizeof(ScoredMove), compare_scored_move_desc);

    {
        int move_code = game_encode_move(scored_moves[0].move.action,
                                         scored_moves[0].move.col,
                                         game->config.cols);
        free(scored_moves);
        free(moves);
        g_active_ai_search_stats = NULL;
        return move_code;
    }

    free(scored_moves);
    free(moves);
    g_active_ai_search_stats = NULL;
    return -1;
}

int game_get_last_ai_search_stats(AiSearchStats *out_stats) {
    if (!out_stats) {
        return -1;
    }

    out_stats->nodes_visited = g_last_ai_search_stats.nodes_visited;
    out_stats->cutoffs = g_last_ai_search_stats.cutoffs;
    return 0;
}
