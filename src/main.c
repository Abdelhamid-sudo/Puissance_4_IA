#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "game.h"

/*
 * main.c
 * Handles terminal menu input and orchestrates the game loop using the
 * public API only.
 */

static int read_int_in_range(const char *prompt, int min, int max) {
    int value;

    while (1) {
        printf("%s", prompt);
        if (scanf("%d", &value) != 1) {
            printf("Invalid input. Please enter a number.\n");
            while (getchar() != '\n');
            continue;
        }

        if (value < min || value > max) {
            printf("Value must be between %d and %d.\n", min, max);
            continue;
        }

        return value;
    }
}

static const char *player_label(int player) {
    return (player == PLAYER_ONE) ? "Player" : "AI";
}

static const char *ai_type_to_text(AiType type) {
    if (type == MINIMAX_ALPHA_BETA) {
        return "MINIMAX_ALPHA_BETA";
    }
    return "MINIMAX";
}

static void print_active_rules(const Game *game, const AiConfig *ai_config) {
    /* Print match context each turn; disabled special rules are intentionally omitted. */
    int printed_special = 0;

    printf("\n========================================\n");
    printf("Connect %d | AI %s | Depth %d\n",
           game->config.connect_n,
           ai_type_to_text(ai_config->type),
           ai_config->search_depth);

    printf("Active special rules: ");
    if (game->config.bombs_enabled) {
        printf("Bombs(radius=%d)", game->config.bomb_radius);
        printed_special = 1;
    }
    if (game->config.neutral_cells_enabled) {
        if (printed_special) {
            printf(", ");
        }
        printf("Neutral(density=%d%%)", game->config.neutral_density_percent);
        printed_special = 1;
    }
    if (game->config.extract_enabled) {
        if (printed_special) {
            printf(", ");
        }
        printf("Extract");
        printed_special = 1;
    }
    if (game->config.anvil_enabled) {
        if (printed_special) {
            printf(", ");
        }
        printf("Anvil");
        printed_special = 1;
    }
    if (game->config.rotate_enabled) {
        if (printed_special) {
            printf(", ");
        }
        printf("Rotate");
        printed_special = 1;
    }
    if (!printed_special) {
        printf("none");
    }
    printf("\n");
    printf("========================================\n");
}

static void print_player_special_resources(const Game *game, int player, const char *label) {
    int printed = 0;

    printf("%s special resources left: ", label);
    if (game->config.bombs_enabled) {
        printf("bombs=%d", game->bombs_remaining[player]);
        printed = 1;
    }
    if (game->config.extract_enabled) {
        if (printed) {
            printf(", ");
        }
        printf("extracts=%d", game->extracts_remaining[player]);
        printed = 1;
    }
    if (game->config.anvil_enabled) {
        if (printed) {
            printf(", ");
        }
        printf("anvils=%d", game->anvils_remaining[player]);
        printed = 1;
    }
    if (game->config.rotate_enabled) {
        if (printed) {
            printf(", ");
        }
        printf("rotates=%d", game->rotates_remaining[player]);
        printed = 1;
    }
    if (!printed) {
        printf("none");
    }
    printf("\n");
}

static MoveType read_player_action(const Game *game) {
    int can_bomb = game->config.bombs_enabled && game->bombs_remaining[PLAYER_ONE] > 0;
    int can_extract = game->config.extract_enabled && game->extracts_remaining[PLAYER_ONE] > 0;
    int can_anvil = game->config.anvil_enabled && game->anvils_remaining[PLAYER_ONE] > 0;
    int can_rotate = game->config.rotate_enabled && game->rotates_remaining[PLAYER_ONE] > 0;
    char action;

    while (1) {
        if (!can_bomb && !can_extract && !can_anvil && !can_rotate) {
            return MOVE_DROP;
        }

        printf("Choose action: d = drop");
        if (can_bomb) {
            printf(", b = bomb");
        }
        if (can_extract) {
            printf(", e = extract");
        }
        if (can_anvil) {
            printf(", a = anvil");
        }
        if (can_rotate) {
            printf(", l = rotate left, r = rotate right");
        }
        printf(": ");

        if (scanf(" %c", &action) != 1) {
            while (getchar() != '\n');
            continue;
        }

        if (action == 'd' || action == 'D') {
            return MOVE_DROP;
        }
        if ((action == 'b' || action == 'B') && can_bomb) {
            return MOVE_BOMB;
        }
        if ((action == 'e' || action == 'E') && can_extract) {
            return MOVE_EXTRACT;
        }
        if ((action == 'a' || action == 'A') && can_anvil) {
            return MOVE_ANVIL;
        }
        if ((action == 'l' || action == 'L') && can_rotate) {
            return MOVE_ROTATE_LEFT;
        }
        if ((action == 'r' || action == 'R') && can_rotate) {
            return MOVE_ROTATE_RIGHT;
        }

        printf("Invalid action. Try again.\n");
    }
}

