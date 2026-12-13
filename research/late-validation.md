# Validate after fitting

Search correlation now ranks candidates without rejecting a low-scoring winner.
The default sequence is: search four angles, select the strongest candidate,
refine alignment, fit the blend, validate fitted opacity, then invert the blend.
The same sequence applies across NAI subsets.

Two scans rejected by the former 0.15 search threshold were fitted at their best
orientation, 45 degrees:

| Scan | Search correlation | Fitted opacity |
| --- | ---: | ---: |
| 43_1927.jpg | 0.146344 | 0.094240 |
| 57_1914.jpg | 0.125260 | 0.096148 |

The three earlier negative controls were also taken through refinement and blend
fitting at their strongest candidates. Their best candidates were at 135 degrees.
The opacity fit rejected them:

| Already-cleaned scan | Search correlation | Fitted opacity, rounded |
| --- | ---: | ---: |
| 41_1928.cleaned.png | 0.060623 | 0.001 |
| 79_1936.cleaned.png | 0.052217 | 0.001 |
| 51_1917.cleaned.png | 0.064676 | 0.003 |

The existing plausible-opacity interval, strictly between 0.02 and 0.35, remains
the default rejection criterion. This empirical check does not prove that every
plausible fit is a genuine watermark; visual comparison remains useful. Search
scores below 0.15 set a review flag but do not stop the pipeline.

An explicit `--min-correlation` remains available as an additional check after
fitting, with no default value. Manually supplying both opacity and color skips
blend fitting and its validation; reports identify that choice. PDF scans rejected
by fitted-opacity validation remain unchanged, as with other absent matches.

These changes supersede the default correlation cutoff documented in the earlier
orientation-confidence experiment. The filtering, registration, fractional mask,
and inverse compositing calculations are unchanged.
