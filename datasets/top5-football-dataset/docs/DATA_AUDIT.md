# Football dataset accuracy audit

The audit covers the four Big Five seasons from 2022/23 through 2025/26, the
published tables and player cards, and the Barcelona and World Cup companion
files. The [generated report](DATA_QUALITY.md) gives check totals and coverage.
The [exception log](DATA_AUDIT_EXCEPTIONS.csv) gives affected names, clubs,
seasons and values. The [field inventory](PROJECT_FIELD_AUDIT.csv) records
provenance, grain, coverage and intended use for each master column.

## Corrections carried through to the project files

- **Player identity.** The PSG midfielder Vítor Machado Ferreira and the
  Marseille/Genoa forward Vítor Manuel Carvalho Oliveira now have separate
  histories. Both are known as Vitinha and were born in 2000. Conversely,
  verified name variants such as Andy/Andrew Robertson and Jamie
  Gittens/Bynoe-Gittens now share a player key. The project CSV and cards carry
  that key. FBref's source birth year is retained as `born`, and the audited
  year used for linking appears as `identity_birth_year`. Official profiles
  confirm the corrections for Mika Mármol (2001), Juanma Herzog (2004), and Max
  Moerstedt (2006).
  [PSG](https://www.psg.fr/en/players/vitinha) ·
  [Genoa](https://genoacfc.it/2024/02/01/vitinha-ufficiale-il-colpo-di-mercato-del-genoa/) ·
  [Las Palmas](https://www.udlaspalmas.es/noticias/mika-marmol-nuevo-jugador-de-la-ud-las-palmas) ·
  [LaLiga](https://www.laliga.com/en-US/player/juan-herzog) ·
  [Bundesliga](https://www.bundesliga.com/en/bundesliga/news/who-is-max-moerstedt-hoffenheim-zlatan-ibrahimovic-europa-league-29103)
- **Source links.** Almería goalkeeper Fernando now resolves to Fernando
  Martínez, and José Luis García Vayá resolves to Pepelu. An unsafe SofaScore
  link from goalkeeper Álvaro Fernández to Peque Fernández was removed. Club
  stints use the same Understat or SofaScore league-season row for a player and
  the project cards count it once. Provider IDs and match methods in the master
  make the links traceable. Ambiguous matches are blank. Omitted source rows,
  unlinked rows, and true zeros have different meanings.
- **Rates and percentiles.** Understat rates use Understat minutes, SofaScore
  rates use SofaScore minutes, and FBref rates use exact FBref minutes. Overall
  success percentages pool successes and attempts where both are present.
  Percentiles use players in the same primary FBref group with at least 450
  FBref minutes in that view. Missing metrics do not enter the peer counts.
- **EA game data.** EA FC 26 matches require agreement on birth year.
  Goalkeeper face ratings are no longer shown under outfield pace, shooting
  or similar names. The goalkeeper fields remain available under their own
  names. Loan expiry is retained separately from permanent contract years.
  Numeric height in centimetres and weight in kilograms are available alongside
  the source text. Both recent seasons share one EA FC 26 roster, which counts
  once in Overall. EA attributes, economics and `fifa_best_position` describe
  the game roster. This dataset has no observed minutes by specific role.
- **Event data.** The clean shot tables orient attacks toward `x=100` and
  distinguish the scorer's team from the team credited with the goal.
  `is_shootout` marks 40 World Cup shootout attempts, and `credited_goal_team`
  is blank for these attempts. The World Cup table uses the local fixture date
  and round and retains SofaScore's date separately. Excluding 22 alternate
  records for Austria–Jordan removes double-counted goals and shots. Raw
  event feeds remain available for reference.
  [FIFA Austria–Jordan match recap](https://www.fifa.com/pt/articles/austria-jordania-melhores-momentos-resumo-grupo-j)

## Tests against source records and match results

- Replayed the historical imports using the saved archives. The two historical
  seasons matched 5,741 rows in each of the four FBref player tables, 194 FBref
  team rows, 5,583 Understat player rows, and 5,584 SofaScore player rows. The
  historical game export matched 36,731 roster rows across FIFA 23 and EA FC 24.
  The [import instructions](../README.md#add-seasons-or-rebuild) identify the
  archived releases and the inputs used.
- Compared 7,082 matches across all 20 Big Five league-seasons against the
  Football-Data results archive. All 3,504 regular-season fixtures in the
  repository's two recent fixture lists matched both the result and date. For
  the two older seasons, which have no saved fixture lists in this repository,
  the external results were compared with the team-season totals.
  [Football-Data results archive](https://www.football-data.co.uk/data.php)
- All 104 World Cup match scores reconcile with the saved shots after
  separating shootouts, duplicate records and own goals. All 102 Barcelona
  matches with shot data reconcile with the saved match logs. Barcelona shot
  coverage is La Liga and Champions League. The passing data consists of
  average player locations and touches, including six friendlies.
- Recalculated the final project's season and Overall totals, percentiles,
  peer counts, pooled percentages and edition-weighted attributes from the
  master. The original Scout Room HTML was preserved byte for byte. It is a
  legacy snapshot. The audited figures are in the
  [project cards](../output/project_player_cards.html) and
  [master CSV](../data/master/player_seasons.csv). The older ranking CSVs and
  rendered scout graphics in `output/` are historical model outputs.

## Known source discrepancies and coverage limits

- **Serie A 2023/24.** The saved FBref archive omits Atalanta 2–3 Fiorentina,
  played on June 2 after postponement. Both teams show 37 matches. The five
  missing goals account for the league total difference, and Lega Serie A's
  match report credits Andrea Belotti with two goals in that fixture.
  FBref season totals for players in the match are therefore incomplete. The
  saved Understat and SofaScore records include the additional goals for
  Belotti. Keep those measures tied to their own provider exposures.
  [Lega Serie A rescheduling notice](https://img.legaseriea.it/vimages/663e4928/238%20-%20recupero%20Atalanta-Fiorentina%20Serie%20A%20TIM%2023-24.pdf#page=1) ·
  [Lega Serie A score and scorers](https://img.legaseriea.it/vimages/66e1915b/2024-25_A_UNICO_UNI_4_ATAFIO.pdf#page=2)
- **Ligue 1.** In 2024/25 the saved Le Havre and Toulouse team tables each
  show one fewer goal than their summed player rows. In 2025/26 Nantes and
  Toulouse each show only 33 matches in the saved season totals. Their final
  fixture was abandoned and appears as 0–0 in the league match report.
  [Ligue 1 abandonment notice](https://ligue1.com/fr/articles/l1_article_5119-j34-nantes-toulouse-definitivement-arrete) ·
  [Ligue 1 fixture](https://ligue1.com/fr/feuille-de-match/l1_championship_match_73419/summary)
- **World Cup own goals.** The FBref player miscellaneous table lists 13 own
  goals. The events list 14. FIFA confirms that Qatar's equalizer against
  Switzerland was a Miro Muheim own goal. Use the credited goal in the clean
  event table for this fixture.
  [FIFA matchday recap](https://www.fifa.com/en/tournaments/mens/worldcup/canadamexicousa2026/articles/matchday-3-round-up-review-highlights)
- **Provider differences.** Linked league-season rows usually agree on goals
  but rarely have exactly the same minutes. Differences greater than 120 minutes
  or one goal are listed for review. That threshold controls reporting. Per
  provider, the values remain as published. Juan Cruz Armada has different saved
  SofaScore IDs in the historical and recent exports. The joins use the recorded
  ID for each season so the archive and live-era rows remain traceable.
- **Verification boundary.** The audit checks raw-to-clean transformations and
  derived arithmetic. Fixture references verify scores and dates. Individual
  event interpretations, modelled xG and xA, and proprietary player or tracking
  ratings still depend on their providers. The 2023/24 EA best-position
  supplement is sparse, and the saved tracking fields cover only 2025/26.
  Refer to the field inventory for missing observations.

## Reproduce the checks

Run from the repository root after rebuilding the derived files. A local run
checks all saved files. For the external fixture comparison, provide the
Football-Data season downloads named `2223-E0.csv` through `2526-F1.csv`.
The league codes are `E0` (England), `SP1` (Spain), `I1` (Italy), `D1`
(Germany), and `F1` (France). The download paths use the pattern
`https://www.football-data.co.uk/mmz4281/2223/E0.csv`.

```bash
python scripts/validate.py --match-results /path/to/results
```

The command writes the quality report and exception log. A failed integrity
check exits with a nonzero status. Review findings identify differences
between source records that survive a successful build.
