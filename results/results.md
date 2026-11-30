# FIRAS reproduction: BTC results

## 1. Correctness checks

| data | extent | query file | methods compared | XOR checksum | result |
|---|---|---|---|---|---|
| static | 0.01% | BTC_queries_0.01.txt | IT, HINT, FIRAS, AIT | 1668449 | all equal |
| static | 0.1% | BTC_queries_0.1.txt | IT, HINT, FIRAS, AIT | 3030823 | all equal |
| static | 1% | BTC_queries.txt | IT, HINT, FIRAS, AIT | 913226 | all equal |
| static | 1% | BTC_queries_1.txt | IT, HINT, FIRAS, AIT | 1158309 | all equal |
| static | 10% | BTC_queries_10.txt | IT, HINT, FIRAS, AIT | 629713 | all equal |
| dynamic | 1% | BTC_stream.txt | LIT, LIT-EDAIT, LIT-FIRAS | 2560302 | all equal |

Average result size k per query file (ours vs paper Fig. 7 / Fig. 10):

| data | extent | query file | k (ours) | k (paper) |
|---|---|---|---|---|
| static | 0.01% | BTC_queries_0.01.txt | 1,127 | 1,218 |
| static | 0.1% | BTC_queries_0.1.txt | 3,475 | 4,182 |
| static | 1% | BTC_queries.txt | 33,613 | 33,613 |
| static | 1% | BTC_queries_1.txt | 27,457 | 33,613 |
| static | 10% | BTC_queries_10.txt | 249,449 | 304,541 |
| dynamic | 1% | BTC_stream.txt | 54,013 | 54,013 |

## 2. Static index: build time and memory (Tables 3-4)

| method | build s (ours) | build s (paper) | x IT (ours) | x IT (paper) | memory MiB (ours) | memory MiB (paper) |
|---|---|---|---|---|---|---|
| IT | 0.498 | 0.31 | 1.00 | 1.00 | 51.8 | 52 |
| HINT | 0.542 | 0.33 | 1.09 | 1.06 | 111.6 | 112 |
| AIT | 2.919 | 2.06 | 5.86 | 6.65 | 254.5 | 255 |
| FIRAS | 0.694 | 0.44 | 1.39 | 1.42 | 71.2 | 71 |

## 3. Static range query: average time per query (us)

| method | 0.01% extent | 0.1% extent | 1% extent | 10% extent |
|---|---|---|---|---|
| IT | 4.4 | 11.3 | 90.6 | 676.0 |
| HINT | 4.9 | 7.7 | 51.3 | 319.1 |
| AIT | 4.7 | 9.8 | 40.8 | 376.8 |
| FIRAS | 5.6 | 7.9 | 45.8 | 319.2 |

## 3. Static IRS, s=100: average time per query (us)

| method | 0.01% extent | 0.1% extent | 1% extent | 10% extent |
|---|---|---|---|---|
| IT | 7.2 | 13.1 | 71.9 | 491.4 |
| HINT | 5.9 | 9.0 | 38.8 | 323.7 |
| AIT | 6.1 | 6.7 | 6.3 | 7.2 |
| FIRAS | 6.3 | 6.8 | 7.1 | 7.5 |

## 3c. Static IRS at 1% extent, varying sample size (us/query)

| method | s=10 | s=100 | s=1000 |
|---|---|---|---|
| IT | 69.7 | 71.9 | 98.0 |
| HINT | 38.9 | 38.8 | 47.5 |
| AIT | 2.6 | 6.3 | 36.1 |
| FIRAS | 4.2 | 7.1 | 27.3 |

## 4. Evolving data (Tables 5-6, Figs. 9-10), 1% extent, s=100

| method | update s (ours) | update s (paper) | memory MiB (ours) | memory MiB (paper) | range us/query | IRS us/query |
|---|---|---|---|---|---|---|
| LIT | 2.23 | 0.17 | 29.1 | 29 | 710.5 | 353.1 |
| LIT-EDAIT | 7.30 | 2.94 | 251.3 | 251 | 90.5 | 6.6 |
| LIT-FIRAS | 3.35 | 0.32 | 72.7 | 73 | 89.2 | 11.2 |

## 5. Do the paper's qualitative claims hold? (1% extent, s=100)

| claim | verdict | evidence |
|---|---|---|
| FIRAS range query faster than IT | holds | IT/FIRAS = 1.98x |
| FIRAS range query comparable to HINT (within 2x) | holds | FIRAS/HINT = 0.89x |
| FIRAS IRS comparable to AIT (within 2x), AIT slightly faster | holds | FIRAS/AIT = 1.13x |
| FIRAS IRS much faster than IT and HINT (>5x) | holds | IT/FIRAS = 10.1x, HINT/FIRAS = 5.5x |
| FIRAS IRS time is insensitive to result size k | holds | k grows 221x across extents, IRS time varies 1.18x (6.3-7.5 us) |
| AIT needs far more memory than FIRAS (>2x) | holds | AIT/FIRAS = 3.57x |
| FIRAS builds faster than AIT | holds | AIT/FIRAS = 4.21x |
| LIT-FIRAS update cost lower than LIT-EDAIT | holds | EDAIT/FIRAS = 2.18x (paper: 9.2x) |
| LIT has the lowest update cost | holds | LIT = 2.23 s, LIT-FIRAS = 3.35 s |
| LIT-FIRAS uses much less memory than LIT-EDAIT (<0.5x) | holds | FIRAS/EDAIT = 0.29x |
| LIT-FIRAS range query faster than LIT | holds | LIT/LIT-FIRAS = 8.0x |
| LIT-FIRAS IRS faster than LIT | holds | LIT/LIT-FIRAS = 31.6x |

Notes: the update-time rows include the live-index insert/remove cost, which is identical for all three methods (about 1.4 s here); only the closed-interval structure differs.
Query-time tables use the log passed last on the command line when the same configuration appears in several logs.
Notes: times are per query, averaged over runs (total querying time / number of queries). Memory is the index size reported by each executable, converted to MiB (this is the unit that matches the paper's tables).