static int action_requires_column(MoveType action) {
    return action == MOVE_DROP ||
           action == MOVE_BOMB ||
           action == MOVE_EXTRACT ||
           action == MOVE_ANVIL;
}

static int apply_human_move(Game *game, MoveType action, int col) {
    if (action == MOVE_DROP) {
        return drop_piece(game, col);
    }
    if (action == MOVE_BOMB) {
        return drop_bomb(game, col);
    }
    if (action == MOVE_EXTRACT) {
        return extract_token_from_column(game, col);
    }
    if (action == MOVE_ANVIL) {
        return drop_anvil(game, col);
    }
    if (action == MOVE_ROTATE_LEFT) {
        return rotate_board_left(game);
    }
    if (action == MOVE_ROTATE_RIGHT) {
        return rotate_board_right(game);
    }
    return -1;
}

static int apply_ai_move(Game *game, MoveType action, int col) {
    if (action == MOVE_DROP) {
        return drop_piece(game, col);
    }
    if (action == MOVE_BOMB) {
        return drop_bomb(game, col);
    }
    if (action == MOVE_EXTRACT) {
        return extract_token_from_column(game, col);
    }
    if (action == MOVE_ANVIL) {
        return drop_anvil(game, col);
    }
    if (action == MOVE_ROTATE_LEFT) {
        return rotate_board_left(game);
    }
    if (action == MOVE_ROTATE_RIGHT) {
        return rotate_board_right(game);
    }
    return -1;
}

