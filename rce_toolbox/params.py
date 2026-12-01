"""Parameter registry of the RCE Toolbox.

Every user-settable parameter is declared once in PARAMS. The registry is the
single source for: default values, the widgets of the interface, the
validation of a configuration and the parameter table of the README.

A configuration is a flat dict {key: value}, e.g. cfg["clu.method"] = "pam".
"""

SECTIONS = [
    ("pre", "1. Preprocessing"),
    ("val", "2. Validation"),
    ("clu", "3. Clustering"),
    ("rep", "4. Representative"),
    ("sco", "5. Cluster scoring"),
    ("eli", "6. Elimination"),
    ("clf", "7. Classifier"),
    ("out", "8. Gene ranking"),
]


def P(key, label, kind, default, help="", options=None, show=None, **kw):
    return dict(key=key, label=label, kind=kind, default=default, help=help,
                options=options, show=show, **kw)


def _is(key, *values):
    return lambda c: c.get(key) in values


def _rep_used(c):
    """The representative rule has no effect with intra-cluster pruning or when
    every cluster is scored by cross-validation on all its genes."""
    if c.get("eli.scheme") == "intra_prune":
        return False
    return not (c.get("sco.method") == "per_cluster_cv" and c.get("sco.cv_genes") == "all")


MULTI_REP = ("medoid_nn", "sub_medoid", "farthest", "top_r", "mrmr")
SCHEDULE_SCHEMES = ("schedule",)

