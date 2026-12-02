# Teammate B · Models and recommendations

**Your job:** Convert A’s counts and minutes into model statistics, build three ways to rank positions, compare them fairly, and show what one recommendation means for a real player. You can start with two example rows on Day 1. You need A’s real development totals by Day 3 and their player folds and scorer by Day 4.

[Shared plan and deadlines](01-project-guide.md) · [Teammate A’s guide](02-teammate-a-data-and-evaluation.md)

## 1. Agree on inputs and outputs · November 30

Use Python, pandas, and scikit-learn as proposed. Ask A for sample column names and units. Set up one common path from player statistics to ranked positions.

| Item | Agreement with A |
|---|---|
| Handoff from A | Two tables of raw totals with minutes and action counts, including pass completions and attempts. One groups by player and role. The other combines roles for each eligible player. Apply the same calculations to both. |
| Training input | One row per player and qualifying role. The role is the target. Supply the model with an explicit list of statistic columns. Keep IDs, names, positions, and split labels out of that list. |
| Recommendation input | One combined row per player with the same statistic columns, units, and order. Retain the player ID for joining outputs. |
| Ranking output | One row per suggestion with player ID, method, rank, position, and method score. Output up to five distinct supported roles. Sort ties consistently, for example alphabetically. |
| Main role | Display it as context. It can earn a place in the ranking. All three methods use the same five slots and A scores exactly what the user sees. |

**Finish check:** Start checking your calculations with A’s two sample rows. Hand A one invented ranking to use while building the scorer. You should each be able to change your own code without changing the other person’s input format.

## 2. Calculate model statistics and build the baselines · December 1

**Depends on:** The column agreement. Use a tiny invented dataset until A has the real tables.

1. **Write a feature dictionary.** For each statistic, record its source event or field, inclusion rule, unit, and missing-value rule. Start with shots, key passes, interceptions, tackles, and carries per 90. Check each against actual events. Add features toward the proposed 20 as time and coverage allow. Tell A early which physical measurements are available.
2. **Implement and test the calculations.** Convert season counts to per-90 rates with `90 × count / minutes`. Calculate pass completion as `100 × completions / attempts`. Check that three tackles in 60 minutes gives 4.5 per 90 and eight completed passes from ten attempts gives 80%. Zero completions from ten attempts gives 0%. With zero attempts, record the percentage as missing.
3. **Build the frequency baseline.** Count qualifying training profiles per supported role and sort from most to least common. Every input player gets this order. This measures how far a team could get simply by suggesting common roles.
4. **Build the nearest-average baseline.** Standardize each statistic using the training mean and standard deviation. Average those standardized profiles within each role. Apply the same scaling to the input player, calculate Euclidean distance to each role average, and put the smallest distance first.
5. **Check with a small example.** Make one role common and another rare. Give the example player statistics identical to the rare role’s average. Frequency should put the common role first. Nearest average should put the rare role first with distance zero.

**Handoff:** Give A the dictionary so they know which raw fields to include in both tables. If a field is unavailable, agree to omit it or document a missing-value strategy. Fit any imputation on training rows only.

## 3. Train and tune the Random Forest · December 2–3

**Depends on:** A’s raw development tables for Day 3. Apply your tested calculations to create the position and combined profiles. For tuning on Day 4, use A’s saved folds and scorer. While waiting for the full season, exercise each method on the small example data.

1. Train a `RandomForestClassifier` with 300 trees and a fixed random seed. Pair each output score with its position using the fitted model’s class labels. Sort the highest score first.
2. Agree with A on the minimum number of distinct training players needed to support a role. In each fold, determine supported roles using that fold’s training data. Give all three methods the same candidate roles. If only four roles qualify, return four.
3. Try a small, recorded set of settings. For example, compare two tree depths, two minimum leaf sizes, and two class-weight options. This makes eight combinations. Use A’s same five folds for every combination.
4. Within each fold, fit preprocessing and all methods on the training players’ position profiles. Rank roles for the held-out development players using their combined profiles. Use A’s scorer to count players with a recovered alternative.
5. Choose settings using the pooled development hit rate. Agree on a tie rule in advance, such as choosing the shallower forest. Record settings, seed, supported roles, and development scores. If the data support fewer roles than five, tell A so the report shows how many candidates each ranking had.

**Finish check:** All three methods produce a ranking for the same real development player. Confirm that a held-out player’s rows contributed to neither preprocessing nor training. Research half the manual-test players and cross-check A’s half against dated lineups and minutes. Send your checked records to A for scoring before inspecting final recommendations.

## 4. Deliver rankings and build the walkthrough · December 4–6

**Depends on:** Locked settings, A’s test player IDs and combined totals, and the agreed ranking rule.

1. Refit the selected forest, both baselines, and preprocessing using all development players. Save the final feature list, supported role list, and settings. Apply your feature calculations to the held-out totals. Export rankings for the general and manual test players separately. A uses these exports to calculate the final results.
2. Build a notebook or command-line tool that takes a player ID, shows the main role, and prints ranked suggestions. Label each score with its meaning. The nearest-average method puts smaller distances first. The forest puts larger scores first.
3. Beside each suggested position, show two or three player statistics and the training average for that role in the original units. For example, “The player averages 2.3 interceptions per 90. The right-back training average is 2.1.” Use an example like this only after replacing the numbers with actual output. Label these as profile comparisons. They help the reader understand resemblance without claiming that a particular statistic caused a forest decision.
4. Use A’s scored results to choose a recovered role, a miss, and a less obvious suggestion where available. Show the full displayed ranking for each selected case. An unfamiliar role without verified playing history is an idea to discuss. Its suitability remains unknown.

**Finish check:** A can run the walkthrough by following the README. Save the demo player’s inputs and output so either of you can present if the live run fails.

## 5. Write, present, and reproduce · December 5–9

- **Methods section:** Describe the three ranking rules, the feature set, what you tuned, and how player-grouped folds determined the final settings. Give credit to the dataset. Report any omitted features and why.
- **Demo:** Agree on an eight-minute script. A takes three minutes for the question and an example profile. You take two minutes for the three methods and two for the player walkthrough. Share the final minute for the result and limitation. Rehearse by December 6.
- **Question period:** Practise answering “Why might the simple baseline win?” and “Does a high score mean the player would succeed after a move?” Use your comparison table and example player as evidence.
- **Reproducibility:** Record the data version, software dependencies, seed, settings, and commands in execution order. On December 7, use A’s instructions to rebuild the profile counts and recompute the final metric. Resolve discrepancies together before submission.

**Your final handoff:** Tested feature calculations, model-ready profiles, three runnable ranking methods, saved settings and predictions, an explained player example, the methods write-up, and a demo both teammates can run.
