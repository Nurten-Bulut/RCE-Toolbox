"""Engine of the RCE Toolbox.

Pipeline of one split (everything is fitted on the training samples only):

    missing-gene filter -> imputation -> gene filter (top-N) -> normalization
    -> [ clustering -> representative -> cluster scoring -> elimination ] x levels
    -> classifier on the remaining genes, evaluated on the test samples

The configuration is a flat dict, see params.py.
"""
from __future__ import annotations

import io
import itertools
import time
import warnings
import zlib
from math import ceil, floor, sqrt

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy import stats
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import pdist, squareform
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import f_classif, mutual_info_classif
from sklearn.impute import KNNImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (cohen_kappa_score, matthews_corrcoef, roc_auc_score,
                             silhouette_score)
from sklearn.model_selection import (RepeatedStratifiedKFold, StratifiedKFold,
                                     StratifiedShuffleSplit)
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC, LinearSVC

from .params import parse_schedule, validate

PAM_BACKEND = "built-in PAM (BUILD + SWAP)"

METRICS = ["auc", "accuracy", "balanced_accuracy", "sensitivity", "specificity",
           "precision", "f1", "mcc", "kappa"]


# =============================================================================
# 1. Data
# =============================================================================
def load_table(file, name=None, transpose=False):
    """Reads a CSV / TSV / TXT / XLSX table. `file` is a path or a file object."""
    name = (name or getattr(file, "name", str(file))).lower()
    if name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(file)
    else:
        raw = file.read() if hasattr(file, "read") else open(file, "rb").read()
        if isinstance(raw, str):
            raw = raw.encode()
        df = pd.read_csv(io.BytesIO(raw), sep=None, engine="python")
    if transpose:
        df = df.set_index(df.columns[0]).T.reset_index(names="sample")
    df.columns = [str(c) for c in df.columns]
    return df


def prepare_xy(df, label_column, positive_class, negative_class=None, drop_columns=()):
    """Returns X (samples x genes), y (1 = positive class), gene names and a
    dict that describes what was done."""
    if label_column not in df.columns:
        raise ValueError(f"Label column '{label_column}' not found.")
    lab = df[label_column].astype(str).str.strip()
    classes = sorted(lab.unique())
    if positive_class not in classes:
        raise ValueError(f"Positive class '{positive_class}' not found in '{label_column}'.")
    if negative_class is None:
        others = [c for c in classes if c != positive_class]
        if len(others) != 1:
            raise ValueError(f"'{label_column}' has {len(classes)} classes; choose the two "
                             "classes to compare.")
        negative_class = others[0]
    keep = lab.isin([positive_class, negative_class]).to_numpy()
    Xdf = df.loc[keep].drop(columns=[label_column] + [c for c in drop_columns if c in df.columns])
    num = Xdf.apply(pd.to_numeric, errors="coerce")
    all_nan = num.isna().all(axis=0).to_numpy()
    num = num.loc[:, ~all_nan]
    y = (lab[keep] == positive_class).astype(int).to_numpy()
    info = dict(n_samples=int(keep.sum()), n_genes=int(num.shape[1]),
                n_positive=int(y.sum()), n_negative=int((1 - y).sum()),
                positive_class=positive_class, negative_class=negative_class,
                dropped_non_numeric=[c for c, d in zip(Xdf.columns, all_nan) if d],
                n_missing=int(num.isna().to_numpy().sum()))
    return num.to_numpy(dtype=float), y, np.array(num.columns, dtype=str), info


def log2_transform(X, mode):
    """GEO2R rule for mode == 'auto'. Values <= 0 become missing before log2."""
    info = dict(log2_applied=False, n_nonpositive_set_missing=0)
    if mode == "never":
        return X, info
    if mode == "auto":
        v = X[~np.isnan(X)]
        q = np.quantile(v, [0., 0.25, 0.5, 0.75, 0.99, 1.0])
        if not ((q[4] > 100) or (q[5] - q[0] > 50 and q[1] > 0)):
            return X, info
    X = X.copy()
    nonpos = X <= 0
    info.update(log2_applied=True, n_nonpositive_set_missing=int(nonpos.sum()))
    X[nonpos] = np.nan
    return np.log2(X), info


# =============================================================================
# 2. Splits and class imbalance
# =============================================================================
def undersample_idx(y, cfg, rng):
    idx0, idx1 = np.where(y == 0)[0], np.where(y == 1)[0]
    maj, mino = (idx0, idx1) if len(idx0) >= len(idx1) else (idx1, idx0)
    if cfg["pre.undersample_rule"] == "knime":
        limit = 2 * len(mino) if len(maj) > 2 * len(mino) else len(mino)
    else:
        limit = int(floor(float(cfg["pre.max_ratio"]) * len(mino)))
    if len(maj) > limit:
        maj = rng.choice(maj, size=limit, replace=False)
    return np.sort(np.concatenate([maj, mino]))


