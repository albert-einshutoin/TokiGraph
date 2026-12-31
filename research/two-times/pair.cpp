// Offline numeric probe. Only consume frames produced by compare.py.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <vector>

using Row = std::size_t;
using List = std::vector<Row>;
using Clock = std::chrono::steady_clock;
struct Edge { Row src, dst, kind, vf, vt, kf, kt; };
struct Index {
    List offsets, rows;
    Index(Row n, const std::vector<Edge>& edges) : offsets(n+1), rows(edges.size()) {
        for (auto e : edges) ++offsets.at(e.src+1);
        for (Row i=0; i<n; ++i) offsets[i+1] += offsets[i];
        auto next = offsets;
        for (Row i=0; i<edges.size(); ++i) rows.at(next.at(edges[i].src)++) = i;
    }
};

struct Query {
    std::vector<Edge> edges;
    Row valid, depth, visits, limit, status;

    List walk(Row known, const Index *ix) const {
        List answer{status}, stack{edges.size()};
        Row left = visits;
        while (!stack.empty()) {
            Row parent = stack.back();
            stack.pop_back();
            bool root = parent == edges.size();
            Row src = root ? 0 : edges.at(parent).dst;
            Row begin = ix ? ix->offsets.at(src) : 0;
            Row end = ix ? ix->offsets.at(src+1) : edges.size();
            for (Row j=begin; j<end; ++j) {
                Row i = ix ? ix->rows.at(j) : j;
                auto& e = edges.at(i);
                if (e.src != src) continue;
                if (!left) { answer[0] = std::max(status, Row{2}); return answer; }
                --left;
                if (e.kind != Row(!root) || e.dst == 0 || e.dst == src ||
                    !(e.vf <= valid && valid < e.vt && e.kf <= known && known < e.kt)) continue;
                if (root) {
                    if (depth == 1) { answer[0] = std::max(status, Row{1}); return answer; }
                    stack.push_back(i);
                } else {
                    if (answer.size() == 1+2*limit) { answer[0] = std::max(status, Row{3}); return answer; }
                    answer.push_back(parent);
                    answer.push_back(i);
                }
            }
        }
        return answer;
    }
};

auto ns(Clock::duration d) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(d).count();
}

int main() {
    Row m, n, a, b, reps;
    Query q;
    while (std::cin >> m >> n >> q.valid >> a >> b >> q.depth >> q.visits >> q.limit >> q.status >> reps) {
        q.edges.resize(m);
        for (auto& e : q.edges)
            if (!(std::cin >> e.src >> e.dst >> e.kind >> e.vf >> e.vt >> e.kf >> e.kt)) return 1;
        auto pair = [&](const Index *ix) { return std::array{q.walk(a,ix),q.walk(b,ix)}; };
        auto expected = pair(nullptr);
        Index test(n,q.edges);
        if (expected != pair(&test)) return 2;
        for (const auto& path : expected) {
            for (auto x : path) std::cout << x << ' ';
            std::cout << '\n';
        }
        for (Row round=0; round<reps; ++round) {
            for (Row j=0; j<2; ++j) {
                bool scan = (round+j)%2 == 0;
                auto start = Clock::now();
                if (scan) {
                    auto result = pair(nullptr);
                    auto end = Clock::now();
                    if (result != expected) return 2;
                    std::cout << "s " << ns(end-start) << '\n';
                } else {
                    Index ix(n,q.edges);
                    auto mid = Clock::now();
                    auto result = pair(&ix);
                    auto end = Clock::now();
                    if (result != expected) return 2;
                    std::cout << "i " << ns(mid-start) << ' ' << ns(end-mid) << '\n';
                }
            }
        }
    }
    return std::cin.eof() ? EXIT_SUCCESS : EXIT_FAILURE;
}
