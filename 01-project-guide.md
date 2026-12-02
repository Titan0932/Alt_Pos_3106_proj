# Team 11 · Football position recommender

**Goal.** Given a player’s match statistics, rank up to five plausible positions, explain the suggestions, and measure how often the list includes another position the player actually played.

**Dates.** Work from November 30 to December 9, 2026. Rehearse by December 6 because the demo window opens December 7. The proposal lists an eight-minute demo, five minutes of questions, and a December 11 code and report deadline. Confirm your assigned demo slot at kickoff.

[Teammate A guide · Data and evaluation](02-teammate-a-data-and-evaluation.md) · [Teammate B guide · Models and recommendations](03-teammate-b-models-and-demo.md) · [Original proposal](3106_Project_proposal_team_11.pdf)

## Choose your column

| | Teammate A · Data and evaluation | Teammate B · Models and recommendations |
|---|---|---|
| **Pick this if you enjoy…** | Reconstructing what happened in a match, working with tables, and deciding what counts as a fair test. | Comparing algorithms, interpreting football statistics, and showing how a recommendation works. |
| **The coding you’ll do** | Join lineups and events, sum minutes and count actions by role, split players into groups, and write the scoring function. | Calculate and test the model statistics from A’s totals, build two simple comparison methods and a Random Forest, and turn their rankings into a player walkthrough. |
| **Typical judgment call** | A fullback switches to midfield at halftime. Which tackles belong to each role, and is there enough evidence to count midfield as an alternative? | A fullback’s passing resembles a midfielder’s. Does that role appear in the ranking, and which similarities and differences can you show the reader? |
| **What you’ll deliver** | Player and position totals, test groups, checked position records, and a results table. You’ll explain how the team knows whether a recommendation was a hit. | Model-ready profiles, three ranking methods, their saved predictions, and a runnable demo. You’ll explain what each method picked and what its scores mean. |

**Shared work.** Pick the research question and test rules together. Each person researches half the manual-test players and checks the other half. A combines the checked records for scoring. Both interpret the results, review code, write, and present. Use the individual guides for implementation detail.

## First hour together

1. **First 10 minutes.** Find any existing code, confirm the demo slot, pick columns, and agree where you’ll share code and outputs.
2. **Next 25 minutes.** A traces one player in one match. B drafts the names and units of the input columns. Make two sample rows with a player ID, position, minutes, and raw counts such as tackles, completed passes, and attempted passes. Mark any invented values.
3. **Last 25 minutes.** B gives A one example ranking. Work through a hit and a miss by hand. A can now write the scorer while B tests the calculations on the example rows.

## Ten-day timeline and handoffs

Read down your column for your work or across a row to see what your teammate needs. **By Dec 2,** all three methods should rank positions for the same real development player. Development players are the players available for training and tuning.

