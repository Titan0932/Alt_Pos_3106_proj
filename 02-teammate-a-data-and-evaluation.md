# Teammate A · Data and evaluation

**Your job:** Assign actions and minutes to roles and total them for each player, then measure how often the rankings recover a known alternative. B needs your sample rows on Day 1, season counts and minutes by Day 3, and the folds and scorer by Day 4. You need B’s feature definitions on Day 2 and their final rankings on Day 5.

[Shared plan and deadlines](01-project-guide.md) · [Teammate B’s guide](03-teammate-b-models-and-demo.md)

## 1. Trace one match · November 30

1. Open the match list for competition 2, season 27. Pick a match and use its match ID to find its lineup and events. Record the source version so both teammates use the same data. [StatsBomb open data](https://github.com/hudl/open-data)
2. Find a player who was substituted or changed role. Write down the periods, start and end times, and positions. Check how the source handles halftime, stoppage time, and open-ended intervals.
3. Follow one action back to the player’s position at that moment. Compare the result with the position on the event where available. Use player IDs for joins because names can vary.
4. Give B two example rows with a player ID, position, minutes, and raw counts such as tackles, pass attempts, and completed passes. B uses these to calculate and test the model statistics. Keep IDs, labels, and split assignments as metadata.

**Finish check:** You and B can explain where each value in one example row came from. If full-season processing takes longer, B can still develop against these columns.

## 2. Count minutes and reserve players · December 1

**Depends on:** A reliable way to count a player’s minutes in a named role. You can do this before the feature table is complete.

1. Build a table with one row per player, match, and outfield position. Sum repeated spells in the same role within a match. Preserve match ID and date.
2. Sum by player and role. Record minutes and distinct matches. Define the main role as the one with the most minutes. Agree on a deterministic tie rule, such as alphabetical role name.
3. Select players with at least 450 total outfield minutes for recommendation. Flag each different role with at least 180 minutes across three distinct matches as a qualifying alternative.
4. Together, reserve a small manual sample across several main roles before fitting any model. Aim for six if enough players qualify. Save your selection rule and IDs. Randomly hold out 20% of the remaining eligible players for the general test. Save the seed and assignments.
5. Divide the manual players equally. For each alternative, both teammates check dated lineup evidence, the specific role, and minutes. Record player, match, date, role, minutes, source, and both reviewers’ checks. Combine both teammates’ checked records into the answer table for scoring. Mark uncertain cases explicitly and report their count.

**Handoff:** Give B the development player IDs. Keep the final test outcomes aside until settings are fixed. Verify that every player belongs to exactly one split and that manual players have zero rows in development.

## 3. Prepare the totals for B · December 2

**Depends on:** B’s feature definitions and your position-minute table. Use the same raw count and minute columns in both tables so B can apply one set of calculations.

| Table | One row represents | How to build it |
|---|---|---|
| Position totals | One player in one outfield role | Assign events to that role, aggregate across the season, and keep profiles with at least 450 minutes in the role. Use the role as the training label. |
| Combined totals | One eligible player | Aggregate the player’s eligible outfield actions and minutes across roles, including shorter spells. B converts this row into the recommendation input. Store main role and alternative labels outside the features. |

Send B the underlying totals, including both completed and attempted passes. Distinguish an observed zero from a missing measurement so B can calculate rates and percentages correctly.

**Example:** A player records two interceptions in 60 minutes at right-back and one in 30 minutes at right midfield. Give B those two role totals and the combined total of three interceptions in 90 minutes. When role assignment is ambiguous, the proposal allows clearly labelled single-position appearances for training. Exclude ambiguous appearances under that fallback, use matching minute denominators, and report the coverage loss.

**Finish check:** Hand-check a substitution and a switch. Confirm that spells never overlap for a player and that position totals reconcile with the eligible event and minute totals. Give B the real development tables and counts of distinct training players per role.

## 4. Build the scorer and folds · December 3

**Depends on:** Saved player assignments and the shared ranking format. Start testing the scorer with invented rankings before B’s model is ready.

- Divide development players into five folds. Keep every record for a player together. Supply B with a player-to-fold table. For each fold, fit on position profiles from the other four folds and score combined profiles from the held-out fold.
- Compare each player’s five displayed suggestions with that player’s qualifying alternatives. Count one hit if there is any overlap. A correct main role alone earns zero. Keep players whose only alternatives are unsupported in the eligible denominator and flag them separately.
- Test by hand. Suppose a player’s main role is right-back and their only qualifying alternative is right midfield. A list containing both earns one hit. A list containing only right-back among those two earns zero. Someone with no qualifying alternative is counted separately.
- Give B a scorer that returns hits and eligible players. Pool these counts across all held-out development folds to compare settings. If a fold has zero eligible players, it contributes zero to both counts.

**Finish check:** You and B get the same answer for all three examples. If the whole development set has zero eligible alternatives, record that limitation and agree on a secondary tuning measure, such as held-out main-position accuracy, before evaluating either test set.

## 5. Evaluate and write · December 4–9

1. **Dec 4:** Send B the test players’ combined counts and minutes. Once B returns the locked rankings, check the player IDs. Join them to your answer table by player ID. Confirm every method returned a list for every expected player. Score the general test and manually checked sample separately. In the manual sample use the cross-checked evidence.
2. **Dec 4:** For each method report hits, eligible players, and hit percentage, overall and by main position. Show excluded or unresolved cases and the count with only unsupported alternatives. Use “no eligible players” when the denominator is zero.
3. **Dec 5:** Recalculate eligibility under one predeclared change, such as 270 alternative-role minutes with the three-match minimum unchanged. Keep the original 180-minute analysis as the headline. If estimating uncertainty, resample whole players and keep the three methods paired on each draw.
4. **Dec 5–6:** Write the data and validation sections. Give B one recovered alternative and one miss to inspect, or state which type you didn’t observe. Prepare a slide that traces a player from raw events to one scored recommendation.
5. **Dec 7–9:** Follow B’s README from a clean checkout and reproduce the rankings. Check every number in the report against the saved table. Document small samples and how mixed-role experience limits the conclusions.

**Your final handoff:** Saved player assignments and folds, raw count and minute tables, manual evidence, scoring code, and a results table your teammate can reproduce.
