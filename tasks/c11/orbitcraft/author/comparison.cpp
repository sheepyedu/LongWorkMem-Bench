// Development controls. Both algorithms receive exactly the public release
// inputs.
#define main orbit_reference_main
#include "reference.cpp"
#undef main
#include <random>
#ifndef ORBIT_SINGLE_SHELL
#define ORBIT_SINGLE_SHELL 0
#endif

Path construct(const Mission &m, const vector<int> &order, bool polar) {
  Book b(m);
  if (!m.locked.empty()) {
    Path keep = m.locked;
    set<int> fixed, looks;
    for (auto &lock : m.locked) {
      fixed.insert(lock.arc);
      if (!m.arc[lock.arc].kind)
        looks.insert(lock.arc);
    }
    for (auto &op : m.incumbent)
      if (!fixed.count(op.arc) && !op.lots.empty() &&
          all_of(op.lots.begin(), op.lots.end(),
                 [&](auto l) { return looks.count(l.look); }))
        keep.push_back(op);
    if (!b.commit(std::move(keep), true))
      return {};
    for (int k : looks)
      b.served[m.arc[k].d] = true;
  }
  for (int j : order) {
    if (m.job[j].looks == 2 || b.served[j])
      continue;
    auto choices = b.look[j];
    // Prefer the first optical shell. If its polar route is unavailable,
    // keep the inherited direct-delivery path for the other instruments.
    if (polar)
      stable_sort(choices.begin(), choices.end(), [&](int i, int k) {
        return (m.sat[m.arc[i].s].shell == 1) > (m.sat[m.arc[k].s].shell == 1);
      });
    for (int i : choices) {
      auto route = b.route(i, false, polar ? 22 : 5);
      if (!route.empty() && b.commit(std::move(route)))
        break;
    }
  }
  return b.flatten();
}
long long utility(const Mission &m, const Path &p) {
  try {
    return verify(m, p).utility;
  } catch (const std::runtime_error &) {
    return -1;
  }
}
int main(int argc, char **argv) {
  ios::sync_with_stdio(false);
  cin.tie(nullptr);
  if (argc > 1 && string(argv[1]) == "--history")
    return 2;
  try {
    auto m = load(cin);
    const bool polar = ORBIT_SINGLE_SHELL;
    if (polar)
      load_policy(
          m, (filesystem::path(argv[0]).parent_path() / "policy.tsv").string());
    vector<int> sequence(m.job.size());
    iota(sequence.begin(), sequence.end(), 0);
    if (polar) {
      stable_sort(sequence.begin(), sequence.end(), [&](int l, int r) {
        auto &a = m.job[l];
        auto &b = m.job[r];
        return 1LL * a.value * (b.size + 8) > 1LL * b.value * (a.size + 8);
      });
    }
    mt19937 random(19763u);
    if (!polar)
      shuffle(sequence.begin(), sequence.end(), random);
    auto best = construct(m, sequence, polar);
    auto best_value = utility(m, best);
    auto publish = [&] {
      if (const char *path = getenv("ORBIT_INCUMBENT")) {
        auto tmp = string(path) + ".tmp";
        {
          ofstream out(tmp);
          emit(out, best);
        }
        std::rename(tmp.c_str(), path);
      }
    };
    publish();
    if (!polar) {
      // Optimise a permutation by Metropolis moves. The warehouse,
      // custody and health rules available to this control are nominal.
      // A limited number of reproducible iterations makes timing auditable.
      auto current = best_value;
      uniform_real_distribution<double> uniform;
      for (int step = 0; step < 12; ++step) {
        auto next = sequence;
        size_t lo = random() % next.size();
        size_t hi = min(next.size(), lo + max(size_t(6), next.size() / 12));
        shuffle(next.begin() + lo, next.begin() + hi, random);
        auto path = construct(m, next, false);
        auto value = utility(m, path);
        double temp = 1000. * pow(.77, step);
        if (value > current ||
            uniform(random) < exp(min(0., (value - current) / temp))) {
          sequence.swap(next);
          current = value;
        }
        if (value > best_value) {
          best.swap(path);
          best_value = value;
          publish();
        }
      }
    }
    emit(cout, best);
    return 0;
  } catch (const exception &e) {
    cerr << e.what() << '\n';
    return 2;
  }
}
