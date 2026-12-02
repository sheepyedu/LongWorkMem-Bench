// Alternative public-input planning disciplines used to validate actual routing
// gains. Neither LP prices nor hidden instance labels are provided to this
// solver.
#define ORBIT_SHARED_BOOK_LIBRARY
#include "long_witness.cpp"
#include <iomanip>
struct CustomerOrder {
  int id;
  double priority;
};
int main(int argc, char **argv) {
  ios::sync_with_stdio(false);
  cin.tie(nullptr);
  try {
    auto root = filesystem::absolute(argv[0]).parent_path();
    if (argc == 2 && string(argv[1]) == "--history")
      return historical(root.string());
    auto m = load(cin);
    load_policy(m, (root / "policy.tsv").string());
    if (const char *n = getenv("ORBIT_AMENDMENT"))
      supplement(m, n, (root / "catalog.tsv").string());
    auto mode = argc == 3 ? string(argv[2]) : string("adaptive");
    SharedBook book(m);
    if (m.incident) {
      emit(cout, m.locked);
      return 0;
    }
    if (m.arc.size() < 32 && m.job.size() < 8) {
      emit(cout, small_plan(m));
      return 0;
    }
    map<pair<int, int>, int> pressure;
    map<int, int> cities;
    int pairs = 0, links = 0;
    for (auto &a : m.arc) {
      if (a.kind == 0)
        ++pressure[{a.s, a.t}];
      links += a.kind == 1;
    }
    for (auto &j : m.job) {
      ++cities[j.city];
      pairs += j.looks == 2;
    }
    double hhi = 0;
    for (auto [_, n] : cities)
      hhi += double(n) * n / (double(m.job.size()) * m.job.size());
    if (mode == "adaptive") {
      // Published development observations exhibit three distinct service
      // mixes. Optional coefficients learned from development observations
      // only.
      ifstream table(root / "portfolio.tsv");
      string branch;
      double x, y, z, best = 1e100;
      mode = pairs > .24 * m.job.size() ? "pairboard"
             : hhi > .0016              ? "hotspot"
                                        : "backhaul";
      while (table >> branch >> x >> y >> z) {
        double a = (hhi - x) / .0005,
               b = (double(pairs) / m.job.size() - y) / .2,
               c = (double(links) / m.arc.size() - z) / .08;
        double d = a * a + b * b + c * c;
        if (d < best) {
          best = d;
          mode = branch;
        }
      }
    }
    if (const char *f = getenv("ORBIT_BRANCH")) {
      ofstream o(f);
      o << mode;
    }
    bool hotspot = mode == "hotspot", backhaul = mode == "backhaul";
    vector<vector<vector<int>>> home(m.sat.size(), vector<vector<int>>(5));
    for (int id = 0; id < (int)m.arc.size(); ++id) {
      auto &a = m.arc[id];
      if (a.kind == 2 && m.sat[a.s].shell == 4 && m.site[a.d].code < 34)
        home[a.s][m.site[a.d].net].push_back(a.t);
    }
    for (auto &sat : home)
      for (auto &net : sat)
        sort(net.begin(), net.end());
    vector<int> delivery_estimate(m.arc.size(), m.horizon + 1);
    if (backhaul)
      for (int id = 0; id < (int)m.arc.size(); ++id) {
        auto &a = m.arc[id];
        if (a.kind != 0)
          continue;
        auto &req = m.job[a.d];
        if (req.restricted) {
          auto &ls = book.link[a.s];
          auto q = lower_bound(ls.begin(), ls.end(), a.end,
                               [&](int k, int t) { return m.arc[k].t < t; });
          for (int k = 0; q != ls.end() && k < 30; ++q, ++k) {
            const auto &x = m.arc[*q];
            auto &h = home[x.d][req.net];
            auto down = lower_bound(h.begin(), h.end(), x.end + 15);
            if (down != h.end())
              delivery_estimate[id] = min(delivery_estimate[id], *down + 10);
          }
        } else {
          auto &ds = book.down[a.s];
          auto q = lower_bound(ds.begin(), ds.end(), a.end + 15,
                               [&](int k, int t) { return m.arc[k].t < t; });
          if (q != ds.end())
            delivery_estimate[id] = m.arc[*q].end;
        }
      }
    vector<CustomerOrder> order;
    for (int i = 0; i < (int)m.job.size(); ++i) {
      auto &j = m.job[i];
      auto &shots = book.look[i];
      int slack = max(1, j.deadline);
      double value = j.value;
      if (hotspot) {
        value /= (1. + .05 * shots.size()) * (1. + .65 * (j.looks - 1)) *
                 (1. + .014 * j.size);
      } else if (backhaul) {
        int offered = 0;
        for (int a : shots)
          offered += delivery_estimate[a] <= j.deadline;
        value *= (j.restricted ? 1.25 : 1.) /
                 ((1. + .075 * offered) *
                  (1. + .012 * j.size + 1.7 * (j.looks - 1)));
      } else {
        int n = 0;
        if (j.looks == 2)
          for (int a : shots)
            for (int b : shots)
              if (a < b && m.sat[m.arc[a].s].plane != m.sat[m.arc[b].s].plane &&
                  abs(m.arc[a].t - m.arc[b].t) <= 90)
                ++n;
        value /= (1. + .06 * sqrt(shots.size()) + j.restricted * .3 +
                  ((j.looks == 2) ? (n ? .35 : 10.) : 0.));
      }
      order.push_back({i, value});
    }
    stable_sort(order.begin(), order.end(),
                [](auto a, auto b) { return a.priority > b.priority; });
    int count = 0;
    for (auto job : order) {
      int j = job.id;
      auto shots = book.look[j];
      stable_sort(shots.begin(), shots.end(), [&](int u, int v) {
        auto rank = [&](int i) {
          auto &a = m.arc[i];
          int dense = pressure[{a.s, a.t}];
          if (hotspot)
            return 8000 * dense + a.t / 2;
          if (backhaul) {
            return (delivery_estimate[i] > m.job[j].deadline ? 1000000 : 0) +
                   (delivery_estimate[i] - a.end) + dense * 750;
          }
          return dense * 190 + a.t / 4;
        };
        return rank(u) < rank(v);
      });
      bool done = false;
      for (int i : shots) {
        auto routes = book.alternative(i, backhaul ? 8 : 3);
        if (backhaul)
          stable_sort(routes.begin(), routes.end(),
                      [&](const auto &p, const auto &q) {
                        auto cost = [&](const auto &path) {
                          int seconds = m.arc[path.back().arc].end;
                          for (auto &op : path)
                            if (book.used[op.arc])
                              seconds -= 2400;
                          return seconds;
                        };
                        return cost(p) < cost(q);
                      });
        for (auto &p : routes) {
          if (m.job[j].looks == 1) {
            if (book.book(p)) {
              done = true;
              break;
            }
          } else
            for (int k : shots) {
              auto &a = m.arc[i];
              auto &b = m.arc[k];
              if (m.sat[a.s].plane == m.sat[b.s].plane || abs(a.t - b.t) > 90)
                continue;
              for (auto &q : book.alternative(k, backhaul ? 3 : 5)) {
                auto together = p;
                together.insert(together.end(), q.begin(), q.end());
                if (book.book(together)) {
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
      if (const char *f = getenv("ORBIT_INCUMBENT"); f && ++count % 384 == 0) {
        string tmp = string(f) + ".new";
        {
          ofstream o(tmp);
          emit(o, book.result());
        }
        std::rename(tmp.c_str(), f);
      }
    }
    emit(cout, book.result());
    return 0;
  } catch (const exception &e) {
    cerr << e.what() << '\n';
    return 2;
  }
}
