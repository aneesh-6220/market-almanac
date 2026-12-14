# Loss-difference stress test v2

AI-assisted prospective simulation plan written before this comparison. This is a local design record, without an external timestamp. The poor historical simulation is known. No empirical contrast enters procedure selection. All tests are two-sided marginal tests of a zero population mean at 5%. Only simulations produce rejection rates.

Use 4,000 independent panel replications per scenario (NumPy seed 12142026), one commodity and one loss differential per country and month. Weight observed months equally within country and countries equally, as in the original single-series special case. Apply inference to the resulting monthly contributions, scaled so their time average equals that estimator. Compare the historical six-month circular block procedure (999 common draws, seed 901, plus-one correction) with a Student t interval over monthly contributions and a t interval over three adjacent equal-length group means (2 degrees of freedom). Invert the marginal tests for 95% coverage. For circular blocks use a symmetric absolute-deviation critical value corresponding to the corrected rejection rule. The archived percentile interval differs. Do not change the archived work.

Default 17 countries, 42 months, independent standard Gaussian innovations. Change one component per scenario, except in the combined stress case.

- Shared shock of weight 0.7 per month.
- Within-country AR(1) with coefficient 0.6, discard 25 warm-up months.
- Country intercept of SD 0.5 held fixed across months, random across replications.
- Student t innovations with 3 degrees of freedom.
- Three countries.
- Eighteen months.
- Two-month moving average for overlapping horizons.
- Independently miss 30% of observations.
- Remove positive values with probability 0.5 to test outcome-dependent reporting bias.
- Combine shared shocks, AR(1), overlap and heavy tails. Also run this combination without AR persistence for comparison with the historical exercise.

Apply missingness to the unshifted disturbance and keep at least the first month per country. Add a constant effect of 0.5 complete-panel monthly cross-country mean standard deviations to available observations for power, using theoretical stationary moments. Record Monte Carlo standard errors, rejection rates, null and shifted coverage, power and elapsed time. Reject general adoption unless null size lies within 3–7%, both coverages within 93–97% in every scenario and power reaches 50% under independent Gaussian sampling. The margin allows for simulation noise, not a confidence guarantee. Do not promote a method even on passing without defensible dependence and reporting assumptions in real data.
