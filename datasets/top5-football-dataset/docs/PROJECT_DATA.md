# Top-5 Football Dataset field review

Keep the season profiles broad enough to explore role differences. Use a
shorter, explicit list of match features when training the recommender.
Training by specific position and scoring verified alternatives require
lineups, position spells and events. FBref's `pos` gives broad season groups.
SoFIFA's `fifa_best_position` describes a game roster and is useful as a
separate comparison.

## What to keep and how to use it

| Decision | Fields and why |
| --- | --- |
| Start with match features | Use the shortlist in `scripts/project_profiles.py` as candidate match features. They cover shooting, chance creation, touches, pass volume and accuracy, attacking distribution, dribbling, defensive actions, and aerial and ground duel success. Keep the raw counts, attempts and provider minutes for each rate. Derive equivalents from role-linked events before training. |
| Keep for targeted comparisons | The expanded extract adds shot location, big chances, xG chain and buildup, own- and opposition-half attempts and completions, long-ball and cross attempts, dribble attempts, turnovers, tackles won, blocks, recoveries, fouls, and errors. These can reveal differences between roles within the broad FBref groups. Related features can overlap, so compare small additions using the same player-grouped folds. |
| Keep as exposure and context | Keep names, identifiers, clubs, minutes, appearances and starts for joining, eligibility and display. Keep goals, assists and discipline for context or a targeted feature test. Keep preferred foot, height, weight, game overall, and best position with the EA edition in the extract. The baseline inputs come from match events. |
| Use in a separate analysis | Measured speed, distance and sprints cover 2025/26 only. Ball recoveries cover one 2022/23 Premier League outfield profile, then 91–98% in the following seasons. SoFIFA technical, mental and physical ratings describe the game’s assessment of a player. Use them for scouting context or a separate model comparison. Both recent seasons share the EA FC 26 snapshot. Declare the edition and keep observed role labels separate from game ratings. |
| Leave out of default features | Keep alternate-provider goals, shots, key passes and expected goals in the master for cross-checks. Recalculate percentages and per-90 rates from the selected counts and denominators. Market values, wages and contract dates support a separate scouting question. Keep goalkeeper fields in the master and Scout Room for goalkeeper analysis. |

Premier League possession files contain no populated carry counts. Use
event-level carries for that candidate feature. Successful dribbles count a
different action. Attacking-third possession wins count one outcome of
pressing and cover fewer actions than a count of pressures. Shot and pass
definitions can also differ by provider. In 1,830 comparable single-club
Premier League rows, FBref and SofaScore agreed on goal totals for all rows and
shot totals for 1,725. Of 1,793 rows with both key-pass counts, SofaScore and
Understat agreed on 1,396.

## Premier League coverage and the minutes cutoff

| Season | Outfield profiles | At least 450 league minutes | SofaScore minutes present | Understat minutes present | All 20 core measures available |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2022/23 | 515 | 381 | 502 | 502 | 428 |
| 2023/24 | 530 | 372 | 520 | 513 | 425 |
| 2024/25 | 518 | 366 | 508 | 503 | 422 |
| 2025/26 | 497 | 372 | 452 | 481 | 382 |

A 450-minute cutoff hides 569 of 2,060 outfield profiles. The median profile age is 22 below the cutoff and 25 at or above it. The
project viewer includes players with any positive minutes. Its percentile
panels compare players in the same primary FBref group across the five leagues,
using at least 450 **league** minutes in the selected season or the overall
dataset window. The proposed 450-minute training threshold refers to
minutes **in one role**, and a qualifying alternative needs 180 minutes
across at least three matches.

Requiring every core value would exclude 403 profiles. Some blanks come from
missing source rows and others come from zero attempts. Keep raw exposure and
attempts so these cases can be handled explicitly. SofaScore tracking covers
90.3% of 2025/26 Premier League outfield profiles. The EA FC 24 best-position
field covers only 5.1% of 2023/24 profiles. Those gaps matter when comparing
seasons or using game roles as a secondary reference.

## Where to look

| File | What it contains |
| --- | --- |
| [Project player cards](../output/project_player_cards.html) | The original Scout Room measures in a season-by-season and Overall layout. Each period shows performance, match detail, EA attributes and peer percentiles. |
| [Premier League working CSV](../data/project/premier_league_seasons.csv) | 2,060 outfield profiles and 74 columns, with one row per player and league season. The table includes each player with positive FBref minutes. |
| [Field audit](PROJECT_FIELD_AUDIT.csv) | All 240 master fields, with provider, grain, recommendation, reason, export column and coverage by season. Coverage and observed zeros in this audit count positive-minute outfield **club rows**. The table above counts consolidated **profiles**. |
| [Master CSV](../data/master/player_seasons.csv) | All five leagues at player, club and league-season grain. This is where the alternate providers, game tables, goalkeeper measures and specialist fields are retained. |
| [Original Scout Room](../output/player_cards.html) | Preserved snapshot with scouting and game-roster context. |
| [Clean data guide](../data/clean/README.md) · [Data quality report](DATA_QUALITY.md) | Provider files, overall coverage and cross-source checks. See the [accuracy audit](DATA_AUDIT.md) for corrections and outstanding source differences. |

Barcelona and World Cup event files cover specific teams or competitions.
Use them for demonstrations and event-format inspection. The possession-adjusted
master is available for a sensitivity comparison. Use the raw counts and
provider minutes as the main reference so the comparison has a clear baseline.

## Aggregation and units

The working extract sums FBref club counts within each league season. It
takes each Understat or SofaScore league total once. Conflicting repeated
values are blanked field by field. Conflicting provider minutes or SofaScore
player IDs invalidate that provider's profile. Cross-league transfers have
one row per league season. The primary FBref group is the first listed group
from the club stint with the most minutes.

The cards display totals for count statistics and percentages for success
statistics. A season view combines a player's league-season rows for the selected
year. Overall combines their available seasons in this dataset. Where some league
seasons lack a statistic, the count in parentheses shows how many contributed.

Percentiles use count rates per 90 with the matched provider minutes.
Success percentages use the sum of successes divided by the sum of attempts,
so the overall percentage reflects volume rather than an average of yearly rates.
Ground-duel attempts use ground-duel wins plus total duels lost minus aerial
duels lost. This matched SofaScore's published ground-duel percentage within
0.1 percentage point on all 1,963 comparable, positive-attempt Premier League
club rows. Zero attempts produce a blank percentage. Observed zero counts
remain zero. Each season shows its EA roster attributes. Overall averages each
attribute across the available distinct EA editions and displays roster context
such as value and contract from the most recent available snapshot. The shared
EA FC 26 roster contributes once. Position labels and IDs stay in metadata,
and every record with the same `player_key` belongs in the same evaluation split.
Height and weight are available in centimetres and kilograms alongside the
original roster display strings.

Regenerate the project CSV, field audit and project cards together with
`python scripts/build_project_viewer.py` from the repository root.