PARAMS = [
    # ------------------------------------------------------------ preprocessing
    P("pre.log2", "Log2 transform", "select", "never",
      "Applied to the whole table before any split. It uses no labels and "
      "estimates no parameters. 'auto' applies the GEO2R rule: log2 if the "
      "99th percentile > 100, or if the range > 50 and the first quartile > 0.",
      options={"never": "Never", "auto": "Auto (GEO2R rule)", "always": "Always"}),
    P("pre.missing_max", "Max. missing fraction per gene", "float", 1.0,
      "Genes whose fraction of missing values in the training samples exceeds "
      "this value are removed. 1.0 keeps all genes.", min=0.0, max=1.0, step=0.05),
    P("pre.impute", "Missing value imputation", "select", "median",
      "Fitted on the training samples of each split and applied to the test samples.",
      options={"median": "Gene median", "mean": "Gene mean", "zero": "Zero",
               "knn": "KNN (samples)"}),
    P("pre.knn_k", "KNN neighbours", "int", 5, min=1, max=50,
      show=_is("pre.impute", "knn")),
    P("pre.filter", "Gene filter", "select", "anova_f",
      "Statistic used to rank the genes on the training samples. The top-N "
      "genes go to the clustering step.",
      options={"anova_f": "ANOVA F (= t-test squared for two classes)",
               "welch_t": "Welch t-test (unequal variances)",
               "mannwhitney": "Mann-Whitney U (Wilcoxon rank-sum)",
               "levene": "Levene test (difference in variance)",
               "mutual_info": "Mutual information",
               "fold_change": "Absolute difference of class means (log fold change)",
               "variance": "Variance (label-free)",
               "mad": "Median absolute deviation (label-free)",
               "none": "No filter"}),
    P("pre.filter_top_k", "Genes kept by the filter (top-N)", "int", 1000,
      "0 keeps all genes.", min=0, max=100000, step=100,
      show=lambda c: c.get("pre.filter") != "none"),
    P("pre.normalize", "Normalization", "select", "zscore",
      "Fitted on the training samples of each split.",
      options={"zscore": "Z-score per gene", "minmax": "Min-max [0, 1] per gene",
               "none": "None"}),
    P("pre.imbalance", "Class imbalance", "select", "undersample",
      options={"none": "No correction",
               "undersample": "Undersample the majority class",
               "class_weight": "Balanced class weights in the models"}),
    P("pre.undersample_rule", "Undersampling rule", "select", "max_ratio",
      "'KNIME rule': if majority > 2 x minority, the majority class is cut to "
      "2 x minority; otherwise it is cut to the size of the minority class.",
      options={"max_ratio": "Limit the majority:minority ratio",
               "knime": "KNIME workflow rule (2:1 or 1:1)"},
      show=_is("pre.imbalance", "undersample")),
    P("pre.max_ratio", "Max. majority:minority ratio", "float", 2.0,
      min=1.0, max=20.0, step=0.5,
      show=lambda c: c.get("pre.imbalance") == "undersample"
      and c.get("pre.undersample_rule") == "max_ratio"),
    P("pre.undersample_scope", "Undersampling applied to", "select", "before_split",
      "'Before the split': a new random subsample of the whole dataset is drawn "
      "in every iteration and then split, so the test samples have the same "
      "class ratio. 'Training samples only': the test samples keep the "
      "original class ratio.",
      options={"before_split": "All samples, before the split",
               "train_only": "Training samples only"},
      show=_is("pre.imbalance", "undersample")),

    # --------------------------------------------------------------- validation
    P("val.scheme", "Validation scheme", "select", "mccv",
      options={"mccv": "Monte Carlo cross-validation (repeated random split)",
               "repeated_kfold": "Repeated stratified k-fold"}),
    P("val.n_iter", "MCCV iterations", "int", 100, min=1, max=1000,
      show=_is("val.scheme", "mccv")),
    P("val.test_size", "Test fraction", "float", 0.1, min=0.05, max=0.5, step=0.05,
      show=_is("val.scheme", "mccv")),
    P("val.n_folds", "Folds", "int", 5, min=2, max=20,
      show=_is("val.scheme", "repeated_kfold")),
    P("val.n_repeats", "Repeats", "int", 10, min=1, max=100,
      show=_is("val.scheme", "repeated_kfold")),
    P("val.seed", "Random seed", "int", 42, min=0, max=10**6),
    P("val.n_jobs", "Parallel jobs", "int", 1,
      "Number of splits run in parallel. -1 uses all CPU cores.", min=-1, max=256),

    # --------------------------------------------------------------- clustering
    P("clu.method", "Clustering algorithm", "select", "kmeans",
      options={"kmeans": "k-means", "pam": "k-medoids (PAM)",
               "hierarchical": "Hierarchical (agglomerative)"}),
    P("clu.distance", "Distance between genes", "select", "correlation",
      "k-means with 'correlation' or 'Spearman' runs on gene profiles that are "
      "centred and scaled to unit length, where squared Euclidean distance "
      "equals 2 x (1 - correlation) between genes.",
      options={"euclidean": "Euclidean", "correlation": "1 - Pearson correlation",
               "abs_correlation": "1 - |Pearson correlation|",
               "spearman": "1 - Spearman correlation"}),
    P("clu.kmeans_n_init", "k-means restarts", "int", 3, min=1, max=100,
      show=_is("clu.method", "kmeans")),
    P("clu.linkage", "Linkage", "select", "average",
      options={"average": "Average", "complete": "Complete", "single": "Single",
               "ward": "Ward (Euclidean only)"},
      show=_is("clu.method", "hierarchical")),
    P("clu.k_rule", "Number of clusters", "select", "fixed_k",
      "Not used by the scheme 'Cluster schedule', where the schedule gives the "
      "number of clusters.",
      options={"fixed_k": "Fixed k",
               "size_based": "k = genes / target cluster size",
               "two_level_fixed": "Two-level, fixed L1 x L2",
               "two_level_sqrt": "Two-level, square-root rule",
               "two_level_silhouette": "Two-level, silhouette",
               "flat_silhouette": "One level, silhouette"},
      show=lambda c: c.get("eli.scheme") != "schedule"
      and not (c.get("eli.scheme") == "intra_prune" and c.get("eli.prune_k") == "schedule")),
    P("clu.fixed_k", "k", "int", 50, min=2, max=5000,
      show=lambda c: c.get("clu.k_rule") == "fixed_k" and c.get("eli.scheme") != "schedule"),
    P("clu.cluster_size", "Target cluster size", "int", 10, min=2, max=1000,
      show=lambda c: c.get("clu.k_rule") == "size_based" and c.get("eli.scheme") != "schedule"),
    P("clu.l1", "Level-1 clusters", "int", 5, min=2, max=100,
      show=lambda c: c.get("clu.k_rule") in ("two_level_fixed", "two_level_sqrt")
      and c.get("eli.scheme") != "schedule"),
    P("clu.l2", "Level-2 clusters per level-1 cluster", "int", 10, min=1, max=100,
      show=lambda c: c.get("clu.k_rule") == "two_level_fixed" and c.get("eli.scheme") != "schedule"),
    P("clu.sqrt_min_genes", "Do not split level-1 clusters smaller than", "int", 10,
      min=2, max=1000,
      show=lambda c: c.get("clu.k_rule") == "two_level_sqrt" and c.get("eli.scheme") != "schedule"),
    P("clu.sil_l1_max", "Max. level-1 k searched", "int", 10, min=2, max=50,
      show=lambda c: c.get("clu.k_rule") == "two_level_silhouette"
      and c.get("eli.scheme") != "schedule"),
    P("clu.sil_l2_min_genes", "Do not split level-1 clusters smaller than", "int", 4,
      min=3, max=1000,
      show=lambda c: c.get("clu.k_rule") == "two_level_silhouette"
      and c.get("eli.scheme") != "schedule"),

    # ----------------------------------------------------------- representative
    P("rep.rule", "Representative of a cluster", "select", "mean",
      "The cluster enters the scoring model as one feature: the mean of the "
      "normalized values of its representative gene(s). 'Relevance' is the "
      "absolute point-biserial correlation of a gene with the class label on "
      "the training samples.",
      options={"mean": "Cluster mean (centroid)",
               "median": "Cluster median",
               "pc1": "First principal component (eigengene)",
               "medoid": "Medoid gene",
               "top1": "Most relevant gene (Top-1)",
               "random": "Random gene",
               "medoid_nn": "Medoid + its nearest neighbours (r genes)",
               "sub_medoid": "Medoids of r sub-clusters",
               "farthest": "Medoid + farthest-point genes (r genes)",
               "top_r": "r most relevant genes (Top-r)",
               "mrmr": "mRMR inside the cluster (r genes)"},
      show=lambda c: _rep_used(c)),
    P("rep.r", "r (genes per cluster)", "int", 3, min=2, max=50,
      show=lambda c: c.get("rep.rule") in MULTI_REP and _rep_used(c)),

    # ------------------------------------------------------------------ scoring
    P("sco.method", "Cluster scoring", "select", "joint_svm",
      "Joint models are trained once on all cluster features together. "
      "'Per-cluster cross-validation' trains one model per cluster and scores "
      "the cluster by its cross-validated performance inside the training samples.",
      options={"joint_svm": "Joint linear SVM, |weight|",
               "joint_lr": "Joint logistic regression, |coefficient|",
               "joint_rf": "Joint random forest, importance",
               "joint_xgb": "Joint XGBoost, importance",
               "univariate": "Univariate F statistic of the cluster feature",
               "per_cluster_cv": "Per-cluster cross-validation (SVM-RCE)"},
      show=lambda c: c.get("eli.scheme") != "intra_prune"),
    P("sco.C", "C (SVM / logistic regression)", "float", 1.0, min=0.0001, max=1000.0,
      step=0.1, fmt="%.4f",
      show=lambda c: c.get("eli.scheme") == "intra_prune"
      or c.get("sco.method") in ("joint_svm", "joint_lr", "per_cluster_cv")),
    P("sco.trees", "Trees (RF / XGBoost)", "int", 100, min=10, max=2000, step=10,
      show=lambda c: c.get("eli.scheme") != "intra_prune" and (
          c.get("sco.method") in ("joint_rf", "joint_xgb")
          or (c.get("sco.method") == "per_cluster_cv"
              and c.get("sco.cv_classifier") in ("rf", "xgboost")))),
    P("sco.max_depth", "Max. tree depth (0 = unlimited)", "int", 10, min=0, max=100,
      show=lambda c: c.get("eli.scheme") != "intra_prune" and (
          c.get("sco.method") in ("joint_rf", "joint_xgb")
          or (c.get("sco.method") == "per_cluster_cv"
              and c.get("sco.cv_classifier") in ("rf", "xgboost")))),
    P("sco.cv_genes", "Genes used per cluster", "select", "all",
      options={"all": "All genes of the cluster",
               "representatives": "Representative gene(s) only"},
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("eli.scheme") != "intra_prune"),
    P("sco.cv_classifier", "Model", "select", "linear_svm",
      options={"linear_svm": "Linear SVM", "lr": "Logistic regression",
               "rf": "Random forest", "xgboost": "XGBoost",
               "naive_bayes": "Gaussian naive Bayes"},
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("eli.scheme") != "intra_prune"),
    P("sco.cv_split", "Internal split", "select", "holdout",
      options={"holdout": "Repeated stratified hold-out",
               "kfold": "Repeated stratified k-fold"},
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("eli.scheme") != "intra_prune"),
    P("sco.cv_repeats", "Internal repeats", "int", 10, min=1, max=100,
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("eli.scheme") != "intra_prune"),
    P("sco.cv_train_fraction", "Internal training fraction", "float", 0.7,
      min=0.5, max=0.95, step=0.05,
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("sco.cv_split") == "holdout"
      and c.get("eli.scheme") != "intra_prune"),
    P("sco.cv_folds", "Internal folds", "int", 3, min=2, max=10,
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("sco.cv_split") == "kfold"
      and c.get("eli.scheme") != "intra_prune"),
] + [
    P(f"sco.w_{m}", f"Weight: {lab}", "float", d, min=0.0, max=1.0, step=0.1,
      help="Cluster score = weighted sum of the internal metrics." if m == "acc" else "",
      show=lambda c: c.get("sco.method") == "per_cluster_cv" and c.get("eli.scheme") != "intra_prune")
    for m, lab, d in [("acc", "accuracy", 1.0), ("sens", "sensitivity", 0.0),
                      ("spec", "specificity", 0.0), ("prec", "precision", 0.0),
                      ("f1", "F-measure", 0.0), ("auc", "AUC", 0.0)]
] + [
    # -------------------------------------------------------------- elimination
    P("eli.scheme", "Elimination scheme", "select", "schedule",
      options={"schedule": "Cluster schedule (k = 100, 90, ..., 1)",
               "cluster_fraction": "Remove a fraction of the clusters per iteration",
               "gene_fraction": "Remove clusters until a fraction of the genes is removed",
               "single_step": "Single step (keep the top clusters once)",
               "intra_prune": "Intra-cluster pruning (keep the top genes of every cluster)"}),
    P("eli.schedule_type", "Schedule", "select", "linear",
      "Linear: k0 is reduced by (reduction ratio x k0) per level, then 10, 5, 2, 1. Geometric: k is "
      "halved at every level. At each level the genes are clustered into k "
      "clusters and the clusters with the highest scores, as many as the next "
      "value of the schedule, are kept.",
      options={"linear": "Linear", "geometric": "Geometric (halving)",
               "custom": "Custom list"},
      show=lambda c: c.get("eli.scheme") == "schedule"
      or (c.get("eli.scheme") == "intra_prune" and c.get("eli.prune_k") == "schedule")),
    P("eli.k0", "Initial number of clusters (k0)", "int", 100, min=2, max=5000,
      show=lambda c: (c.get("eli.scheme") == "schedule"
                      or (c.get("eli.scheme") == "intra_prune" and c.get("eli.prune_k") == "schedule"))
      and c.get("eli.schedule_type") != "custom"),
    P("eli.reduction_ratio", "Reduction ratio of the linear schedule", "float", 0.1,
      "Step of the linear schedule as a fraction of k0. With k0 = 100 and 0.1 "
      "the schedule is 100, 90, ..., 10, 5, 2, 1.", min=0.01, max=0.5, step=0.05,
      show=lambda c: (c.get("eli.scheme") == "schedule"
                      or (c.get("eli.scheme") == "intra_prune" and c.get("eli.prune_k") == "schedule"))
      and c.get("eli.schedule_type") == "linear"),
    P("eli.custom_schedule", "Custom schedule (decreasing, comma-separated)", "text",
      "100,90,80,70,60,50,40,30,20,10,5,2,1",
      show=lambda c: (c.get("eli.scheme") == "schedule"
                      or (c.get("eli.scheme") == "intra_prune" and c.get("eli.prune_k") == "schedule"))
      and c.get("eli.schedule_type") == "custom"),
    P("eli.cluster_fraction", "Fraction of clusters removed per iteration", "float", 0.1,
      min=0.01, max=0.9, step=0.05, show=_is("eli.scheme", "cluster_fraction")),
    P("eli.gene_fraction", "Fraction of genes removed per iteration", "float", 0.3,
      min=0.01, max=0.9, step=0.05, show=_is("eli.scheme", "gene_fraction")),
    P("eli.single_keep_fraction", "Fraction of clusters kept", "float", 0.1,
      min=0.01, max=0.99, step=0.05, show=_is("eli.scheme", "single_step")),
    P("eli.prune_k", "Clusters during pruning", "select", "schedule",
      "'From the schedule': one pruning pass per schedule value. 'From the "
      "rule on the Clustering tab': pruning is repeated until the gene set stops shrinking.",
      options={"schedule": "From the schedule", "rule": "From the rule on the Clustering tab"},
      show=_is("eli.scheme", "intra_prune")),
    P("eli.prune_top_r", "Genes kept per cluster", "int", 3,
      "Genes are ranked inside each cluster by the |weight| of a linear SVM "
      "trained on the genes of that cluster.", min=1, max=100,
      show=_is("eli.scheme", "intra_prune")),
    P("eli.min_genes", "Stop when the number of genes is at most", "int", 1,
      "No further elimination is made once the gene set is this small.",
      min=1, max=10000),
    P("eli.max_iter", "Max. iterations", "int", 200, min=1, max=10000,
      show=_is("eli.scheme", "cluster_fraction", "gene_fraction", "intra_prune")),

    # --------------------------------------------------------------- classifier
    P("clf.model", "Classifier", "select", "linear_svm",
      "Trained on the training samples with the genes that remain at each "
      "level and evaluated on the test samples.",
      options={"linear_svm": "Linear SVM", "rbf_svm": "RBF SVM",
               "rf": "Random forest", "lr": "Logistic regression",
               "xgboost": "XGBoost", "knn": "k-nearest neighbours",
               "naive_bayes": "Gaussian naive Bayes"}),
    P("clf.C", "C", "float", 1.0, min=0.0001, max=1000.0, step=0.1, fmt="%.4f",
      show=_is("clf.model", "linear_svm", "rbf_svm", "lr")),
    P("clf.trees", "Trees", "int", 100, min=10, max=2000, step=10,
      show=_is("clf.model", "rf", "xgboost")),
    P("clf.max_depth", "Max. tree depth (0 = library default)", "int", 0, min=0, max=100,
      show=_is("clf.model", "rf", "xgboost")),
    P("clf.learning_rate", "Learning rate", "float", 0.3, min=0.001, max=1.0, step=0.05,
      fmt="%.3f", show=_is("clf.model", "xgboost")),
    P("clf.knn_k", "Neighbours", "int", 5, min=1, max=100, show=_is("clf.model", "knn")),
    P("clf.scale", "Standardize the selected genes before the classifier", "bool", True,
      "Z-score fitted on the training samples."),

    # ------------------------------------------------------------- gene ranking
    P("out.gene_ranking", "Ranking of the genes inside one split", "select", "elimination_order",
      "The per-split rankings are combined over the splits by robust rank "
      "aggregation. 'Elimination order': a gene removed at a later level ranks "
      "higher; ties are broken by the score of its cluster. 'Mean cluster "
      "rank': at every level each gene receives the rank of its cluster "
      "(1 = highest score, equal scores share a rank); the gene is ranked by "
      "the mean of these ranks over the levels at which it was present. With "
      "intra-cluster pruning only the elimination order is available.",
      options={"elimination_order": "Elimination order",
               "cluster_rank": "Mean cluster rank over the levels"}),
]

