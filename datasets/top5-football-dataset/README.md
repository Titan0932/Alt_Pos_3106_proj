# Top-5 European Leagues — Player Dataset & Scouting Toolkit

A merged football dataset for **2022/23 through 2025/26** across the Premier
League, La Liga, Serie A, Bundesliga and Ligue 1, with a searchable player-card
viewer and Barcelona scouting models.

**11,434 player-club-season rows · 240 columns · 5 leagues · 4 seasons**

---

## What you get

The statistical fields are grouped below. Availability varies by season.

| | |
|---|---|
| **Attacking** | xG, non-penalty xG, xA, xGChain, xGBuildup, shots, shots inside the box, big chances, conversion |
| **Defending** | aerial and ground duels won (% and volume), clearances, interceptions, blocks, tackles won %, errors leading to shots/goals, times dribbled past |
| **Passing** | accuracy, own-half vs opposition-half split, final-third passes, long balls, key passes |
| **Pressing** | possession won in the attacking third, ball recoveries |
| **Physical** | **measured** top speed (km/h), distance covered, sprints *(2025/26)* |
| **Market** | value, wage, release clause, contract dates, ~40 EA attribute ratings |
| **Shot-level** | 2,726 Barcelona shots and 2,629 World Cup 2026 shots with xG and pitch coordinates |

Expected goals and SofaScore defense and passing each cover roughly **94%**
of rows. Measured speed, distance and sprints are available in 2025/26.
SoFIFA coverage depends on the game edition and field. See
[coverage by season](docs/DATA_QUALITY.md).

## Why it needed building

FBref is the usual free source for advanced football stats, and it currently
serves its advanced tables **near-empty**. Verified on a fresh 7.5 MB fetch with
caching disabled, so this is not a stale-cache artifact:

| FBref table | State at source | What this dataset uses instead |
|---|---|---|
| `possession` | 20 / 20 columns empty | SofaScore touches, duels, dribbles |
| `gca` (chance creation) | 16 / 16 empty | Understat xA + xGChain, SofaScore key passes |
| `passing` | 19 / 20 empty | SofaScore passing splits by pitch zone |
| `defense` | 14 / 16 empty | SofaScore duels, clearances, interceptions, errors |
| `keeper_adv` | 23 / 25 empty | SofaScore goalkeeper detail |
| `standard`, `shooting`, `playing_time`, `keeper`, `misc` | **fine** | used directly |

The two recent FBref snapshots omit expected goals, progressive action
counts and aerial duels. Understat and SofaScore provide selected comparable
metrics. The column prefixes identify their source.

## Sources

| Source | Provides | Access |
|---|---|---|
| **FBref** | goals, assists, shots, minutes, cards | `soccerdata` |
| **Understat** | xG, npxG, xA, xGChain, xGBuildup | `soccerdata` |
| **SofaScore** | duels, aerials, clearances, interceptions, tackles, own/opposition-half passing, errors, pressing, **measured physical data** (top speed, distance covered, sprints), plus every shot with coordinates | public API and historical CSV exports |
| **SoFIFA** | game-edition positions, values, wages, contract dates and scouted attributes | public pages and roster archives |

**Transfermarkt is deliberately absent.** It blocks automated access behind a
human-verification wall, which was not circumvented. SoFIFA valuations stand in
for the money side — see limitations.

## Dataset and viewer

| File | Shape | Use |
|---|---|---|
| `data/master/player_seasons.csv` | 11,434 × 240 | Canonical merged data. Use `player_key` with league, season and club. |
| `data/master/player_seasons_adj.csv` | 11,434 × 274 | Adds possession-adjusted volume metrics. |
| `data/master/players.json` | 5,071 cards | Per-player history, latest-season percentiles and EA attributes where available. |
| `output/player_cards.html` | 3,226 player cards | Preserved Blaugrana Scout Room snapshot with attributes, scouting context and season history. |
| `output/project_player_cards.html` | 5,071 players | Offline project viewer with separate Season and Overall views for performance, match detail, EA attributes and percentiles. |
| `data/project/premier_league_seasons.csv` | 2,060 × 74 | Premier League match totals, exposure, tracking and reference fields. |

`data/clean/` contains standardized per-source tables and the FBref/Understat
intermediate `scout_base.csv`. Use the master CSV for the merged feature table.
Barcelona match and shot files and the World Cup tables cover their own
competitions and are independent of the league-season backfill.

See the [position project data notes](docs/PROJECT_DATA.md) and [field audit](docs/PROJECT_FIELD_AUDIT.csv) for coverage, units and feature-selection decisions.

## Quick start

```python
import pandas as pd
df = pd.read_csv('data/master/player_seasons.csv')

# best young forwards by non-penalty xG per 90 (min ~900 minutes)
elig = df[(df.nineties >= 10) & (df.age <= 23) & df.pos.str.contains('FW', na=False)]
elig.nlargest(10, 'np_xg_p90')[
    ['player', 'team', 'season_label', 'np_xg_p90', 'fifa_value_eur', 'fifa_contract_end']
]

# ball-playing centre-backs: accurate, genuinely quick, low-risk
# ss_topSpeed is MEASURED (km/h) - prefer it over EA's scouted fifa_pace
cb = df[(df.nineties >= 10) & (df.ss_accuratePassesPercentage > 90)]
cb.nlargest(10, 'ss_topSpeed')[
    ['player', 'team', 'ss_topSpeed', 'ss_aerialDuelsWonPercentage', 'ss_errorLeadToShot']
]
```

Full column dictionary: [`data/clean/README.md`](data/clean/README.md).
See the [accuracy audit](docs/DATA_AUDIT.md) and [validation results](docs/DATA_QUALITY.md).

