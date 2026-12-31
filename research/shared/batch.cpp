// Reuse the exact E5 scanner and stable CSR, replacing only the timing loop.
#define main original_probe
#include "../two-times/pair.cpp"
#undef main

int main() {
    Row m, n, a, b, batch;
    Query q;
    while (std::cin >> m >> n >> q.valid >> a >> b >> q.depth >> q.visits >> q.limit >> q.status >> batch) {
        q.edges.resize(m);
        for (auto& e : q.edges)
            if (!(std::cin >> e.src >> e.dst >> e.kind >> e.vf >> e.vt >> e.kf >> e.kt)) return 1;
        auto fresh = [&](Row k) {
            Index index(n, q.edges);
            return q.walk(k, &index);
        };
        auto pair = [&](Row mode) {
            if (mode == 0) return std::array{q.walk(a, nullptr), q.walk(b, nullptr)};
            if (mode == 2) return std::array{fresh(a), fresh(b)};
            Index index(n, q.edges);
            return std::array{q.walk(a, &index), q.walk(b, &index)};
        };
        const auto expected = pair(0);
        for (auto& side : expected) {
            for (Row x : side) std::cout << x << ' ';
            std::cout << '\n';
        }
        std::vector<std::array<List,2>> answers;
        answers.reserve(batch);
        for (Row round=0; round<42; ++round) {
            for (Row offset=0; offset<3; ++offset) {
                Row mode = (round+offset)%3;
                answers.clear();
                auto start = Clock::now();
                for (Row i=0; i<batch; ++i) answers.push_back(pair(mode));
                auto elapsed = ns(Clock::now()-start);
                for (auto& answer : answers) if (answer != expected) return 2;
                if (round >= 12) std::cout << mode << ' ' << elapsed << '\n';
            }
        }
    }
    return std::cin.eof() ? EXIT_SUCCESS : EXIT_FAILURE;
}
