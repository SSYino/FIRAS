// Statistical test of FIRAS interval range sampling (interval-tree variant).
//
// For a set of queries it
//   1. builds the candidate logs exactly like main_it_firas.cpp (array A + stabbing query on the IT),
//   2. checks that the logs enumerate EXACTLY the intervals overlapping the query
//      (compared with a brute-force scan; no misses, no duplicates),
//   3. draws many samples with the same sampling step as main_it_firas.cpp and
//      runs a chi-square goodness-of-fit test against "every result is picked with probability 1/k".
//
// Modes (-m):
//   correct : srand() once at start. This is the clean test of the algorithm.
//   reseed  : srand(time(NULL)) before every sampling call, exactly as the shipped benchmark executables do.
//   stdalias: like correct, but the choice among candidate lists uses std::discrete_distribution
//             instead of the repo's alias class. If this passes while "correct" fails, the repo's
//             alias class (or how it is seeded) is the cause.
//   biased  : a deliberately WRONG sampler (candidate lists picked uniformly instead of proportionally to
//             their size). Should FAIL; it shows the test has power.
//
// Build (from the repository root, after `make`):
//   g++ -O3 -mavx -std=c++14 -w utils/utils.cpp containers/relation.cpp indices/intervaltree.cpp main_sampling_test.cpp -o test_sampling.exec
// Run:
//   ./test_sampling.exec -m correct -q 30 data/Static/BTC.txt data/Static/BTC_queries_0.1.txt
// Then:  python3 analyze_sampling.py sampling.log
#include <getopt.h>
#include "def_global.h"
#include "./containers/relation.h"
#include "./indices/intervaltree.h"
#include "./utils/weighted_sampling.hpp"
#include <random>
#include <numeric>
#include <ctime>

typedef IntervalTree::IT_CandidateLog Log;
enum Mode { CORRECT, RESEED, BIASED, STDALIAS };

static const char *modeName(Mode m)
{
    return m == CORRECT ? "correct" : (m == RESEED ? "reseed" : (m == BIASED ? "biased" : "stdalias"));
}

static void usage()
{
    cerr << "USAGE" << endl;
    cerr << "       ./test_sampling.exec [OPTION]... DATA QUERIES" << endl << endl;
    cerr << "       -m mode   correct (default) | reseed | stdalias | biased" << endl;
    cerr << "       -q n      number of queries to test (default 30)" << endl;
    cerr << "       -n mult   draws per query = mult * k (default 20, i.e. 20 expected hits per result)" << endl;
    cerr << "       -s size   samples per sampling call (default 100)" << endl;
    cerr << "       -k kmin   only test queries with at least kmin results (default 200)" << endl;
    cerr << "       -K kmax   only test queries with at most kmax results (default 20000)" << endl;
    cerr << "       -S seed   seed for query selection and the sampler (default 12345)" << endl;
}


static void collectIds(const Log &l, const vector<RecordId> &A_ids, vector<RecordId> &out)
{
    for (int i = l.left_idx; i < l.right_idx; ++i)
    {
        if (l.type == IT_FIRAS_LOG)
            out.push_back(A_ids[i]);
        else if (l.type == IT_RECORDS_BY_START)
            out.push_back(l.node->recordsByStart[i].id);
        else if (l.type == IT_RECORDS_BY_END)
            out.push_back(l.node->recordsByEnd[i].id);
    }
}


// The sampling step of main_it_firas.cpp ("Step 2: do sampling"), returning the sampled ids.
static void sampleOnce(const vector<Log> &cands, unsigned s, Mode mode,
                       const vector<RecordId> &A_ids, vector<RecordId> &samples,
                       vector<unsigned int> &counts, mt19937 &allocRng)
{
    if (mode == RESEED)
        srand(time(NULL));      // what the benchmark executables do before every sampling step

    counts.assign(cands.size(), 0);
    if (mode == BIASED)
    {
        for (unsigned i = 0; i < s; ++i)
            counts[rand() % cands.size()]++;
    }
    else if (mode == STDALIAS)
    {
        vector<double> w;
        for (const auto &log : cands)
            w.push_back(log.right_idx - log.left_idx);
        discrete_distribution<int> dd(w.begin(), w.end());
        for (unsigned i = 0; i < s; ++i)
            counts[dd(allocRng)]++;
    }
    else
    {
        vector<unsigned int> arr;
        for (const auto &log : cands)
            arr.push_back(log.right_idx - log.left_idx);
        alias a(arr);
        for (unsigned i = 0; i < s; ++i)
            counts[a.get_indx()]++;
    }

    samples.clear();
    for (size_t i = 0; i < cands.size(); ++i)
    {
        if (counts[i] == 0)
            continue;
        const Log &log = cands[i];
        for (unsigned j = 0; j < counts[i]; ++j)
        {
            int rnd = log.left_idx + (rand() % (log.right_idx - log.left_idx));
            if (log.type == IT_FIRAS_LOG)
                samples.push_back(A_ids[rnd]);
            else if (log.type == IT_RECORDS_BY_START)
                samples.push_back(log.node->recordsByStart[rnd].id);
            else if (log.type == IT_RECORDS_BY_END)
                samples.push_back(log.node->recordsByEnd[rnd].id);
        }
    }
}


