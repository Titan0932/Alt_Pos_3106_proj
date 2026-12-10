# Beyond the Starting Position: Recommending Alternative Football Positions from Performance Statistics

**COMP 3106 A — Introduction to Artificial Intelligence (Fall 2026) · Team 11**  
**Authors:** Anjish Pradhananga, Philip Burgess

This project predicts and ranks the **Top-5 plausible outfield positions** for a football player from their season match statistics, then explains each recommendation by comparing the player's per-90 numbers against each role's training average. Models are evaluated on whether their Top-5 rankings recover a verified alternative position the player actually played in the 2015/16 FA Premier League.

---

## Setup

**Prerequisites:** Python 3.10+ and the packages in `requirements.txt` (`numpy>=2.0`, `pandas>=2.0`, `scikit-learn>=1.5`).

Run all commands from the **repository root**:

```bash
python3 -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

---

## Quickstart (Run in Order)

> **Note:** Pre-extracted stats (`extracted/player_data.csv`) and saved model outputs (`results/`) are included in the repository. To run the interactive player walkthrough immediately, you can jump straight to **Step 4**. Run Steps 1–3 to rebuild everything from scratch.

```bash
####### 1. Data extraction #######
# Extract StatsBomb 2015/16 Premier League player-position stats into extracted/player_data.csv
python3 scripts/data_selection.py

####### 2. Splits #######
# Generate deterministic player-grouped splits (5-fold dev CV, 20% general test, editable manual test)
python3 -m modeling.splits

####### 3. Training & evaluation #######
# Run 5-fold CV tuning, refit all 3 models on dev, and evaluate both held-out test sets
python3 -m modeling.train_and_evaluate

####### 4. Interactive player walkthrough #######
# Rank Top-5 positions for a player and print role-by-role statistical comparisons
python3 -m modeling.recommend_player --player-name "James Milner"
```

### Walkthrough CLI Options

```bash
# Look up by StatsBomb player_id instead of name, and save the report to a file
python3 -m modeling.recommend_player --player-id 3944 --top-k 5 --save results/walkthrough.txt
```

---

## What Each Step Reads & Writes

| Step | Script | Reads | Writes |
|---|---|---|---|
| 1 | `scripts/data_selection.py` | `datasets/statsbomb-dataset/data/` | `extracted/player_data.csv` |
| 2 | `modeling/splits.py` | `extracted/player_data.csv` (`input_csv` in config) + `configs/manual_test_players.json` | `results/player_splits.csv` (creates `configs/manual_test_players.json` if missing) |
| 3 | `modeling/train_and_evaluate.py` | `extracted/player_data.csv` + `results/player_splits.csv` + `configs/pipeline_config.json` | `results/` (CV & test summaries, rankings, feature importances, `locked_config.json`, `model_bundle.pkl`) |
| 4 | `modeling/recommend_player.py` | `results/model_bundle.pkl` + `extracted/player_data.csv` + `results/player_splits.csv` | Console walkthrough (optional `--save <file>`) |

---

## Methods, Data & Modeling Rules

- **Dataset:** [StatsBomb Open Data](https://github.com/statsbomb/open-data) — 2015/16 FA Premier League (`competition_id=2`, `season_id=27`), stored locally in `datasets/statsbomb-dataset/` (subject to `datasets/statsbomb-dataset/LICENSE.pdf`).
- **Features (28 per-90 stats):** Event totals normalized per 90 minutes across passing & chance creation, ball control & progression, shooting & possession loss, and defending & duels (`event_per_90_*` columns in `extracted/player_data.csv`).
- **Models Compared:**
  1. **Frequency Baseline** — ranks roles by how frequently they appear in the training set.
  2. **Nearest-Average Baseline** — standardizes features on the training set and ranks roles by Euclidean distance to each role's mean profile.
  3. **Random Forest** — 300-tree classifier (`scikit-learn`) outputting role probabilities, tuned across 24 hyperparameter combinations via 5-fold player-grouped CV.
- **Evaluation Metric:** **Top-5 Alternative-Position Hit Rate** — among held-out players who have at least one qualifying alternative position (`≥ 180 min`), the fraction whose Top-5 list includes at least one verified alternative. Each player is kept strictly in a single split to prevent data leakage.
- **Configuration (`configs/pipeline_config.json` & `configs/manual_test_players.json`):**
  - **Positions kept (19 outfield roles):** 17 standard roles at `≥ 180 min`, plus `Left Wing Back` and `Right Wing Back` at `≥ 90 min`.
  - **Dropped roles:** `Goalkeeper`, `Center Midfield`, `Center Back`, `Left Attacking Midfield`, `Right Attacking Midfield`.
  - **Reproducibility:** `random_seed = 42`, `general_test_fraction = 0.20`, `cv_folds = 5`, `top_k = 5`, `alternative_min_minutes = 180.0`.
  - To change the reserved manual-test cohort, edit `configs/manual_test_players.json` and re-run `python3 -m modeling.splits` followed by `python3 -m modeling.train_and_evaluate`.

---

## Results Summary

Locked Random Forest settings selected by 5-fold CV (`results/locked_config.json`): `n_estimators=300`, `max_depth=16`, `min_samples_leaf=3`, `class_weight="balanced"`, `sample_weight_mode="none"`.

| Method | 5-Fold Dev CV Hit Rate | General Test Hit Rate | Manual Test Hit Rate |
|---|---|---|---|
| **Frequency Baseline** | 51.46% (88 / 171) | 48.15% (26 / 54) | 50.00% (3 / 6) |
| **Nearest-Average Baseline** | 94.74% (162 / 171) | 88.89% (48 / 54) | 100.00% (6 / 6) |
| **Random Forest** | **95.91% (164 / 171)** | **92.59% (50 / 54)** | **100.00% (6 / 6)** |

Detailed per-player rankings, per-role breakdowns, CV tuning logs, and feature importances are saved in `results/`.

---

## Repository Structure

```text
.
├── configs/
│   ├── pipeline_config.json         # Role filters, minute thresholds, split & RF grid settings
│   └── manual_test_players.json     # Editable list of 6 held-out manual-test players
├── datasets/
│   └── statsbomb-dataset/           # StatsBomb Open Data (2015/16 Premier League events & lineups)
├── extracted/
│   └── player_data.csv              # Extracted player-position totals & 28 per-90 features
├── modeling/
│   ├── config.py                    # Shared paths, config loader, feature column helpers
│   ├── data_loader.py               # Filtering and player/role table construction
│   ├── features.py                  # Feature matrix preparation & role profile averages
│   ├── splits.py                    # Player-grouped dev/general/manual splits & 5-fold CV
│   ├── models.py                    # Frequency, Nearest-Average, and Random Forest rankers
│   ├── scorer.py                    # Top-K alternative-position hit-rate evaluation
│   ├── train_and_evaluate.py        # End-to-end CV tuning, refit, and test evaluation
│   └── recommend_player.py          # Interactive CLI player walkthrough
├── results/                         # Saved CV/test CSVs, locked_config.json, model_bundle.pkl
├── scripts/
│   └── data_selection.py            # StatsBomb JSON -> extracted/player_data.csv extractor
├── report/                          # LaTeX report source and generated figures
├── requirements.txt                 # Python dependencies
└── README.md
```