def make_splits(y, cfg):
    """List of (split_id, repeat, fold, train_idx, test_idx)."""
    seed = int(cfg["val.seed"])
    before = cfg["pre.imbalance"] == "undersample" and cfg["pre.undersample_scope"] == "before_split"
    out = []

    def pool(tag):
        if not before:
            return np.arange(len(y))
        return undersample_idx(y, cfg, np.random.default_rng([seed, tag, 7]))

    if cfg["val.scheme"] == "mccv":
        for it in range(int(cfg["val.n_iter"])):
            keep = pool(it)
            sss = StratifiedShuffleSplit(n_splits=1, test_size=float(cfg["val.test_size"]),
                                         random_state=seed + it)
            tr, te = next(sss.split(keep, y[keep]))
            out.append((it, it, 0, keep[tr], keep[te]))
    else:
        sid = 0
        for rep in range(int(cfg["val.n_repeats"])):
            keep = pool(rep)
            skf = StratifiedKFold(int(cfg["val.n_folds"]), shuffle=True, random_state=seed + rep)
            for f, (tr, te) in enumerate(skf.split(keep, y[keep])):
                out.append((sid, rep, f, keep[tr], keep[te]))
                sid += 1
    return out


# =============================================================================
# 3. Preprocessing fitted on the training samples
# =============================================================================
def filter_scores(method, X, y, seed):
    """Larger = better. X has no missing values."""
    a, b = X[y == 0], X[y == 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        if method == "anova_f":
            s = f_classif(X, y)[0]
        elif method == "welch_t":
            s = np.abs(stats.ttest_ind(a, b, axis=0, equal_var=False).statistic)
        elif method == "mannwhitney":
            r = stats.rankdata(X, axis=0)
            u = r[y == 1].sum(axis=0) - len(b) * (len(b) + 1) / 2.0
            s = np.abs(u / (len(a) * len(b)) - 0.5)
        elif method == "levene":
            # Levene statistic with the group mean as centre = one-way ANOVA F
            # on the absolute deviations from the group means
            Z = X.copy()
            Z[y == 0] = np.abs(a - a.mean(axis=0))
            Z[y == 1] = np.abs(b - b.mean(axis=0))
            s = f_classif(Z, y)[0]
        elif method == "mutual_info":
            s = mutual_info_classif(X, y, random_state=seed)
        elif method == "fold_change":
            s = np.abs(b.mean(axis=0) - a.mean(axis=0))
        elif method == "variance":
            s = X.var(axis=0)
        elif method == "mad":
            s = np.median(np.abs(X - np.median(X, axis=0)), axis=0)
        else:
            raise ValueError(method)
    return np.where(np.isfinite(s), s, -np.inf)


def fit_preprocess(Xtr, ytr, Xte, cfg, seed):
    cols = np.arange(Xtr.shape[1])
    miss = np.isnan(Xtr).mean(axis=0)
    keep = (miss <= float(cfg["pre.missing_max"])) & (miss < 1.0)
    Xtr, Xte, cols = Xtr[:, keep], Xte[:, keep], cols[keep]

    if np.isnan(Xtr).any() or np.isnan(Xte).any():
        how = cfg["pre.impute"]
        if how == "knn":
            imp = KNNImputer(n_neighbors=int(cfg["pre.knn_k"])).fit(Xtr)
            Xtr, Xte = imp.transform(Xtr), imp.transform(Xte)
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fill = (np.nanmedian(Xtr, axis=0) if how == "median" else
                        np.nanmean(Xtr, axis=0) if how == "mean" else np.zeros(Xtr.shape[1]))
            fill = np.where(np.isnan(fill), 0.0, fill)
            Xtr = np.where(np.isnan(Xtr), fill, Xtr)
            Xte = np.where(np.isnan(Xte), fill, Xte)

    sd = Xtr.std(axis=0)
    ok = sd > 0                                   # constant genes carry no information
    Xtr, Xte, cols, sd = Xtr[:, ok], Xte[:, ok], cols[ok], sd[ok]
    if Xtr.shape[1] < 2:
        raise ValueError("Fewer than two non-constant genes remain after the missing-value step.")

    if cfg["pre.filter"] != "none":
        k = int(cfg["pre.filter_top_k"])
        if 0 < k < Xtr.shape[1]:
            s = filter_scores(cfg["pre.filter"], Xtr, ytr, seed)
            top = np.sort(np.argsort(-s, kind="stable")[:k])
            Xtr, Xte, cols = Xtr[:, top], Xte[:, top], cols[top]

    norm = cfg["pre.normalize"]
    if norm == "zscore":
        mu, sc = Xtr.mean(axis=0), Xtr.std(axis=0)
    elif norm == "minmax":
        mu = Xtr.min(axis=0)
        sc = Xtr.max(axis=0) - mu
    else:
        mu, sc = np.zeros(Xtr.shape[1]), np.ones(Xtr.shape[1])
    sc = np.where(sc > 0, sc, 1.0)
    return (Xtr - mu) / sc, (Xte - mu) / sc, cols


class Context:
    """Training data of one split and quantities derived from it."""

    def __init__(self, Ztr, y, cfg):
        self.Z, self.y, self.cfg = Ztr, y, cfg
        self.n, self.K = Ztr.shape
        sd = Ztr.std(axis=0)
        self.S = (Ztr - Ztr.mean(axis=0)) / np.where(sd > 0, sd, 1.0)   # gene z-scores
        ysd = y.std()
        yc = (y - y.mean()) / (ysd if ysd > 0 else 1.0)
        self.rel = np.abs(self.S.T @ yc / self.n)     # |point-biserial correlation|
        self._D = None
        self._V = None

    @property
    def D(self):
        """Gene x gene distance matrix of the configured distance."""
        if self._D is None:
            d = self.cfg["clu.distance"]
            if d == "euclidean":
                D = squareform(pdist(self.Z.T, metric="euclidean"))
            else:
                S = self._rank_std() if d == "spearman" else self.S
                R = np.clip(S.T @ S / self.n, -1.0, 1.0)
                D = 1.0 - (np.abs(R) if d == "abs_correlation" else R)
                np.fill_diagonal(D, 0.0)
            self._D = np.ascontiguousarray(D, dtype=np.float64)
        return self._D

    def _rank_std(self):
        Rk = stats.rankdata(self.Z, axis=0)
        sd = Rk.std(axis=0)
        return (Rk - Rk.mean(axis=0)) / np.where(sd > 0, sd, 1.0)

    @property
    def V(self):
        """Gene vectors (genes x samples) for algorithms that need coordinates."""
        if self._V is None:
            d = self.cfg["clu.distance"]
            if d == "euclidean":
                self._V = self.Z.T
            elif d == "spearman":
                self._V = self._rank_std().T / sqrt(self.n)
            else:
                self._V = self.S.T / sqrt(self.n)     # unit length, centred
        return self._V


# =============================================================================
# 4. Clustering of genes
# =============================================================================
def pam(Dsub, k, seed=0, max_iter=10000):
    """Partitioning Around Medoids (Kaufman and Rousseeuw): BUILD initialization
    followed by SWAP, where each step applies the swap of one medoid with one
    non-medoid that lowers the total distance most, until no swap lowers it.
    The swap search uses the shared computation of FastPAM1 (Schubert and
    Rousseeuw, 2019), which evaluates the same swaps as the original SWAP.
    Deterministic; `seed` is not used. Returns (labels, medoid indices)."""
    D = np.asarray(Dsub, float)
    n = D.shape[0]
    if k >= n:
        return np.arange(n), np.arange(n)
    if k <= 1:
        return np.zeros(n, int), np.array([int(np.argmin(D.sum(axis=1)))])
    k = int(k)
    # ---- BUILD
    med = [int(np.argmin(D.sum(axis=0)))]
    dn = D[:, med[0]].copy()
    is_med = np.zeros(n, bool)
    is_med[med[0]] = True
    for _ in range(1, k):
        gain = np.maximum(dn[:, None] - D, 0.0).sum(axis=0)
        gain[is_med] = -np.inf
        c = int(np.argmax(gain))
        med.append(c)
        is_med[c] = True
        dn = np.minimum(dn, D[:, c])
    med = np.array(med)
    # ---- SWAP
    rows = np.arange(n)
    for _ in range(max_iter):
        dm = D[:, med]                                    # n x k
        part = np.argpartition(dm, 1, axis=1)[:, :2]
        d2 = np.take_along_axis(dm, part, axis=1)
        swap = d2[:, 0] > d2[:, 1]
        near = np.where(swap, part[:, 1], part[:, 0])
        dn = np.where(swap, d2[:, 1], d2[:, 0])
        ds = np.where(swap, d2[:, 0], d2[:, 1])
        closer = D < dn[:, None]                          # candidate closer than the nearest medoid
        between = ~closer & (D < ds[:, None])
        shared = np.where(closer, D - dn[:, None], 0.0).sum(axis=0)
        # change for the points of medoid i if i is removed and candidate c is added
        M = np.where(closer, 0.0, np.where(between, D - dn[:, None], (ds - dn)[:, None]))
        delta = np.zeros((k, n))
        np.add.at(delta, near, M)
        total = delta + shared[None, :]
        total[:, is_med] = np.inf
        i, c = np.unravel_index(int(np.argmin(total)), total.shape)
        if not total[i, c] < -1e-12:
            break
        is_med[med[i]] = False
        is_med[c] = True
        med[i] = c
    labels = np.argmin(D[:, med], axis=1)
    labels[med] = np.arange(k)
    return labels, med


def cluster_labels(ctx, idx, k, seed):
    """Labels (0..) of the genes `idx` clustered into at most k clusters."""
    n = len(idx)
    if k >= n:
        return np.arange(n)
    if k <= 1:
        return np.zeros(n, int)
    cfg = ctx.cfg
    method = cfg["clu.method"]
    if method == "kmeans":
        km = KMeans(n_clusters=int(k), n_init=int(cfg["clu.kmeans_n_init"]),
                    random_state=int(seed) % (2 ** 31)).fit(ctx.V[idx])
        return km.labels_
    if method == "pam":
        return pam(ctx.D[np.ix_(idx, idx)], k, seed)[0]
    if method == "hierarchical":
        if cfg["clu.linkage"] == "ward":
            Z = linkage(ctx.V[idx], method="ward")
        else:
            Z = linkage(squareform(ctx.D[np.ix_(idx, idx)], checks=False),
                        method=cfg["clu.linkage"])
        return fcluster(Z, t=int(k), criterion="maxclust") - 1
    raise ValueError(method)


def _groups(idx, labels):
    return [idx[labels == c] for c in np.unique(labels)]


def _best_silhouette(ctx, idx, kmin, kmax, seed):
    n = len(idx)
    kmax = min(kmax, n - 1)
    Dsub = ctx.D[np.ix_(idx, idx)]
    best, best_s = None, -np.inf
    for k in range(kmin, kmax + 1):
        lab = cluster_labels(ctx, idx, k, seed)
        if len(np.unique(lab)) < 2:
            continue
        s = silhouette_score(Dsub, lab, metric="precomputed")
        if s > best_s + 1e-12:
            best, best_s = lab, s
    return best if best is not None else np.zeros(n, int)


def partition(ctx, idx, seed, k=None):
    """Partition of the genes `idx` into clusters (list of index arrays).
    k is given by the schedule; otherwise the rule clu.k_rule decides."""
    cfg = ctx.cfg
    n = len(idx)
    if n <= 2:
        return [np.array([i]) for i in idx]
    if k is not None:
        return _groups(idx, cluster_labels(ctx, idx, min(int(k), n), seed))
    rule = cfg["clu.k_rule"]
    if rule == "fixed_k":
        return _groups(idx, cluster_labels(ctx, idx, min(int(cfg["clu.fixed_k"]), n), seed))
    if rule == "size_based":
        return _groups(idx, cluster_labels(ctx, idx, int(ceil(n / int(cfg["clu.cluster_size"]))), seed))
    if rule == "flat_silhouette":
        return _groups(idx, _best_silhouette(ctx, idx, 2, max(2, int(floor(sqrt(n)))), seed))
    # two-level rules
    if rule == "two_level_silhouette":
        lab1 = _best_silhouette(ctx, idx, 2, int(cfg["clu.sil_l1_max"]), seed)
    else:
        lab1 = cluster_labels(ctx, idx, min(int(cfg["clu.l1"]), n), seed)
    clusters = []
    for g in _groups(idx, lab1):
        ni = len(g)
        if rule == "two_level_fixed":
            lab2 = cluster_labels(ctx, g, min(int(cfg["clu.l2"]), ni), seed)
        elif rule == "two_level_sqrt":
            k2 = 1 if ni < int(cfg["clu.sqrt_min_genes"]) else min(ni, max(2, int(round(sqrt(ni)))))
            lab2 = cluster_labels(ctx, g, k2, seed)
        else:
            lab2 = (np.zeros(ni, int) if ni < int(cfg["clu.sil_l2_min_genes"]) else
                    _best_silhouette(ctx, g, 2, max(2, int(floor(sqrt(ni)))), seed))
        clusters.extend(_groups(g, lab2))
    return clusters


# =============================================================================
# 5. Representatives
# =============================================================================
def _medoid_local(Dc):
    return int(np.argmin(Dc.sum(axis=1)))


def select_reps(ctx, cl, rng):
    """Indices of the representative gene(s) of the cluster `cl`."""
    rule, r = ctx.cfg["rep.rule"], int(ctx.cfg["rep.r"])
    n = len(cl)
    if rule in ("mean", "median", "pc1"):
        return cl
    if rule == "random":
        return cl[[int(rng.integers(n))]]
    if rule == "top1":
        return cl[[int(np.argmax(ctx.rel[cl]))]]
    Dc = ctx.D[np.ix_(cl, cl)]
    if rule == "medoid":
        return cl[[_medoid_local(Dc)]]
    if n <= r:
        return cl
    if rule == "medoid_nn":
        m = _medoid_local(Dc)
        d = Dc[m].copy()
        d[m] = np.inf
        return cl[[m] + list(np.argsort(d, kind="stable")[: r - 1])]
    if rule == "sub_medoid":
        return cl[pam(Dc, r, 0)[1]]
    if rule == "farthest":
        sel = [_medoid_local(Dc)]
        while len(sel) < r:
            mind = Dc[:, sel].min(axis=1)
            mind[sel] = -np.inf
            sel.append(int(np.argmax(mind)))
        return cl[sel]
    if rule == "top_r":
        return cl[np.argsort(-ctx.rel[cl], kind="stable")[:r]]
    if rule == "mrmr":
        Rabs = np.abs(np.clip(ctx.S[:, cl].T @ ctx.S[:, cl] / ctx.n, -1, 1))
        rl = ctx.rel[cl]
        sel = [int(np.argmax(rl))]
        while len(sel) < r:
            score = rl - Rabs[:, sel].mean(axis=1)
            score[sel] = -np.inf
            sel.append(int(np.argmax(score)))
        return cl[sel]
    raise ValueError(rule)


def cluster_feature(ctx, cl, reps):
    """One value per training sample that represents the cluster."""
    rule = ctx.cfg["rep.rule"]
    M = ctx.Z[:, reps]
    if rule == "median":
        return np.median(M, axis=1)
    if rule == "pc1" and M.shape[1] > 1:
        Mc = M - M.mean(axis=0)
        u, s, _ = np.linalg.svd(Mc, full_matrices=False)
        pc = u[:, 0] * s[0]
        return pc if np.dot(pc, Mc.mean(axis=1)) >= 0 else -pc
    return M.mean(axis=1)


# =============================================================================
# 6. Models
# =============================================================================
def _class_weight(cfg):
    return "balanced" if cfg["pre.imbalance"] == "class_weight" else None


def make_model(name, cfg, seed, C=1.0, trees=100, max_depth=0, knn_k=5, lr=0.3, fast=False):
    cw = _class_weight(cfg)
    depth = int(max_depth) if int(max_depth) > 0 else None
    if name == "linear_svm":
        if fast:
            return LinearSVC(C=C, max_iter=10000, class_weight=cw, random_state=seed)
        return SVC(kernel="linear", C=C, class_weight=cw, random_state=seed)
    if name == "rbf_svm":
        return SVC(kernel="rbf", C=C, gamma="scale", class_weight=cw, random_state=seed)
    if name == "lr":
        return LogisticRegression(C=C, max_iter=5000, class_weight=cw, random_state=seed)
    if name == "rf":
        return RandomForestClassifier(n_estimators=int(trees), max_depth=depth, class_weight=cw,
                                      random_state=seed, n_jobs=1)
    if name == "knn":
        return KNeighborsClassifier(n_neighbors=int(knn_k))
    if name == "naive_bayes":
        return GaussianNB()
    if name == "xgboost":
        from xgboost import XGBClassifier
        return XGBClassifier(n_estimators=int(trees), max_depth=depth or 6, learning_rate=lr,
                             random_state=seed, n_jobs=1, verbosity=0)
    raise ValueError(name)


def _fit(model, X, y, cfg):
    if type(model).__name__ == "XGBClassifier" and _class_weight(cfg):
        w = np.where(y == 1, len(y) / (2.0 * max(y.sum(), 1)), len(y) / (2.0 * max((1 - y).sum(), 1)))
        return model.fit(X, y, sample_weight=w)
    if isinstance(model, KNeighborsClassifier):
        model.set_params(n_neighbors=min(model.n_neighbors, len(y)))
    return model.fit(X, y)


def _decision(model, X):
    if hasattr(model, "decision_function"):
        return model.decision_function(X)
    return model.predict_proba(X)[:, 1]


def binary_metrics(y, pred, score):
    tp = int(((pred == 1) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    sens = tp / (tp + fn) if tp + fn else np.nan
    spec = tn / (tn + fp) if tn + fp else np.nan
    prec = tp / (tp + fp) if tp + fp else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
    two = len(np.unique(y)) == 2
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return dict(auc=roc_auc_score(y, score) if two else np.nan,
                    accuracy=(tp + tn) / len(y),
                    balanced_accuracy=np.nanmean([sens, spec]),
                    sensitivity=sens, specificity=spec, precision=prec, f1=f1,
                    mcc=matthews_corrcoef(y, pred) if two else np.nan,
                    kappa=cohen_kappa_score(y, pred) if two else np.nan,
                    tp=tp, fp=fp, tn=tn, fn=fn)


def evaluate(Ztr, ytr, Zte, yte, cols, cfg, seed):
    Xa, Xb = Ztr[:, cols], Zte[:, cols]
    if cfg["clf.scale"]:
        sc = StandardScaler().fit(Xa)
        Xa, Xb = sc.transform(Xa), sc.transform(Xb)
    m = make_model(cfg["clf.model"], cfg, seed, C=float(cfg["clf.C"]), trees=cfg["clf.trees"],
                   max_depth=cfg["clf.max_depth"], knn_k=cfg["clf.knn_k"],
                   lr=float(cfg["clf.learning_rate"]))
    _fit(m, Xa, ytr, cfg)
    return binary_metrics(yte, np.asarray(m.predict(Xb)).astype(int), _decision(m, Xb))


# =============================================================================
# 7. Cluster scoring
# =============================================================================
def _score_per_cluster_cv(ctx, gene_sets, seed):
    cfg, Z, y = ctx.cfg, ctx.Z, ctx.y
    if cfg["sco.cv_split"] == "holdout":
        cv = StratifiedShuffleSplit(n_splits=int(cfg["sco.cv_repeats"]),
                                    train_size=float(cfg["sco.cv_train_fraction"]),
                                    random_state=seed)
    else:
        nf = min(int(cfg["sco.cv_folds"]), int(np.bincount(y, minlength=2).min()))
        if nf < 2:
            return np.ones(len(gene_sets))
        cv = RepeatedStratifiedKFold(n_splits=nf, n_repeats=int(cfg["sco.cv_repeats"]),
                                     random_state=seed)
    try:
        splits = list(cv.split(Z, y))
    except ValueError:                       # too few samples for the internal split
        return np.ones(len(gene_sets))
    w = {m: float(cfg[f"sco.w_{m}"]) for m in ("acc", "sens", "spec", "prec", "f1", "auc")}
    key = dict(acc="accuracy", sens="sensitivity", spec="specificity", prec="precision",
               f1="f1", auc="auc")
    out = np.zeros(len(gene_sets))
    for j, g in enumerate(gene_sets):
        acc = {m: [] for m in w}
        for tr, va in splits:
            sc = StandardScaler().fit(Z[np.ix_(tr, g)])
            mdl = make_model(cfg["sco.cv_classifier"], cfg, seed, C=float(cfg["sco.C"]),
                             trees=cfg["sco.trees"], max_depth=cfg["sco.max_depth"], fast=True)
            _fit(mdl, sc.transform(Z[np.ix_(tr, g)]), y[tr], cfg)
            Xv = sc.transform(Z[np.ix_(va, g)])
            met = binary_metrics(y[va], np.asarray(mdl.predict(Xv)).astype(int), _decision(mdl, Xv))
            for m in w:
                acc[m].append(met[key[m]])
        out[j] = sum(w[m] * np.nanmean(acc[m]) for m in w if w[m] > 0)
    return out


def score_clusters(ctx, clusters, reps, seed):
    cfg = ctx.cfg
    if len(clusters) == 1:
        return np.ones(1)
    method = cfg["sco.method"]
    if method == "per_cluster_cv":
        return _score_per_cluster_cv(ctx, clusters if cfg["sco.cv_genes"] == "all" else reps, seed)
    F = np.column_stack([cluster_feature(ctx, cl, rp) for cl, rp in zip(clusters, reps)])
    F = StandardScaler().fit_transform(F)
    y = ctx.y
    if method == "joint_svm":
        m = make_model("linear_svm", cfg, seed, C=float(cfg["sco.C"]), fast=True).fit(F, y)
        return np.abs(m.coef_.ravel())
    if method == "joint_lr":
        m = make_model("lr", cfg, seed, C=float(cfg["sco.C"])).fit(F, y)
        return np.abs(m.coef_.ravel())
    if method == "joint_rf":
        m = make_model("rf", cfg, seed, trees=cfg["sco.trees"], max_depth=cfg["sco.max_depth"]).fit(F, y)
        return m.feature_importances_
    if method == "joint_xgb":
        m = _fit(make_model("xgboost", cfg, seed, trees=cfg["sco.trees"],
                            max_depth=cfg["sco.max_depth"]), F, y, cfg)
        return np.asarray(m.feature_importances_, float)
    if method == "univariate":
        return np.nan_to_num(f_classif(F, y)[0], nan=0.0)
    raise ValueError(method)


# =============================================================================
# 8. Elimination schemes
# =============================================================================
def run_selection(ctx, seed, rng):
    """Returns (trajectory, gene_order).
    trajectory: list of dicts (level, genes, n_genes_in, n_clusters, n_kept, sec)
    gene_order: indices of the K filtered genes, most important first (genes
    removed later are ranked higher; ties by the score of their cluster)."""
    cfg = ctx.cfg
    scheme = cfg["eli.scheme"]
    min_genes = int(cfg["eli.min_genes"])
    idx = np.arange(ctx.K)
    removed_at = np.full(ctx.K, np.inf)           # step at which a gene was removed
    last_score = np.zeros(ctx.K)                   # score of its cluster at that step
    rank_sum = np.zeros(ctx.K)                     # sum of the dense ranks of its clusters
    rank_n = np.zeros(ctx.K)                       # number of levels at which it was scored
    traj = []
    t0 = time.perf_counter()

    def note(step, clusters, scores, kept_mask):
        dense = stats.rankdata(-np.asarray(scores, float), method="dense")
        for c, s, kept, rk in zip(clusters, scores, kept_mask, dense):
            last_score[c] = s
            rank_sum[c] += rk
            rank_n[c] += 1
            if not kept:
                removed_at[c] = step

    def record(step, level, new_idx, n_in, nc, nk):
        traj.append(dict(step=step, level=level, genes=new_idx, n_genes_in=n_in,
                         n_clusters=nc, n_kept=nk, sec=time.perf_counter() - t0))

    def score_partition(clusters, s):
        reps = [select_reps(ctx, cl, rng) for cl in clusters]
        return score_clusters(ctx, clusters, reps, s)

    if scheme == "schedule":
        sched = parse_schedule(cfg)
        for r, k in enumerate(sched[:-1]):
            k_next = sched[r + 1]
            nc = nk = np.nan
            n_in = len(idx)
            if len(idx) > min_genes and min(k, len(idx)) > k_next:
                clusters = partition(ctx, idx, seed + r, k=k)
                nc = len(clusters)
                if nc > k_next:
                    sc = score_partition(clusters, seed + r)
                    order = np.argsort(-sc, kind="stable")
                    kept = np.zeros(nc, bool)
                    kept[order[:k_next]] = True
                    note(r + 1, clusters, sc, kept)
                    idx = np.sort(np.concatenate([c for c, kp in zip(clusters, kept) if kp]))
                    nk = k_next
            record(r + 1, k_next, idx, n_in, nc, nk)

    elif scheme in ("cluster_fraction", "gene_fraction", "single_step"):
        it = 0
        while len(idx) > min_genes and it < int(cfg["eli.max_iter"]):
            clusters = partition(ctx, idx, seed + it)
            nc = len(clusters)
            if nc < 2:
                break
            sc = score_partition(clusters, seed + it)
            order = np.argsort(-sc, kind="stable")
            if scheme == "single_step":
                n_keep = max(1, int(ceil(float(cfg["eli.single_keep_fraction"]) * nc)))
                n_keep = min(n_keep, nc)
            elif scheme == "cluster_fraction":
                n_elim = min(max(1, int(ceil(float(cfg["eli.cluster_fraction"]) * nc))), nc - 1)
                n_keep = nc - n_elim
            else:
                sizes = np.array([len(clusters[j]) for j in order[::-1]])
                target = float(cfg["eli.gene_fraction"]) * len(idx)
                n_elim = int(np.searchsorted(np.cumsum(sizes), target) + 1)
                n_keep = nc - min(max(1, n_elim), nc - 1)
            kept = np.zeros(nc, bool)
            kept[order[:n_keep]] = True
            it += 1
            note(it, clusters, sc, kept)
            n_in = len(idx)
            idx = np.sort(np.concatenate([c for c, kp in zip(clusters, kept) if kp]))
            record(it, it, idx, n_in, nc, n_keep)
            if scheme == "single_step":
                break

    elif scheme == "intra_prune":
        r_top = int(cfg["eli.prune_top_r"])
        ks = parse_schedule(cfg) if cfg["eli.prune_k"] == "schedule" else None
        it = 0
        while it < (len(ks) if ks is not None else int(cfg["eli.max_iter"])):
            if len(idx) <= max(min_genes, r_top if ks is None else 0):
                if ks is None:
                    break
            clusters = partition(ctx, idx, seed + it, k=ks[it] if ks is not None else None)
            pool = []
            it += 1
            for cl in clusters:
                if len(cl) <= r_top:
                    pool.extend(cl.tolist())
                    continue
                svm = make_model("linear_svm", cfg, seed, C=float(cfg["sco.C"]), fast=True)
                svm.fit(ctx.Z[:, cl], ctx.y)
                w = np.abs(svm.coef_.ravel())
                order = np.argsort(-w, kind="stable")
                pool.extend(cl[order[:r_top]].tolist())
                last_score[cl] = w
                removed_at[cl[order[r_top:]]] = it
            new_idx = np.sort(np.unique(pool))
            n_in = len(idx)
            shrunk = len(new_idx) < len(idx)
            idx = new_idx
            record(it, ks[it - 1] if ks is not None else it, idx, n_in, len(clusters), np.nan)
            if ks is None and not shrunk:
                break
    else:
        raise ValueError(scheme)

    if cfg["out.gene_ranking"] == "cluster_rank" and scheme != "intra_prune" and rank_n.max() > 0:
        mean_rank = np.where(rank_n > 0, rank_sum / np.maximum(rank_n, 1), np.inf)
        order = np.lexsort((-ctx.rel, -removed_at, mean_rank))
    else:
        order = np.lexsort((-ctx.rel, -last_score, -removed_at))
    return traj, order


# =============================================================================
# 9. One split
# =============================================================================
def run_split(X, y, split, cfg):
    sid, rep, fold, tr, te = split
    seed = int(cfg["val.seed"]) + 1000 * sid
    rng = np.random.default_rng([int(cfg["val.seed"]), sid, zlib.crc32(b"rep")])
    if cfg["pre.imbalance"] == "undersample" and cfg["pre.undersample_scope"] == "train_only":
        tr = tr[undersample_idx(y[tr], cfg, np.random.default_rng([int(cfg["val.seed"]), sid, 11]))]
    t0 = time.perf_counter()
    Ztr, Zte, cols = fit_preprocess(X[tr], y[tr], X[te], cfg, seed)
    ctx = Context(Ztr, y[tr], cfg)
    sec_pre = time.perf_counter() - t0
    base = dict(split=sid, repeat=rep, fold=fold, n_train=len(tr), n_test=len(te))

    rows = [dict(base, step=0, level="filter", n_genes=ctx.K, n_genes_in=ctx.K,
                 n_clusters=np.nan, n_kept=np.nan, selection_sec=0.0,
                 **evaluate(Ztr, y[tr], Zte, y[te], np.arange(ctx.K), cfg, seed))]
    traj, order = run_selection(ctx, seed, rng)
    sets = {0: cols}
    for t in traj:
        rows.append(dict(base, step=t["step"], level=str(t["level"]), n_genes=len(t["genes"]),
                         n_genes_in=t["n_genes_in"], n_clusters=t["n_clusters"],
                         n_kept=t["n_kept"], selection_sec=t["sec"],
                         **evaluate(Ztr, y[tr], Zte, y[te], t["genes"], cfg, seed)))
        sets[t["step"]] = cols[t["genes"]]
    return dict(rows=rows, sets=sets, order=cols[order], split=sid, sec_pre=sec_pre)


# =============================================================================
# 10. Summaries
# =============================================================================
def stability(sets, d):
    """Mean pairwise Jaccard index and the estimator of Nogueira et al. (2018).
    sets: list of index arrays, d: total number of genes in the dataset."""
    M = len(sets)
    if M < 2:
        return np.nan, np.nan
    ss = [set(map(int, s)) for s in sets]
    jac = [len(a & b) / len(a | b) for a, b in itertools.combinations(ss, 2) if a | b]
    counts = {}
    for s in ss:
        for g in s:
            counts[g] = counts.get(g, 0) + 1
    p = np.array(list(counts.values()), float) / M
    kbar = float(np.mean([len(s) for s in ss]))
    denom = (kbar / d) * (1 - kbar / d)
    nog = 1 - ((M / (M - 1)) * np.sum(p * (1 - p)) / d) / denom if denom > 0 else np.nan
    return (float(np.mean(jac)) if jac else np.nan), float(nog)


def robust_rank_aggregation(orders, n_total):
    """Robust rank aggregation (Kolde et al., 2012): rho score per item.
    orders: list of arrays of item ids, best first. Items absent from a list
    are treated as missing in that list."""
    ranks = {}
    for o in orders:
        for pos, g in enumerate(o, 1):
            ranks.setdefault(int(g), []).append(pos / n_total)
    out = {}
    for g, r in ranks.items():
        r = np.sort(np.asarray(r))
        n = len(r)
        k = np.arange(1, n + 1)
        out[g] = min(1.0, float(np.min(stats.beta.cdf(r, k, n - k + 1)) * n))
    return out


def summarize(results, gene_names, cfg, n_total_genes):
    levels = pd.DataFrame([r for res in results for r in res["rows"]])
    met = METRICS + ["n_genes", "selection_sec"]
    g = levels.groupby("step", sort=True)
    summary = g[met].agg(["mean", "std"])
    summary.columns = [f"{a}_{b}" for a, b in summary.columns]
    summary.insert(0, "level", g["level"].first())
    summary.insert(1, "n_splits", g.size())
    summary = summary.reset_index()

    n_splits = len(results)
    stab = []
    for step in summary["step"]:
        sets = [res["sets"][step] for res in results if step in res["sets"]]
        jac, nog = stability(sets, n_total_genes)
        stab.append(dict(step=step, jaccard=jac, nogueira=nog))
    summary = summary.merge(pd.DataFrame(stab), on="step")

    last_rows = levels.loc[levels.groupby("split")["step"].idxmax()]
    final = last_rows[met].agg(["mean", "std"]).T.reset_index()
    final.columns = ["metric", "mean", "std"]

    # gene table: frequency in the final gene set, mean rank, RRA
    final_sets = [res["sets"][max(res["sets"])] for res in results]
    freq = {}
    for s in final_sets:
        for gidx in s:
            freq[int(gidx)] = freq.get(int(gidx), 0) + 1
    filt = {}
    pos_sum = {}
    for res in results:
        for pos, gidx in enumerate(res["order"], 1):
            gidx = int(gidx)
            filt[gidx] = filt.get(gidx, 0) + 1
            pos_sum[gidx] = pos_sum.get(gidx, 0) + pos
    lev = {}
    for res in results:
        for st, sset in res["sets"].items():
            if st > 0:
                for gidx in sset:
                    lev[int(gidx)] = lev.get(int(gidx), 0) + 1
    lev_max = max(lev.values()) if lev else 1
    rho = robust_rank_aggregation([res["order"] for res in results], max(len(filt), 1))
    genes = pd.DataFrame(dict(
        gene=[gene_names[i] for i in filt],
        final_set_frequency=[freq.get(i, 0) / n_splits for i in filt],
        level_frequency_score=[lev.get(i, 0) / lev_max for i in filt],
        passed_filter_frequency=[filt[i] / n_splits for i in filt],
        mean_rank=[pos_sum[i] / filt[i] for i in filt],
        rra_score=[rho[i] for i in filt]))
    genes = genes.sort_values(["rra_score", "final_set_frequency", "mean_rank"],
                              ascending=[True, False, True]).reset_index(drop=True)

    per_split = pd.DataFrame([dict(split=res["split"], step=st, n_genes=len(s),
                                   genes=";".join(gene_names[s]))
                              for res in results for st, s in sorted(res["sets"].items())])
    return dict(levels=levels, summary=summary, final=final, genes=genes,
                gene_sets=per_split)


# =============================================================================
# 11. Experiment
# =============================================================================
def run_experiment(X, y, gene_names, cfg, progress=None):
    """Runs the configured experiment.
    progress: optional callable(done, total). Returns a dict of DataFrames
    plus 'info' (run description)."""
    problems = validate(cfg)
    if problems:
        raise ValueError("Invalid configuration:\n- " + "\n- ".join(problems))
    y = np.asarray(y).astype(int)
    if set(np.unique(y)) != {0, 1}:
        raise ValueError("Exactly two classes are required.")
    t0 = time.perf_counter()
    X, loginfo = log2_transform(np.asarray(X, float), cfg["pre.log2"])
    splits = make_splits(y, cfg)
    total = len(splits)
    results = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        n_jobs = int(cfg["val.n_jobs"])
        if n_jobs == 1:
            for i, sp in enumerate(splits, 1):
                results.append(run_split(X, y, sp, cfg))
                if progress:
                    progress(i, total)
        else:
            gen = Parallel(n_jobs=n_jobs, return_as="generator")(
                delayed(run_split)(X, y, sp, cfg) for sp in splits)
            for i, res in enumerate(gen, 1):
                results.append(res)
                if progress:
                    progress(i, total)
    out = summarize(results, np.asarray(gene_names), cfg, X.shape[1])
    out["info"] = dict(loginfo, n_samples=int(X.shape[0]), n_genes=int(X.shape[1]),
                       n_splits=total, pam_backend=PAM_BACKEND,
                       mean_preprocessing_sec=float(np.mean([r["sec_pre"] for r in results])),
                       total_sec=time.perf_counter() - t0)
    return out