BY_KEY = {p["key"]: p for p in PARAMS}


def default_config():
    return {p["key"]: p["default"] for p in PARAMS}


def visible(p, cfg):
    return p["show"] is None or bool(p["show"](cfg))


# ---------------------------------------------------------------------------
# Presets. A preset sets the steps that define a published variant (clustering,
# representative, scoring, elimination, classifier). Preprocessing and
# validation are left as they are.
# ---------------------------------------------------------------------------
_SCHED = {"eli.scheme": "schedule", "eli.schedule_type": "linear", "eli.k0": 100,
          "eli.reduction_ratio": 0.1}

PRESETS = {
    "Custom": {},
    "SVM-RCE": dict(_SCHED, **{
        "clu.method": "kmeans", "clu.distance": "correlation", "clu.kmeans_n_init": 20,
        "sco.method": "per_cluster_cv", "sco.cv_genes": "all",
        "sco.cv_classifier": "linear_svm", "sco.cv_split": "holdout",
        "sco.cv_repeats": 10, "sco.cv_train_fraction": 0.7, "sco.C": 1.0,
        "sco.w_acc": 1.0, "sco.w_sens": 0.0, "sco.w_spec": 0.0, "sco.w_prec": 0.0,
        "sco.w_f1": 0.0, "sco.w_auc": 0.0,
        "clf.model": "linear_svm", "clf.C": 1.0}),
    "SVM-RCE-CW": dict(_SCHED, **{
        "clu.method": "kmeans", "clu.distance": "correlation", "clu.kmeans_n_init": 1,
        "rep.rule": "mean", "sco.method": "joint_svm", "sco.C": 1.0,
        "clf.model": "linear_svm", "clf.C": 1.0}),
    "RF-RCE-CW": dict(_SCHED, **{
        "clu.method": "kmeans", "clu.distance": "correlation", "clu.kmeans_n_init": 1,
        "rep.rule": "mean", "sco.method": "joint_rf", "sco.trees": 100, "sco.max_depth": 10,
        "clf.model": "rf", "clf.trees": 10, "clf.max_depth": 0}),
    "Medoid-SVM-RCE": dict(_SCHED, **{
        "clu.method": "pam", "clu.distance": "euclidean",
        "rep.rule": "medoid", "sco.method": "joint_svm", "sco.C": 1.0,
        "clf.model": "linear_svm", "clf.C": 1.0}),
    "Medoid-RF-RCE": dict(_SCHED, **{
        "clu.method": "pam", "clu.distance": "euclidean",
        "rep.rule": "medoid", "sco.method": "joint_rf", "sco.trees": 100, "sco.max_depth": 10,
        "clf.model": "rf", "clf.trees": 10, "clf.max_depth": 0}),
    "Two-level silhouette / medoid / recursive": {
        "clu.method": "pam", "clu.distance": "correlation",
        "clu.k_rule": "two_level_silhouette", "clu.sil_l1_max": 10, "clu.sil_l2_min_genes": 4,
        "rep.rule": "medoid", "sco.method": "joint_svm", "sco.C": 1.0,
        "eli.scheme": "gene_fraction", "eli.gene_fraction": 0.3, "eli.min_genes": 2,
        "clf.model": "linear_svm", "clf.C": 1.0},
    "Intra-cluster pruning (scheduled)": {
        "clu.method": "pam", "clu.distance": "correlation",
        "eli.scheme": "intra_prune", "eli.prune_k": "schedule",
        "eli.schedule_type": "custom",
        "eli.custom_schedule": "100,90,80,70,60,50,40,30,20,10,5,2",
        "eli.prune_top_r": 3, "sco.C": 1.0, "clf.model": "linear_svm", "clf.C": 1.0},
    "Intra-cluster pruning (size-based)": {
        "clu.method": "pam", "clu.distance": "correlation",
        "clu.k_rule": "size_based", "clu.cluster_size": 10,
        "eli.scheme": "intra_prune", "eli.prune_k": "rule", "eli.prune_top_r": 3,
        "sco.C": 1.0, "clf.model": "linear_svm", "clf.C": 1.0},
}

