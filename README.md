# RUN GUIDE
---

## Run in order

Run all commands from the project root (`Final project/`):

```bash
####### Data extraction #######
# 1. Extract StatsBomb season player-position stats into extracted/player_data.csv
python3 scripts/data_selection.py

####### Training #######
# 2. Generate player-grouped splits (5-fold dev CV, 20% general test, editable manual test)
python3 -m modeling.splits

# 3. Run 5-fold CV tuning, refit all 3 models on dev, and evaluate test sets
python3 -m modeling.train_and_evaluate

####### Fun part #######
# 4. Run a player recommendation walkthrough
python3 -m modeling.recommend_player --player-name "James Milner"
```

---

## What Each Step Reads & Writes

| Step | Script | Reads | Writes |
|---|---|---|---|
| 1 | `scripts/data_selection.py` | `datasets/statsbomb-dataset/data/` | `extracted/player_data.csv` |
| 2 | `modeling/splits.py` | `extracted/player_data.csv` (`input_csv` in config) + `configs/manual_test_players.json` | `results/player_splits.csv` (creates `configs/manual_test_players.json` if missing) |
| 3 | `modeling/train_and_evaluate.py` | `extracted/player_data.csv` (`input_csv` in config) + `results/player_splits.csv` + `configs/pipeline_config.json` | `results/` (CV & test summaries, rankings, feature importances, `locked_config.json`, `model_bundle.pkl`) |
| 4 | `modeling/recommend_player.py` | `results/model_bundle.pkl` + `extracted/player_data.csv` (`input_csv` in config) | Console walkthrough (optional `--save <file>`) |

---

## Current Modeling Rules (`configs/pipeline_config.json`)

- **Positions kept (19 outfield roles):**
  - 17 standard roles at `≥ 180 min`, plus `Left Wing Back` and `Right Wing Back` at `≥ 90 min`.
  - Dropped roles: `Goalkeeper`, `Center Midfield`, `Center Back`, `Left Attacking Midfield`, `Right Attacking Midfield`.