int main() {
    Game game;
    GameConfig config;
    AiConfig ai_config;

    srand((unsigned int)time(NULL));

    config.rows = read_int_in_range("Choose board rows (7-25): ", 7, 25);
    config.cols = read_int_in_range("Choose board columns (7-25): ", 7, 25);

    while (1) {
        config.connect_n = read_int_in_range("Choose connect length (3-7): ", 3, 7);
        if (config.connect_n <= config.rows && config.connect_n <= config.cols) {
            break;
        }
        printf("Connect length must not exceed rows or columns.\n");
    }

    config.ai_type = read_int_in_range("Choose AI type (1 = MINIMAX, 2 = MINIMAX_ALPHA_BETA): ", 1, 2);
    config.ai_search_depth = read_int_in_range("Choose AI search depth (1-10): ", 1, 10);

    config.bombs_enabled = read_int_in_range("Enable bombs? (0 = no, 1 = yes): ", 0, 1);
    if (config.bombs_enabled) {
        config.max_bombs_per_player = read_int_in_range("Max bombs per player (1-3): ", 1, 3);
        config.bomb_radius = read_int_in_range("Bomb radius (1-5): ", 1, 5);
    } else {
        config.max_bombs_per_player = 0;
        config.bomb_radius = 1;
    }

    config.neutral_cells_enabled = read_int_in_range("Enable neutral cells? (0 = no, 1 = yes): ", 0, 1);
    if (config.neutral_cells_enabled) {
        config.neutral_density_percent = read_int_in_range("Neutral cell density in percent (5-30): ", 5, 30);
    } else {
        config.neutral_density_percent = 0;
    }

    config.extract_enabled = read_int_in_range("Enable extract rule? (0 = no, 1 = yes): ", 0, 1);
    if (config.extract_enabled) {
        config.extract_actions_per_player = read_int_in_range("Extract actions per player (1-5): ", 1, 5);
    } else {
        config.extract_actions_per_player = 0;
    }

    config.anvil_enabled = read_int_in_range("Enable anvil rule? (0 = no, 1 = yes): ", 0, 1);
    if (config.anvil_enabled) {
        config.anvil_actions_per_player = read_int_in_range("Anvil actions per player (1-3): ", 1, 3);
    } else {
        config.anvil_actions_per_player = 0;
    }

    config.rotate_enabled = read_int_in_range("Enable rotate rule? (0 = no, 1 = yes): ", 0, 1);
    if (config.rotate_enabled) {
        config.rotate_actions_per_player = read_int_in_range("Rotate actions per player (1-3): ", 1, 3);
    } else {
        config.rotate_actions_per_player = 0;
    }

    ai_config.type = (AiType)config.ai_type;
    ai_config.search_depth = config.ai_search_depth;

    if (init_game(&game, &config) != 0) {
        printf("Failed to initialize game.\n");
        return 1;
    }

    /* Fair start: randomly choose who begins this match. */
    game.current_player = (rand() % 2 == 0) ? PLAYER_ONE : PLAYER_TWO;
    printf("%s starts the game.\n", player_label(game.current_player));

    print_active_rules(&game, &ai_config);
    print_board(&game);

    while (1) {
        print_active_rules(&game, &ai_config);
        if (game.current_player == PLAYER_ONE) {
            int col = -1;
            MoveType action;

            print_player_special_resources(&game, PLAYER_ONE, "Player");

            action = read_player_action(&game);
            if (action_requires_column(action)) {
                col = read_int_in_range("Choose a column: ", 1, game.config.cols) - 1;
            }

            if (apply_human_move(&game, action, col) < 0) {
                if (action == MOVE_EXTRACT) {
                    printf("Invalid extract. You can only extract if your token is at the bottom of that column.\n");
                } else if (action == MOVE_ROTATE_LEFT || action == MOVE_ROTATE_RIGHT) {
                    printf("Invalid rotate. No rotates left or rule disabled.\n");
                } else {
                    printf("Invalid move, try again.\n");
                }
                continue;
            }
        } else {
            print_player_special_resources(&game, PLAYER_TWO, "AI");
            printf("AI is thinking...\n");

            {
                int move_code = get_ai_move(&game, &ai_config);
                int action_code = decode_move_action(&game, move_code);
                int ai_col = decode_move_column(&game, move_code);
                MoveType ai_action = (MoveType)action_code;

                if (move_code < 0 || action_code < 0 || ai_col < 0) {
                    printf("AI failed to choose a valid move.\n");
                    break;
                }

                if (apply_ai_move(&game, ai_action, ai_col) < 0) {
                    printf("AI produced an invalid move.\n");
                    break;
                }

                if (ai_action == MOVE_DROP) {
                    printf("AI drops in column %d\n", ai_col + 1);
                } else if (ai_action == MOVE_BOMB) {
                    printf("AI uses a bomb in column %d\n", ai_col + 1);
                } else if (ai_action == MOVE_EXTRACT) {
                    printf("AI uses extract in column %d\n", ai_col + 1);
                } else if (ai_action == MOVE_ROTATE_LEFT) {
                    printf("AI rotates the board left\n");
                } else if (ai_action == MOVE_ROTATE_RIGHT) {
                    printf("AI rotates the board right\n");
                } else {
                    printf("AI uses anvil in column %d\n", ai_col + 1);
                }
            }
        }

        print_board(&game);

        /* Win/draw evaluation is always done after the active player applies a move. */
        if (check_winner(&game) == game.current_player) {
            if (game.current_player == PLAYER_ONE) {
                printf("Player 1 wins!\n");
            } else {
                printf("AI wins!\n");
            }
            break;
        }
        if (is_full(&game)) {
            printf("Draw game!\n");
            break;
        }

        /* Alternate turns only if no terminal condition was reached. */
        game.current_player = (game.current_player == PLAYER_ONE) ? PLAYER_TWO : PLAYER_ONE;
    }

    free_game(&game);
    return 0;
}