int main(int argc, char **argv)
{
    Mode mode = CORRECT;
    unsigned numQueries = 30, mult = 20, sPerCall = 100, seed = 12345;
    size_t kmin = 200, kmax = 20000;
    char c;

    while ((c = getopt(argc, argv, "m:q:n:s:k:K:S:")) != -1)
    {
        switch (c)
        {
            case 'm':
                if (string(optarg) == "correct")      mode = CORRECT;
                else if (string(optarg) == "reseed")  mode = RESEED;
                else if (string(optarg) == "biased")  mode = BIASED;
                else if (string(optarg) == "stdalias") mode = STDALIAS;
                else { usage(); return 1; }
                break;
            case 'q': numQueries = atoi(optarg); break;
            case 'n': mult = atoi(optarg); break;
            case 's': sPerCall = atoi(optarg); break;
            case 'k': kmin = atol(optarg); break;
            case 'K': kmax = atol(optarg); break;
            case 'S': seed = atoi(optarg); break;
            default: usage(); return 1;
        }
    }
    if (argc - optind != 2 || sPerCall == 0)
    {
        usage();
        return 1;
    }
    const char *dataFile = argv[optind];
    const char *queryFile = argv[optind + 1];

    // ---- Load data, build FIRAS exactly like main_it_firas.cpp
    Relation R;
    R.load(dataFile);
    R.sortByStart();
    vector<Timestamp> A_ts;
    vector<RecordId> A_ids;
    A_ts.reserve(R.size());
    A_ids.reserve(R.size());
    for (const auto &rec : R)
    {
        A_ts.push_back(rec.end);
        A_ids.push_back(rec.id);
    }
    vector<size_t> perm(R.size());
    iota(perm.begin(), perm.end(), 0);
    sort(perm.begin(), perm.end(), [&](size_t i, size_t j) { return A_ts[i] < A_ts[j]; });
    vector<Timestamp> sTs(R.size());
    vector<RecordId> sIds(R.size());
    for (size_t i = 0; i < R.size(); ++i)
    {
        sTs[i] = A_ts[perm[i]];
        sIds[i] = A_ids[perm[i]];
    }
    A_ts = move(sTs);
    A_ids = move(sIds);

    R.sortByStart();
    IntervalTree *idx = new IntervalTree(R);
    idx->getStats();

    // ---- Load queries
    vector<pair<Timestamp, Timestamp>> Q;
    {
        ifstream fQ(queryFile);
        if (!fQ)
        {
            cerr << "Error - cannot open query file " << queryFile << endl;
            return 1;
        }
        Timestamp a, b;
        while (fQ >> a >> b)
            Q.emplace_back(a, b);
    }

    cout << "Sampling uniformity test" << endl;
    cout << "========================" << endl;
    cout << "  Mode                      : " << modeName(mode) << endl;
    cout << "  Data file                 : " << dataFile << endl;
    cout << "  Query file                : " << queryFile << endl;
    cout << "  Num of intervals          : " << R.size() << endl;
    cout << "  Queries available         : " << Q.size() << endl;
    cout << "  Result size range tested  : [" << kmin << ", " << kmax << "]" << endl;
    cout << "  Draws per result (E)      : " << mult << endl;
    cout << "  Samples per call          : " << sPerCall << endl;
    cout << "  Seed                      : " << seed << endl;

    srand(seed);
    mt19937 rng(seed);
    mt19937 allocRng(seed + 1);
    vector<size_t> order(Q.size());
    iota(order.begin(), order.end(), 0);
    shuffle(order.begin(), order.end(), rng);

    unsigned done = 0, skipped = 0, notExact = 0;
    for (size_t oi = 0; oi < order.size() && done < numQueries; ++oi)
    {
        const size_t qi = order[oi];
        const Timestamp qs = Q[qi].first, qe = Q[qi].second;

        // Step 1: candidate logs (as in main_it_firas.cpp)
        vector<Log> cands;
        auto low = lower_bound(A_ts.begin(), A_ts.end(), qs);
        auto high = lower_bound(low, A_ts.end(), qe);
        if (high > low)
            cands.push_back(Log(nullptr, IT_FIRAS_LOG, low - A_ts.begin(), high - A_ts.begin()));
        idx->execute_Stabbing(RangeQuery(qi, qe, qe), cands);

        size_t k = 0;
        for (const auto &l : cands)
            k += l.right_idx - l.left_idx;
        if (k < kmin || k > kmax)
        {
            skipped++;
            continue;
        }

        // Exactness: logs vs brute force (closed overlap: start <= qe and end >= qs)
        vector<RecordId> got, truth;
        for (const auto &l : cands)
            collectIds(l, A_ids, got);
        for (const auto &r : R)
            if (r.start <= qe && r.end >= qs)
                truth.push_back(r.id);
        sort(got.begin(), got.end());
        sort(truth.begin(), truth.end());
        size_t dups = 0;
        for (size_t i = 1; i < got.size(); ++i)
            if (got[i] == got[i - 1])
                dups++;
        vector<RecordId> diff;
        set_difference(truth.begin(), truth.end(), got.begin(), got.end(), back_inserter(diff));
        const size_t missing = diff.size();
        diff.clear();
        set_difference(got.begin(), got.end(), truth.begin(), truth.end(), back_inserter(diff));
        const size_t extra = diff.size();
        const bool exact = (got == truth);
        if (!exact)
            notExact++;

        // Step 2: draw samples, count hits per result
        const unsigned long long target = (unsigned long long)mult * truth.size();
        const unsigned calls = (target + sPerCall - 1) / sPerCall;
        const unsigned long long N = (unsigned long long)calls * sPerCall;
        vector<unsigned long long> hits(truth.size(), 0);
        unsigned long long outside = 0;
        vector<RecordId> samples, prev;
        vector<unsigned int> counts;
        vector<double> cSum(cands.size(), 0), cSumSq(cands.size(), 0);
        unsigned identical = 0;
        for (unsigned call = 0; call < calls; ++call)
        {
            sampleOnce(cands, sPerCall, mode, A_ids, samples, counts, allocRng);
            for (size_t i = 0; i < counts.size(); ++i)
            {
                cSum[i] += counts[i];
                cSumSq[i] += (double)counts[i] * counts[i];
            }
            for (RecordId id : samples)
            {
                auto it = lower_bound(truth.begin(), truth.end(), id);
                if (it == truth.end() || *it != id)
                    outside++;
                else
                    hits[it - truth.begin()]++;
            }
            if (call > 0 && samples == prev)
                identical++;
            prev = samples;
        }

        // Diagnostics for the choice among candidate lists (sizes n_i, p_i = n_i / k):
        //   alloc_max_z     : largest |mean count - s*p_i| in standard errors (should be < ~4)
        //   alloc_var_ratio : observed / binomial variance of the counts across calls
        //                     (about 1 for a proper sampler, about 0 if every call allocates identically)
        double maxZ = 0, varObs = 0, varExp = 0;
        for (size_t i = 0; i < cands.size(); ++i)
        {
            const double p = (double)(cands[i].right_idx - cands[i].left_idx) / k;
            const double mean = cSum[i] / calls;
            const double vObs = cSumSq[i] / calls - mean * mean;
            const double vExp = sPerCall * p * (1 - p);
            varObs += vObs;
            varExp += vExp;
            if (vExp > 0)
                maxZ = max(maxZ, fabs(mean - sPerCall * p) / sqrt(vExp / calls));
        }
        const double varRatio = varExp > 0 ? varObs / varExp : -1;
        size_t truthDups = 0;
        for (size_t i = 1; i < truth.size(); ++i)
            if (truth[i] == truth[i - 1])
                truthDups++;

        const double E = (double)N / truth.size();
        double chi2 = 0;
        for (unsigned long long h : hits)
            chi2 += ((double)h - E) * ((double)h - E) / E;

        printf("QUERY idx=%zu qstart=%d qend=%d k=%zu candidates=%zu draws=%llu df=%zu chi2=%.4f "
               "exact=%d missing=%zu extra=%zu dups=%zu outside=%llu calls=%u identical_calls=%u "
               "alloc_max_z=%.3f alloc_var_ratio=%.4f truth_dups=%zu\n",
               qi, qs, qe, truth.size(), cands.size(), N, truth.size() - 1, chi2,
               exact ? 1 : 0, missing, extra, dups, outside, calls, identical, maxZ, varRatio, truthDups);
        fflush(stdout);
        done++;
    }
    printf("SUMMARY mode=%s tested=%u skipped_out_of_range=%u not_exact=%u\n", modeName(mode), done, skipped, notExact);
    delete idx;
    return 0;
}