| Date and section | A · Data and evaluation | B · Models and recommendations |
|---|---|---|
| **Nov 30 · Set up** | Open one 2015/16 Premier League match in StatsBomb. Match the lineup to events by player ID, trace a substitution or position switch, and send B two rows of counts and minutes. | Define what the methods receive and return. Send A a sample with player ID, method, rank, suggested position, and score. |
| **Dec 1 · Prepare data and baselines** | Sum minutes and count distinct matches per player and role. Together reserve manual-test players across starting roles. Set aside 20% of the remaining players for general testing and give B the development IDs. | Send A a feature dictionary covering what to count, units, and missing values. Start with shots, key passes, tackles, interceptions, and carries. Implement and test the per-90 rates and completion percentages. Build one baseline that ranks common roles first and one that ranks roles by distance to their average statistics after scaling. Check both on a hand-worked example. |
| **Dec 2 · Connect data to models** | Give B season totals in two tables. Use one row per player and qualifying role, and one combined row per player. Include action counts, minutes, and pass attempts and completions. Check a role switch by hand and report player counts by role. | Use the same calculations on both tables to create model-ready profiles. Train the 300-tree Random Forest to predict the recorded role from statistics. Run it and both baselines on the same player. With A, agree how many training players a role needs before any method can recommend it. |
| **Dec 3 · Tune and verify** | Divide development players into five groups, keeping each player’s records together. Give B the groups and a scorer checked on a hit, a miss, and a player with no qualifying alternative. Cross-check B’s manual evidence against dated lineups and minutes. | Use A’s groups to train on four and score the fifth in turn. Fit scaling and role averages on training players only. Compare forest depth, minimum leaf size, and class weights. Choose settings by the combined hit rate. Cross-check A’s manual evidence. |
| **Dec 4 · Run the final comparison** | Give B the held-out players’ combined counts and minutes. Match B’s final rankings to known alternatives by player ID. Report hits and eligible players for each method, overall and by main role. Keep the general and manual samples separate. | Fix the settings, refit all three methods on all development players, and send A the two sets of rankings. Build a notebook or command-line tool showing a named player, their ranked roles, and statistics beside each role’s training average. |
| **Dec 5 · Interpret results** | Vary one agreed minutes threshold and report how eligibility and results change. If estimating uncertainty, resample whole players. Draft data, validation, and results. Send B a hit and a miss to inspect if both occurred. | Use the saved rankings to explain a hit, a miss, and a less obvious suggestion where available. Draft the methods and walkthrough. Together write the opening, connect it to prior work, and state what the comparison shows. |
| **Dec 6 · Rehearse** | Take three minutes for the question, an example profile, and how you scored it. Prepare to explain how you kept test players out of training. | Take four minutes for the methods and one player walkthrough. Save the player’s output as a backup. Share the last minute with A for the result and its main limitation, then practise questions. |
| **Dec 7 · Reproduce** | Follow B’s README to regenerate the example ranking and check the displayed statistics. | Follow A’s steps to rebuild the player counts and scores. Fix any missing steps together. Present on your assigned date. |
| **Dec 8 · Finish the report** | Check tables against saved results. Explain small samples, unsupported roles, and how a player’s prior experience affects interpretation. | Finish figures, feature definitions, and README commands, including the data version and settings. Review the conclusion together. |
| **Dec 9 · Package** | Check the report, citations, and required files against the course instructions. | Run the submission package from a clean checkout. Both sign off and leave December 10–11 for fixes and submission. |

## Rules to agree on before modelling

- **Positions and minutes.** Keep native outfield labels, including left and right. Use 450 minutes in a role for a training profile and 450 total outfield minutes for a recommendation player. A verified alternative needs 180 minutes in that role across at least three distinct matches. Use the most-played outfield role as the main position and document a tie rule.
- **Mixed-role appearances.** Assign actions to the role the player occupied at the time. If you cannot reliably match actions to roles, use clearly labelled single-position appearances for training and report the coverage loss.
- **Ranking.** Show the main position beside the list for context. Allow it to earn a place in the top five under the same rule as every other supported role. Use the displayed list for scoring.
- **Primary measure.** Among test players with at least one qualifying alternative, count how many have one in their top five. Count each player once. Show the numerator and denominator, and flag players whose only alternatives are unsupported.
- **Scope.** Keep the three-method comparison, player-separated tests, explanations, and reproducibility. If time gets tight, use a notebook for the demo and prioritize verified event statistics. Aim for about 20 well-defined statistics and record which physical fields are available. A full-season profile can show resemblance to a role the player already filled. Success after a future move remains an open question. Treat the top-40% ratings comparison and historical position-change test as optional extensions.

## Ready to submit

- [ ] Both teammates can rebuild the profiles, rankings, and comparison table using the README.
- [ ] The report names the data source, position rules, feature definitions, settings, and player counts.
- [ ] General and manual results each show all three methods on the same players and include counts by position.
- [ ] Each teammate can explain one recommendation and one limitation. The eight-minute demo runs from saved inputs.
- [ ] The code and report match the course submission requirements. One teammate submits and the other confirms receipt.
