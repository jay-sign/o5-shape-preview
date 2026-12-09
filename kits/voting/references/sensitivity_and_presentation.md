# Sensitivity & Presentation Framing (Common Ground Methodology)

When reporting or deepening a `voting_systems` study, include these methodological sensitivity axes and presentation safeguards:

1. **Sensitivity Axes to Stress-Test Before Concluding**
   - **Utility distance curvature:** Compare `linear` distance against `quadratic` (risk-averse extremes) and `bounded` (saturation past threshold).
   - **Tactical ballot share & bullet ballots:** Compare `0%` honest, `25%` tactical, `50%` polarized tactical, and `100%` stress. Under elevated bullet-voting / truncation fractions (~25% bullet ballots), rating methods (`Score`, `STAR`) can lose their lead to pairwise Condorcet (`Schulze`) — always re-run sensitivity if strategic behavior is disputed.
   - **Worst-off tail (bottom decile) vs mean satisfaction:** Pair mean Voter Satisfaction Efficiency (VSE) with bottom-decile utility; `Approval` often maximizes worst-off voter safety even when `Score` or `STAR` leads mean satisfaction.
   - **Candidate count & cloning:** Sweep `candidates` across small fields (3), medium fields (5), and crowded multi-wing fields (7–9) to expose vote-splitting in Plurality / Runoff / IRV.

2. **Reporting Discipline**
   - Show the **example election** alongside the **multi-election confirmation summary** (`min_elections >= 300`, paired seeds) so a single tie or outlier does not pass for the population mean.
   - When top systems overlap within 95% confidence intervals (`check_voting` `tie_for_first`), report them as **tied**, not strictly ranked.
   - Explicitly frame findings as conditional on synthetic spatial preferences and honest/tactical ballot models rather than universal empirical forecasts.
