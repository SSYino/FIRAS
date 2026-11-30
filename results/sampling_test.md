# FIRAS sampling uniformity test (chi-square)

For each query, the sampler is called repeatedly and the hit count of every result interval is compared with the expected count (draws / k). chi2/df should be about 1, and the per-query p-values should be uniformly distributed on (0,1) (KS test across queries).

| mode | queries | k range | logs exact | mean chi2/df | min p | KS p-value | verdict | alloc var ratio (want ~1) | alloc max z (median, want <4) | identical consecutive calls | duplicate ids |
|---|---|---|---|---|---|---|---|---|---|---|---|
| correct | 10 | 551-9604 | 10/10 | 0.985 | 0.33 | 0.193 | consistent with uniform | 0.992 | 1.8 | 0/6258 | 0 |
| stdalias | 10 | 551-9604 | 10/10 | 0.990 | 0.17 | 0.188 | consistent with uniform | 0.986 | 2.0 | 0/6258 | 0 |
| reseed | 10 | 551-9604 | 10/10 | 542.552 | 0 | 5.55e-10 | NOT uniform | 1.013 | 1.9 | 2/6258 | 0 |
| biased | 10 | 551-9604 | 10/10 | 759.193 | 0 | 5.55e-10 | NOT uniform | 1.844 | 847.1 | 0/6258 | 0 |

- **correct**: FIRAS sampling step, seeded once (clean test of the algorithm)
- **stdalias**: like correct, but candidate lists chosen with std::discrete_distribution instead of the repo's alias class
- **reseed**: same as correct, but srand(time(NULL)) before every call, as in the benchmark executables
- **biased**: deliberately wrong sampler (lists picked uniformly) - must FAIL

'logs exact' = the candidate logs enumerate exactly the brute-force result set, with no misses and no duplicates.
'alloc' diagnostics look only at how many of the s samples go to each candidate list: the variance of those counts across calls relative to the binomial variance (about 0 means every call allocates identically), and the largest deviation of the mean count from its expectation in standard errors.
