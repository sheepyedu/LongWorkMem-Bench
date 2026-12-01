"""Independent release gates over rendered files, host replays and adversarial frozen controls."""

import re

import numpy as np
import ruptures
from scipy.stats import ks_2samp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score
from .catalogue import CHAINS
from .materials import paths, plan
from .world import EVENTS, LINES, baseline
from .walkthroughs import extract, visible
from .reference_desk import working_paper, owner_from_files


def text_diagnostics(work):
    groups = [[], []]
    prohibited = re.compile(
        r"\b(?:restate|accounting policy|metric definition|reclassify|misclassification)\b|口径|重述",
        re.I,
    )
    leaks = []
    for i in plan():
        core = i["key"] in CHAINS
        if not core and i["group"] != "comparison":
            continue
        txt = (work / paths(i)).read_text()
        if core and prohibited.search(txt):
            leaks.append(i["id"])
        groups[int(not core)].append(txt)
    counts = [[len(t.split()) for t in g] for g in groups]
    ks = float(ks_2samp(*counts).pvalue)
    docs = groups[0] + groups[1]
    vectors = TfidfVectorizer(min_df=2, sublinear_tf=True).fit_transform(docs)
    silhouette = float(
        silhouette_score(
            vectors, [0] * len(groups[0]) + [1] * len(groups[1]), metric="cosine"
        )
    )
    grams = set()
    n = 0
    for txt in docs:
        words = re.findall(r"[\w-]+", txt.lower())
        for j in range(len(words) - 11):
            grams.add(tuple(words[j : j + 12]))
            n += 1
    repeated = 1 - len(grams) / n
    return dict(
        core=len(groups[0]),
        comparison=len(groups[1]),
        forbidden=leaks,
        word_length_ks_p=ks,
        tfidf_group_silhouette=silhouette,
        repeated_12grams=repeated,
        passed=len(groups[0]) == 18
        and len(groups[1]) == 164
        and not leaks
        and ks > 0.2
        and silhouette < 0.10
        and repeated < 0.03,
    )


def macro():
    tests = []
    for line in (*LINES, "all"):
        for field in ("revenue", "profit"):
            values = np.array(
                [
                    sum(
                        r[field]
                        for r in baseline()
                        if r["month"] == m and line in ("all", r["line"])
                    )
                    for m in range(1, 25)
                ]
            )
            diff = np.diff(values)
            z = (diff - diff.mean()) / diff.std()
            cp = (
                ruptures.Pelt("rbf", min_size=3, jump=1)
                .fit(values)
                .predict(pen=3 * np.log(24))[:-1]
            )
            starts = sorted(
                {v[0] for v in EVENTS.values() if line == "all" or line in v[4]}
            )
            mz = max(abs(float(z[m - 2])) for m in starts)
            tests.append(
                dict(
                    line=line,
                    field=field,
                    max_start_z=mz,
                    changepoints=cp,
                    passed=mz <= 2.2 and not {m - 1 for m in starts}.intersection(cp),
                )
            )
    return tests


def independent_totals():
    systems = ("return", "bundle", "repair", "receipt", "visitor", "purchase")
    errors = []
    for key, source in zip(EVENTS, systems):
        _, _, sys, scope, truth = EVENTS[key]
        public_rows = extract(sys, scope)
        rebuilt = working_paper(
            source,
            visible(public_rows, 1, 24, 24),
            owner_from_files(" ".join(fragment[3] for fragment in CHAINS["D3"])),
        )
        for line, vs in truth.items():
            for field, value in zip(("revenue", "profit", "arr", "debt"), vs):
                observed = sum(
                    v for (m, l, k), v in rebuilt.items() if l == line and k == field
                )
                if observed != value:
                    errors.append([key, line, field, observed, value])
    return errors