## Methods worth stealing

Two ideas here generalise beyond this dataset.

**1. Possession adjustment — judge the player, not his team.**
A forward at a 68%-possession side is handed chances; one at 48% receives in
transition under pressure. `scripts/team_adjust.py` splits metrics in two:
ratio metrics (box share, xG per shot, duel and pass percentages) are already
team-neutral and left alone; volume metrics are scaled against league-season median
possession — in-possession actions divided by relative possession,
out-of-possession actions multiplied by it.

**2. Filter by type, then rank by level.**
Similarity finds players who do the same *job*, not players who do it *well*.
`scripts/type_then_quality.py` takes the N closest season profiles to a template
player, then ranks only those on the fit model. The nearest profile match to a
given striker is often a distinctly lesser player.

## Repo layout

```
data/
  players/ teams/ schedule/     raw FBref pulls
  understat/                    xG by season
  barcelona/  worldcup/         shot-level and match-level data
  clean/                        tidy, flat, documented
  master/                       merged dataset + nested JSON
  project/                      Premier League working extract
scripts/                        every pull, clean, merge and model step
docs/                           project log, data quality report
output/                         card viewer, shot maps, model results
```

## Add seasons or rebuild

Run from the repository root. The historical data in this checkout uses
[worldfootballR's FBref archive](https://github.com/JaseZiv/worldfootballR_data/releases/tag/fb_big5_advanced_season_stats)
and [xGTables' Understat exports](https://www.xgtables.io/understat-data/).
To repeat the 2022/23 and 2023/24 import or request a different completed season
covered by both archives, pass the starting year.

```bash
python -m pip install -r requirements.txt pyreadr
python scripts/pull_history.py --seasons 2022 2023
python scripts/backfill_history.py
```

The archive importer adds the Big Five FBref player standard, player shooting and
team standard tables. It also adds the five Understat league CSVs per season in
the repository's existing Understat format, combined into one file per season.
It keeps existing league-season partitions. Historical `team_id` can be blank
when the club is absent from the saved Understat team IDs.

`backfill_history.py` imports 2022/23 and 2023/24 passing and defensive data from
the [TFM SofaScore archive](https://github.com/pablo29llori/TFM/tree/67afa58485e6605b52dd8117341385cdcbe2571b/data/raw/sofascore),
FBref player miscellaneous and defense tables from worldfootballR, and roster
snapshots from [FIFA 23](https://github.com/MithileshAnavkar/FOOTEM/blob/d361b4fe145054d973b0b6f0dcedbab9cbdb9a5a/Data/players_fifa23.csv)
and [EA FC 24](https://github.com/stephensoccer/EA-Sports-FC-24-Players-Data/tree/fa16d9bd06b5afd9c56fc8a1f282ece855a9edde).
The [FC 24 best-position export](https://github.com/07fahim/Top-FIFA-Players-Analysis-2012-2025/blob/c45bc8c469cafbba3f908060a8d1c1488c3b3ba9/data/scraped/fifa_players_fc_24.csv)
covers a smaller player sample. The importer links that file by game player ID.

The direct pull scripts also accept `--seasons START_YEAR ...` and default to
2024/25 and 2025/26. Direct refresh requires the upstream endpoints to respond
with the expected data. During the historical import, FBref and SofaScore
returned HTTP 403 and the direct Understat reader received HTML where it
expected JSON.

```bash
python scripts/pull.py --seasons 2022 2023
python scripts/understat_pull.py --seasons 2022 2023
python scripts/sofascore_seasons.py --seasons 2022 2023  # resumable
```

Build from the files on disk with no network requests. This also works on the
included snapshots without running the pulls.

```bash
python scripts/clean.py
python scripts/scout_base.py
python scripts/build_master.py
python scripts/team_adjust.py
python scripts/build_cards.py
python scripts/build_project_viewer.py
python scripts/validate.py
```

The original Scout Room HTML is a preserved snapshot. The [audit instructions](docs/DATA_AUDIT.md#reproduce-the-checks) document the optional independent fixture comparison.

## What to account for in evaluation

- **Row grain.** FBref counts describe club stints. Understat totals describe a
  player in one league-season and can repeat across same-league club stints.
  SofaScore totals have the same grain. Use the audited `player_key` for grouping.
  Use one value per player and league-season before summing those totals. For
  player-disjoint evaluation, keep all stints and seasons for a player together.
- **Position labels.** FBref's season-level `pos` lists broad groups, such as
  defender or midfielder. Evaluation by specific position needs match lineups
  and minutes in each role. The Barcelona and World Cup files are narrow
  examples, with no full Big Five position-by-event dataset.
- **Source coverage.** SofaScore totals cover all four seasons. Measured
  physical fields are available for 2025/26. Keep blank values as missing
  measurements when defining a feature set.
- **Game-edition fields.** `fifa_edition` identifies the roster behind
  `fifa_best_position` and related attributes. Best position can serve as a
  secondary label for reproducing EA roster ratings. Evaluation against actual
  roles needs lineup and event evidence. If predicting the EA label, use match
  features and exclude EA attributes to avoid learning from the same ratings
  used to assign the label. The two latest seasons share an EA FC 26 snapshot.
- **Identity.** Sources are joined by normalized name, league, season and club
  where available. The fallback matches are heuristic. Use the
  [quality report](docs/DATA_QUALITY.md) for coverage and cross-source checks.

## Licence and terms

The **code** in `scripts/` is MIT licensed — see [LICENSE](LICENSE).

The **data** is not mine to license. It was collected from publicly accessible
pages; no paywall, login or bot-protection was circumvented. Each source retains
rights to its own data under its own terms. Provided for research and education —
**verify the relevant terms before redistributing or using commercially.**