PRESET_NOTES = {
    "SVM-RCE": "k-means (correlation), each cluster scored by the cross-validated "
               "accuracy of a linear SVM on all its genes, cluster schedule.",
    "SVM-RCE-CW": "k-means (correlation), cluster mean as representative, joint "
                  "linear SVM weights, cluster schedule.",
    "RF-RCE-CW": "k-means (correlation), cluster mean as representative, joint "
                 "random forest importance, random forest classifier.",
    "Medoid-SVM-RCE": "PAM (Euclidean), medoid gene as representative, joint "
                      "linear SVM weights, cluster schedule.",
    "Medoid-RF-RCE": "PAM (Euclidean), medoid gene as representative, joint random "
                     "forest importance, random forest classifier.",
}


def parse_schedule(cfg):
    """Decreasing list of cluster numbers given by the schedule parameters."""
    kind = cfg["eli.schedule_type"]
    if kind == "custom":
        try:
            seq = [int(float(t)) for t in str(cfg["eli.custom_schedule"]).replace(";", ",").split(",")
                   if t.strip()]
        except ValueError:
            raise ValueError("Custom schedule: use integers separated by commas.")
        if len(seq) < 2 or any(a <= b for a, b in zip(seq, seq[1:])) or seq[-1] < 1:
            raise ValueError("Custom schedule: at least two strictly decreasing "
                             "positive integers are required.")
        return seq
    k0 = int(cfg["eli.k0"])
    if kind == "linear":
        step = max(int(round(k0 * float(cfg["eli.reduction_ratio"]))), 1)
        seq = list(range(k0, step - 1, -step))
        seq += [k for k in (10, 5, 2, 1) if k < seq[-1]]
    else:
        seq = [k0]
        while seq[-1] > 1:
            seq.append(max(seq[-1] // 2, 1))
    if seq[-1] != 1:
        seq.append(1)
    return seq


def validate(cfg):
    """Returns a list of messages; an empty list means the configuration is valid."""
    err = []
    for p in PARAMS:
        if p["key"] not in cfg:
            err.append(f"Missing parameter: {p['key']}")
        elif p["kind"] == "select" and cfg[p["key"]] not in p["options"]:
            err.append(f"{p['label']}: unknown value '{cfg[p['key']]}'")
    if err:
        return err
    if cfg["clu.method"] == "kmeans" and cfg["clu.distance"] == "abs_correlation":
        err.append("k-means cannot use 1 - |correlation|. Choose PAM or hierarchical "
                   "clustering, or another distance.")
    if cfg["clu.method"] == "hierarchical" and cfg["clu.linkage"] == "ward" \
            and cfg["clu.distance"] not in ("euclidean", "correlation", "spearman"):
        err.append("Ward linkage cannot use 1 - |correlation|.")
    uses_schedule = cfg["eli.scheme"] == "schedule" or (
        cfg["eli.scheme"] == "intra_prune" and cfg["eli.prune_k"] == "schedule")
    if uses_schedule:
        try:
            parse_schedule(cfg)
        except ValueError as e:
            err.append(str(e))
    if cfg["eli.scheme"] != "intra_prune" and cfg["sco.method"] == "per_cluster_cv":
        w = sum(float(cfg[f"sco.w_{m}"]) for m in ("acc", "sens", "spec", "prec", "f1", "auc"))
        if w <= 0:
            err.append("Per-cluster cross-validation: at least one metric weight must be > 0.")
    if cfg["clf.model"] == "xgboost" or (cfg["eli.scheme"] != "intra_prune" and (
            cfg["sco.method"] == "joint_xgb" or (cfg["sco.method"] == "per_cluster_cv"
                                                 and cfg["sco.cv_classifier"] == "xgboost"))):
        try:
            import xgboost  # noqa: F401
        except Exception:
            err.append("XGBoost is selected but the package 'xgboost' is not installed "
                       "(pip install xgboost).")
    return err
