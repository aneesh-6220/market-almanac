# From one forecast to a pooled result

1. Follow population.py from a SHA-256 verified Parquet file to an indexed monthly panel.
   The population is fixed using pre-evaluation history. The reporting pattern after that
   date changes the population that can actually be scored.
2. In models.py trace the array shifts and compare with the verifier's month dictionaries.
   If the target is February, an end-January forecast can use December retail prices.
   January is too recent under the assumed delay. For a November validation target use
   training labels through September only. Reusing the February fit to tune November leaks
   information. A two-step change also shares a month with its neighbor.
3. For a concrete row select ps_006bd3d16ac00318 in Mali, imported rice, February 2023.
   The archived September, November and December 2022 prices are 448, 475 and 478 XOF/kg.
   January is missing. Local three-month growth is log(478/448) = 0.0648175.
   The latest admissible CPI change is November's −0.01178465. The economic design vector
   is [1, log(478/475)/0.1, 0.648175, 0.5, √3/2, −0.1178465].
4. With y the clipped two-step changes and X the training design, differentiate
   ‖y−Xβ‖² + λ‖β‖². Setting −2Xᵀ(y−Xβ)+2λβ = 0 gives
   (XᵀX+λI)β = Xᵀy. A positive penalty lifts every eigenvalue by λ and shrinks
   poorly identified directions. Appending √λI to X and zeros to y gives the same
   objective with a different numerical solver. Here validation picks 100. There
   are 66 economic training pairs. Exponentiating the bounded fitted change and
   multiplying by 478 gives 479.51580757. Actual 475 yields absolute log error
   0.00946206. The history prediction is 479.69977038 on 67 pairs.
5. In statistics.py average this error with other scored months of its series. Average
   series in the same food and country, then foods in Mali, then countries. The
   resulting economic loss is 0.07027092. Using every row equally would grant the most
   reported markets the most influence. Neither measure weights by population.
6. Change the block length and study simulation.json. A method that rejects too often
   under zero effect may appear powerful. Size describes false positives, power describes
   detection at a specified alternative. A wide interval including zero leaves room
   for gains and losses. A lagged predictor can proxy a shared shock without causing
   the movement. A causal question needs separate identifying evidence.

## Independent practice

Implement the three missing functions in [practice.py](../../exercises/retail/practice.py)
without importing the analysis. Run it as a normal Python script. All three assertions must
pass. Next, rederive the first Mali row using the archived source without reading the
verifier. Require agreement within 1e-7. Perturb January and February prices and confirm
the February prediction is unchanged. Record evidence and explain any discrepancies.

For a substantive contribution, choose a real release-calendar question, collect and
hash multiple provider vintages, explain gaps between observation and publication dates,
propose a defensible lag rule, and test it against the existing assumptions on a development
cohort. Keep the existing benchmark frozen. For a future study, compare inference procedures
under explicit null and effect grids before choosing one, then seek independent review.
