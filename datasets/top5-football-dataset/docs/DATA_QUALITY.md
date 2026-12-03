# Data quality audit

Master table: **11,434 player-club-season rows and 240 columns**.
See the [audit notes](DATA_AUDIT.md) for corrections, sources and limitations, and the [exception log](DATA_AUDIT_EXCEPTIONS.csv) for individual discrepancies.

## Source provenance and derived league rates

- **Pass** FBref raw to clean field preservation. 44 league and World Cup source tables, 110,202 table rows.
- **Pass** Understat raw to clean field preservation. 19 fields checked across 11,132 rows.
- **Pass** Big Five source stints carried through unchanged. 11,434 source stints.
- **Pass** League and season coverage. 20 league-seasons.
- **Pass** FBref master basics copied from source. 13 fields checked across 11,434 rows.
- **Pass** FBref master shooting copied from source. 4 fields checked across 11,434 rows.
- **Pass** Numeric integrity and percent units. 215 numeric columns and 10 percentage fields.
- **Pass** Shooting and appearance relationships. non-penalty xG at most xG, shots on target at most shots, penalty goals at most goals, starts at most appearances.
- **Pass** Understat linked fields copied by provider ID. 9 fields checked across 10,777 rows.
- **Pass** Understat ID uniqueness. 4,733 IDs; 0 shared in one league-season, 0 shared across identities, 0 conflicting transfer groups.
- **Pass** Understat blanks preserve missing source rows. 657 unlinked club rows.
- **Review** Understat independently reported minutes and goals. 10,445/10,487 goals exact; 980/10,487 minutes exact; 14 differ by more than 120 minutes or one goal.
- **Pass** SofaScore linked fields copied by provider ID. 114 fields checked across 10,798 rows.
- **Pass** SofaScore ID uniqueness. 4,789 IDs; 0 shared in one league-season, 0 shared across identities, 0 conflicting transfer groups.
- **Pass** SofaScore blanks preserve missing source rows. 636 unlinked club rows.
- **Review** SofaScore independently reported minutes and goals. 10,488/10,501 goals exact; 1,227/10,501 minutes exact; 2 differ by more than 120 minutes or one goal.
- **Pass** Game roster fields copied by edition and player ID. 60 fields checked across 8,959 rows.
- **Pass** Outfield combined game headers copied with their proper names. 6 fields checked across 8,252 rows.
- **Pass** Game roster identity and combined goalkeeper headers. 6,609 comparable birth years, 0 mismatches; goalkeeper face fields withheld.
- **Pass** Per-90 denominators and league transfer exposure. 14 per-90 columns independently recalculated from provider minutes.
- **Pass** SofaScore ground duel denominator. 10,352 percentages within 0.01 percentage point.
- **Pass** SofaScore aerial duel denominator. 10,045 percentages within 0.01 percentage point.

## Counts and coverage by season

| Season | Club rows | Understat | SofaScore | EA roster | EA best position | Tracking speed |
|---|---:|---:|---:|---:|---:|---:|
| 2022/23 | 2,889 | 2,734 | 2,770 | 2,350 | 2,350 | 0 |
| 2023/24 | 2,852 | 2,684 | 2,729 | 2,395 | 83 | 0 |
| 2024/25 | 2,854 | 2,689 | 2,666 | 1,753 | 1,753 | 0 |
| 2025/26 | 2,839 | 2,670 | 2,633 | 2,461 | 2,461 | 2,555 |

## Team and fixture reconciliation

- **Pass** Saved Big Five fixture keys and score format. 3,504 regular-season fixtures in the two saved seasons.
- **Pass** FBref player and team coverage. 386 team-seasons.
- **Review** FBref player and team goals reconciliation. 384/386 exact.
- **Pass** FBref player and team assists reconciliation. 386/386 exact.
- **Pass** FBref player and team starts reconciliation. 386/386 exact.
- **Pass** Independent archive fixture keys. 7,082 Football-Data fixtures from 5 leagues.
- **Pass** Recent fixture pairs matched to Football-Data. 3,504/3,504 match fixtures paired.
- **Pass** Recent scorelines matched to Football-Data. 3,504/3,504 identical.
- **Pass** Recent match dates matched to Football-Data. 3,504/3,504 identical.
- **Pass** Independent team-season names matched. 386/386 matched.
- **Review** FBref team match counts vs independent fixtures. 382/386 exact.
- **Review** League goals after adding recorded own goals. 18/20 league-seasons reconcile.

## Barcelona and World Cup companion data

- **Pass** World Cup event rows and coordinate/score ranges. 2,629 shots, 22 alternate Austria–Jordan event records excluded; 14 missing xG and 22 missing xG on target.
- **Pass** World Cup shot fixtures and tournament rounds. 104/104 fixtures, including 72 group matches.
- **Pass** World Cup shootout and own-goal semantics. 40 shootout attempts and 14 own goals.
- **Pass** World Cup event goals vs saved fixture scores. 104/104 match scores reconciled, excluding shootouts.
36 World Cup fixtures had a one-day SofaScore date offset. Both dates are retained.
- **Review** World Cup own goals vs player season totals. 14 in the shot events and 13 in the saved FBref player table.
- **Pass** Barcelona shots and attack direction. 2,726 shots, 7 missing xG.
- **Pass** Barcelona goals vs team match logs. 102 matches in La Liga and Champions League.
- **Pass** Barcelona passing-position node keys and ranges. 1,980 nodes in 123 fixtures, 6 friendlies.

## Published CSV, adjusted table and player cards

- **Pass** Possession-adjusted table values and source fields. 33 derived fields checked across 11,434 stints.
- **Pass** Premier League working CSV. 2,060 outfield league-season rows and 74 columns.
- **Pass** Project card season and Overall totals. 15,904 card scopes checked for 32 totals.
- **Pass** Project card percentile, peer and pooled percentage arithmetic. 18 metrics; 0 mismatches.
- **Pass** Overall EA attributes count each game edition once. 30 ratings verified across 5,071 player cards.
- **Pass** Same-name player regression. PSG and Marseille/Genoa Vitinha have different cards and totals.
- **Pass** Fresh nested JSON covers master player identities. 5,071 nested cards; original HTML is a preserved snapshot.
