"""Runs every preset and every value of every option once on the example
data (few splits). Usage: python tests/test_core.py"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from rce_toolbox import (PARAMS, PRESETS, default_config, load_table, prepare_xy,
                         run_experiment, validate)

here = os.path.dirname(os.path.abspath(__file__))
df = load_table(os.path.join(here, "..", "examples", "example_data.csv"))
X, y, genes, info = prepare_xy(df, "class", "case", drop_columns=["sample"])
print(info)


def base():
    c = default_config()
    c.update({"val.n_iter": 3, "val.n_repeats": 1, "val.n_folds": 3, "pre.filter_top_k": 200,
              "eli.k0": 20, "sco.cv_repeats": 2, "sco.trees": 20, "clf.trees": 20,
              "clu.fixed_k": 15, "eli.custom_schedule": "20,10,5,2,1"})
    return c


def run(name, c):
    t = time.time()
    if validate(c):
        print(f"  [invalid, as expected?] {name}: {validate(c)[0][:70]}")
        return None
    out = run_experiment(X, y, genes, c)
    s = out["summary"]
    for _, g in out["levels"].groupby("split"):
        assert g.sort_values("step")["n_genes"].is_monotonic_decreasing, name
    assert np.isfinite(s["auc_mean"]).all(), name
    last = s.iloc[-1]
    print(f"  ok {name:58s} steps={len(s)-1:2d} genes={last.n_genes_mean:6.1f} "
          f"AUC={last.auc_mean:.3f} ({time.time()-t:.1f}s)")
    return out


print("PRESETS")
for name, p in PRESETS.items():
    c = base(); c.update(p); c.update({"eli.k0": 20})
    if "eli.custom_schedule" in p:
        c["eli.custom_schedule"] = "20,10,5,2"
    run(name, c)

print("OPTIONS (one value changed at a time)")
context = {  # settings needed for an option to take effect
    "clu.k_rule": {"eli.scheme": "gene_fraction", "clu.method": "pam"},
    "clu.linkage": {"clu.method": "hierarchical", "clu.distance": "euclidean"},
    "rep.rule": {"clu.method": "pam"},
    "sco.cv_genes": {"sco.method": "per_cluster_cv"},
    "sco.cv_classifier": {"sco.method": "per_cluster_cv", "eli.k0": 8},
    "sco.cv_split": {"sco.method": "per_cluster_cv"},
    "eli.prune_k": {"eli.scheme": "intra_prune", "clu.k_rule": "size_based"},
    "pre.undersample_rule": {"pre.imbalance": "undersample"},
    "pre.undersample_scope": {"pre.imbalance": "undersample"},
    "clu.distance": {"clu.method": "pam"},
}
for p in PARAMS:
    if p["kind"] != "select":
        continue
    for v in p["options"]:
        c = base(); c.update(context.get(p["key"], {})); c[p["key"]] = v
        run(f"{p['key']} = {v}", c)
for d in ("euclidean", "correlation", "spearman"):
    for m in ("kmeans", "hierarchical"):
        c = base(); c.update({"clu.method": m, "clu.distance": d}); run(f"{m} + {d}", c)
c = base(); c.update({"val.n_jobs": 2, "sco.method": "per_cluster_cv", "sco.w_auc": 0.5}); run("parallel + weights", c)
print("ALL DONE")
