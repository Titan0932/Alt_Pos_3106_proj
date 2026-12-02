# clean/ — standardized source tables

Flat source tables and the intermediate `scout_base.csv`. The merged
feature table lives in [data/master](../master/README.md).
`scripts/clean.py` flattens the league and event tables. The SofaScore and
SoFIFA pulls write their flat source CSVs directly here.

## Conventions (apply everywhere)

- **Columns:** single-row, `snake_case`. FBref stat groups are prefixed, e.g.
  `performance_gls`, `per_90_minutes_gls`, `expected_xg` (where present).
- **Seasons:** `"2223"` = 2022/23, through `"2526"` = 2025/26.
- **Team names:** canonical, no club affixes — `Barcelona`, not `FC Barcelona`.
  Use league, season and club together and verify provider-specific aliases.
- **Shot coordinates:** `x`, `y` on a **0–100** scale, attacking toward `x=100`.
  Understat is rescaled and SofaScore longitude is flipped. Lateral coordinates retain the provider’s orientation.
- **xG:** present in Understat/SofaScore-derived files. FBref files have **no xG**
  (the source is currently serving pages with xG stripped).

## Files

| File | Rows | What / key columns |
|---|---|---|
| `players/<stat>.csv` (11) | Varies | Historical coverage includes Big Five standard, shooting, defense and miscellaneous. Portugal and the Netherlands appear in 2024/25 and 2025/26. Join with `league, season, team, player, born` to distinguish players sharing a name. No xG. |
| `teams/<stat>.csv` (11) | Varies | Historical coverage is Big Five team standard stats. Join: `league, season, team`. |
| `understat_players.csv` | 11,132 | Big Five per-player league-season xG (`xg, np_xg, xa, xg_chain, xg_buildup, shots, key_passes`). Use `league, season, player_id` within Understat. |
| `wc_players/<stat>.csv` (11) | 1,039 | World Cup 2026 player stats (incl. a `club` column). |
| `wc_teams/<stat>.csv` (11) | 48 | World Cup 2026 team stats. |
| `barca_shots.csv` | 2,726 | **Unified Barça shots** — La Liga (Understat) + Champions League (SofaScore). `season, competition, date, team, player, xg, x, y, situation, body_part, outcome, minute, source`. `outcome` records the shot result. `credited_goal_team` records the team that received the goal, including own goals. |
| `barca_passing_network.csv` | 1,980 | Per-player-per-match node layout, all comps. `season, date, competition, venue, opponent, player, avg_x, avg_y, touches`. Node positions only (no pass edges). |
| `barca_allcomps_2425.csv` / `_2526.csv` | 60 / 57 | Every Barça match, all comps: `date, comp, venue, result, gf, ga, opponent, poss, formation, …`. The match logs contain scores and context. Use the shot file for La Liga and Champions League xG. |
| `wc_shots.csv` | 2,629 | World Cup shots across all 104 fixtures, with shootout attempts marked. `date` is the local fixture date. `date_sofascore` retains the source date. |

## Quick start

```python
import pandas as pd
shots = pd.read_csv('data/clean/barca_shots.csv')
barca = shots[shots.team == 'Barcelona']
# xG per player, both competitions
barca.groupby('player').xg.sum().sort_values(ascending=False).head(10)
```

## Coverage ceiling (no free source fills these for 24/25–25/26)

- xG for Copa del Rey / Supercopa (patchy) and for FBref tables (stripped).
- True pass **edges** and chance-creation **origin** coordinates (need paid event data).

## sofifa_players.csv (2,790) — money + physical

Current-snapshot player data from SoFIFA (EA FC 26). **Transfermarkt blocks
automated access behind human verification**, so this is the substitute for the
money side.

`player, surname_key, positions, team, league, age, overall, potential,
value_eur, wage_eur, release_clause_eur, contract_start, contract_end,
pace, acceleration, sprint_speed, jumping, strength, heading,
def_awareness, standing_tackle, sliding_tackle, defending, physical, ...`

- **Values are EA's model, not Transfermarkt quotes** — directionally useful,
  not a transfer fee. `release_clause_eur` is often the more actionable number
  for La Liga targets.
- `contract_end` is populated for 2,520 / 2,790. Loan expiry uses `loan_date_end`.
- **Pace/acceleration/sprint are EA scouted ratings, not GPS data.** Use as a
  screening filter for the high-line CB question, not as truth.
- One row per player (current snapshot), **not** per season.
- Joining: SoFIFA abbreviates first names ("K. Mbappé"), so the master compares names, club, birth year and age where available.

## sofifa_player_seasons.csv — historical game rosters

FIFA 23 supplies the 2022/23 roster. EA FC 24 supplies the 2023/24 roster,
with a smaller supplementary export for best-position and summary ratings.
The CSV stores archive player IDs and the game edition. The master joins to
league players using names, clubs and age or birth year. See the
[import instructions](../../README.md#add-seasons-or-rebuild).

## sofascore_player_seasons.csv (10,984 × 123) — 2022/23 to 2025/26

Per-player season aggregates for the top-5 leagues from
SofaScore. **This is the primary source for defensive and passing detail**,
because FBref now serves those tables empty (see ceiling note above).

Common fields with coverage that depends on season: `minutesPlayed, aerialDuelsWon(+Percentage),
groundDuelsWon(+Percentage), totalDuelsWonPercentage, clearances,
interceptions, blockedShots, tackles, tacklesWon(+Percentage),
accuratePasses(+Percentage), accurateOwnHalfPasses,
accurateOppositionHalfPasses, accurateLongBalls(+Percentage),
accurateFinalThirdPasses, keyPasses, errorLeadToShot, errorLeadToGoal`
plus attacking fields (goals, xG, bigChancesMissed, etc.).

Source key: `league, season, player_id`.


## Measured physical data (2025/26 only)

SofaScore reports real tracking figures, not estimates:

| Column | Meaning |
|---|---|
| `ss_topSpeed` | season maximum speed, km/h (max ≈ 37.2) |
| `ss_kilometersCovered` | total distance over the season |
| `ss_numberOfSprints` | total sprints over the season |

Available for **2025/26 only** (90% of that season's master rows after the league-aware join).

These tracked values are distinct from the game rating `fifa_pace`. Top
speed is a season maximum and depends on playing exposure. See the
[accuracy audit](../../docs/DATA_AUDIT.md) for coverage, checked units and
provider differences.
