#pragma once
#include <vector>
#include <cmath>
#include <algorithm>

// Finds the best "engine hit" in a mono signal: a sharp, clean attack with a smooth
// decay, no clipping, and a quiet lead-in (C++ port of the Python tool's idea).
struct BestPart
{
    static int findStart (const std::vector<float>& x, double sr, double lengthSec)
    {
        const int L = (int) (lengthSec * sr);
        const int n = (int) x.size();
        if (n <= L) return 0;

        const int win = std::max (1, (int) (0.002 * sr));
        std::vector<double> c (n + 1, 0.0);
        for (int i = 0; i < n; ++i) c[i + 1] = c[i] + (double) x[i] * x[i];
        auto rms = [&] (int a, int b) {
            a = std::clamp (a, 0, n); b = std::clamp (b, a + 1, n);
            return std::sqrt ((c[b] - c[a]) / (double) (b - a)) + 1e-9;
        };

        float gpeak = 1e-9f;
        for (float v : x) gpeak = std::max (gpeak, std::abs (v));

        const int G = n / win;
        std::vector<double> env (G);
        double emax = 0;
        for (int g = 0; g < G; ++g) { env[g] = rms (g * win, (g + 1) * win); emax = std::max (emax, env[g]); }

        int bestStart = 0; double bestScore = -1e9;
        for (int g = 2; g < G - 1; ++g)
        {
            const int lo = std::max (0, g - 25), hi = std::min (G - 1, g + 25);   // +-50 ms
            if (env[g] < 0.10 * emax) continue;
            if (env[g] != *std::max_element (env.begin() + lo, env.begin() + hi + 1)) continue;

            int j = g;                                                       // walk back to onset
            while (j > std::max (0, g - 30) && env[j] > 0.25 * env[g]) --j;
            int s = std::max (0, j * win - (int) (0.002 * sr));
            if (s + L > n) s = n - L;

            const double before = rms (s - (int) (0.030 * sr), s - (int) (0.005 * sr));
            const double peak = rms (s, s + (int) (0.010 * sr));
            const double attack = std::min (peak / before, 40.0);

            const double tail = rms (s + (int) (L * 0.8), s + L);
            const double depthDb = std::clamp (-20.0 * std::log10 (tail / peak), 0.0, 60.0);

            double clip = 0, mean = 0, sq = 0; float pk = 0;
            for (int i = s; i < s + L; ++i) { float a = std::abs (x[i]); pk = std::max (pk, a);
                clip += (a > 0.98f * gpeak); mean += x[i]; sq += (double) x[i] * x[i]; }
            clip = clip / L * 100.0; mean /= L;
            const double dc = 6.0 * std::abs (mean) / (std::sqrt (sq / L) + 1e-9);
            const double dirty = 4.0 * std::min (before / (0.25 * gpeak), 2.0);
            const double loud = pk / gpeak;

            const double score = 1.5 * std::log1p (attack) + 0.06 * depthDb - 4.0 * clip
                                 + 2.0 * loud - dirty - dc;
            if (score > bestScore) { bestScore = score; bestStart = s; }
        }
        return bestStart;
    }
};
