// Longer, host-only primal search. Neither this program nor its LP guidance is
// available to entrants or used as the eight-second normalisation anchor.
#define main bounded_reference_entry
#include "reference.cpp"
#undef main
#include <random>
struct SharedBook : Book {
  map<int, Op> manifest;
  map<int, int> occupancy;
  explicit SharedBook(const Mission &m) : Book(m) {
    storage.resize(m.sat.size());
  }
  bool capacity(int id, int q) const {
    auto it = occupancy.find(id);
    return (it == occupancy.end() ? 0 : it->second) + q <= m.arc[id].units;
  }
  vector<Path> alternative(int i, int limit) const {
    const auto &a = m.arc[i];
    const auto &j = m.job[a.d];
    bool radar = m.sat[a.s].shell == 2;
    if (used[i] || (!radar && cloud[i]) || (!radar && j.mode == 1) ||
        (radar && !j.mode && !j.substitute) || !fit(i, a.s, false))
      return {};
    vector<Path> choices;
    auto collect = [&](int sat, int after, Path prefix) {
      if (j.restricted && m.sat[sat].shell != 4)
        return;
      auto &v = down[sat];
      auto at = lower_bound(v.begin(), v.end(), after,
                            [&](int k, int t) { return m.arc[k].t < t; });
      vector<int> candidates;
      for (; at != v.end() && int(candidates.size()) < limit + 3; ++at) {
        auto &x = m.arc[*at];
        if (x.end > j.deadline)
          break;
        if (j.restricted &&
            (m.site[x.d].net != j.net || m.site[x.d].code >= 34))
          continue;
        if (!capacity(*at, a.units) ||
            (!used[*at] && (!groundok(*at) || !fit(*at, sat, false))))
          continue;
        candidates.push_back(*at);
      }
      stable_sort(candidates.begin(), candidates.end(),
                  [&](int x, int y) { return int(used[x]) > int(used[y]); });
      for (int k : candidates) {
        auto p = prefix;
        p.push_back({k, {{i, a.units}}});
        choices.push_back(std::move(p));
      }
    };
    collect(a.s, a.end, {{i, {}}});
    if (int(choices.size()) >= limit)
      return choices;
    auto &v = link[a.s];
    auto at = lower_bound(v.begin(), v.end(), a.end,
                          [&](int k, int t) { return m.arc[k].t < t; });
    int checks = 0;
    for (; at != v.end() && checks < 18 && int(choices.size()) < limit; ++at) {
      auto &x = m.arc[*at];
      if (x.t > j.deadline)
        break;
      if (!capacity(*at, a.units) ||
          (!used[*at] && (!fit(*at, x.s, false) || !fit(*at, x.d, true))))
        continue;
      ++checks;
      collect(x.d, x.end, {{i, {}}, {*at, {{i, a.units}}}});
    }
    return choices;
  }
  bool book(const Path &input) {
    map<int, Op> combined;
    for (auto &op : input) {
      auto &x = combined[op.arc];
      x.arc = op.arc;
      x.lots.insert(x.lots.end(), op.lots.begin(), op.lots.end());
    }
    vector<int> inserted;
    map<int, vector<pair<int, int>>> change;
    set<int> touched;
    bool ok = true;
    for (auto &[id, op] : combined) {
      const auto &a = m.arc[id];
      int quantity = 0;
      for (auto l : op.lots)
        quantity += l.units;
      if (used[id] && (a.kind == 0 || !capacity(id, quantity))) {
        ok = false;
        break;
      }
      if (!used[id]) {
        if (!fit(id, a.s, false) || (a.kind == 1 && !fit(id, a.d, true)) ||
            (a.kind == 2 && !groundok(id))) {
          ok = false;
          break;
        }
        if (a.kind && !capacity(id, quantity)) {
          ok = false;
          break;
        }
        use(id, true);
        inserted.push_back(id);
      }
      touched.insert(a.s);
      change[a.s].emplace_back(a.end, a.kind == 0 ? a.units : -quantity);
      if (a.kind == 1) {
        touched.insert(a.d);
        change[a.d].emplace_back(a.end, quantity);
      }
    }
    for (int s : touched) {
      if (!ok || !resource(s, input)) {
        ok = false;
        break;
      }
      auto flows = storage[s];
      flows.insert(flows.end(), change[s].begin(), change[s].end());
      sort(flows.begin(), flows.end());
      int stock = 0;
      for (auto [_, q] : flows) {
        stock += q;
        if (stock < 0 || stock > m.sat[s].buffer) {
          ok = false;
          break;
        }
      }
    }
    if (!ok) {
      for (auto it = inserted.rbegin(); it != inserted.rend(); ++it)
        use(*it, false);
      return false;
    }
    for (auto &[s, f] : change)
      storage[s].insert(storage[s].end(), f.begin(), f.end());
    for (auto &[id, op] : combined) {
      auto &x = manifest[id];
      x.arc = id;
      for (auto l : op.lots) {
        x.lots.push_back(l);
        occupancy[id] += l.units;
      }
    }
    return true;
  }
  Path result() const {
    Path p;
    for (auto &[_, v] : manifest)
      p.push_back(v);
    return p;
  }
};
#ifndef ORBIT_SHARED_BOOK_LIBRARY
int main(int argc, char **argv) {
  if (argc != 4)
    return 2;
  try {
    ifstream in(argv[1]);
    auto m = load(in);
    if (m.incident)
      return 2;
    vector<double> guide(m.arc.size());
    ifstream prices(argv[2]);
    int arc;
    double value;
    while (prices >> arc >> value)
      guide.at(arc) = value;
    vector<vector<int>> by(m.job.size());
    vector<double> peak(m.job.size());
    for (int k = 0; k < int(m.arc.size()); ++k) {
      auto &a = m.arc[k];
      if (a.kind == 0) {
        by[a.d].push_back(k);
        peak[a.d] = max(peak[a.d], guide[k]);
      }
    }
    long long best = -1;
    mt19937 rng(9187);
    for (int gen = 0; gen < 8; ++gen) {
      SharedBook b(m);
      vector<int> order(m.job.size());
      iota(order.begin(), order.end(), 0);
      vector<double> priority(order.size());
      for (int j : order) {
        auto &job = m.job[j];
        priority[j] =
            job.value * (1. + (gen == 0 ? 0 : 3.) * peak[j]) /
            (1. + (job.looks - 1) * 1.5 + job.restricted * .35) *
            (1. + ((gen % 3) * .12) * (double(rng()) / rng.max() - .5));
      }
      stable_sort(order.begin(), order.end(),
                  [&](int a, int c) { return priority[a] > priority[c]; });
      for (int j : order) {
        auto choices = by[j];
        shuffle(choices.begin(), choices.end(), rng);
        stable_sort(choices.begin(), choices.end(),
                    [&](int a, int c) { return guide[a] > guide[c]; });
        bool done = false;
        for (int i : choices) {
          auto routes = b.alternative(i, 5);
          for (auto &p : routes) {
            if (m.job[j].looks == 1) {
              if (b.book(p)) {
                done = true;
                break;
              }
            } else
              for (int t : choices) {
                auto &a = m.arc[i];
                auto &c = m.arc[t];
                if (m.sat[a.s].plane == m.sat[c.s].plane || abs(a.t - c.t) > 90)
                  continue;
                for (auto &q : b.alternative(t, 3)) {
                  Path joint = p;
                  joint.insert(joint.end(), q.begin(), q.end());
                  if (b.book(joint)) {
                    done = true;
                    break;
                  }
                }
                if (done)
                  break;
              }
            if (done)
              break;
          }
          if (done)
            break;
        }
      }
      auto witness = b.result();
      auto report = verify(m, witness);
      if (report.utility > best) {
        best = report.utility;
        ofstream out(argv[3]);
        emit(out, witness);
      }
    }
    cout << best << '\n';
  } catch (const exception &e) {
    cerr << e.what() << '\n';
    return 1;
  }
}
#endif
