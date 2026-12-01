"""Help texts of the interface: what each step does and practical tips."""

STEP_HELP = {
    "pre": dict(
        what="Prepares the gene expression values before clustering. Every step except the "
             "log2 transform is fitted on the training samples of a split and then applied to "
             "its test samples, so the test samples do not influence the selection.",
        tips=[
            "Order of the steps: missing-gene filter, imputation, gene filter, normalization.",
            "The gene filter reduces the genes to the top-N before clustering. 1000 is the value "
            "used in the published RCE studies. A larger N increases the run time of clustering.",
            "ANOVA F, Welch t and Mann-Whitney U rank genes by the difference between the two "
            "classes. Levene ranks by the difference in variance. Variance and MAD do not use "
            "the class label.",
            "Use the log2 transform only if the values are not already on a log scale. "
            "'Auto' applies the rule used by GEO2R.",
            "Undersampling removes samples of the larger class at random in every iteration. "
            "With the default (2:1) a dataset whose ratio is already below 2:1 is not changed.",
        ]),
    "val": dict(
        what="Defines how the samples are split into training and test sets. The whole "
             "procedure, including preprocessing and gene selection, is repeated on every split.",
        tips=[
            "Monte Carlo cross-validation draws a new random split in every iteration. The "
            "published RCE studies use 100 iterations with 10% test samples.",
            "For a first trial use 5 to 10 iterations; the run time grows in proportion to the "
            "number of splits.",
            "With fewer than about 30 samples a 10% test set has 2 or 3 samples and the AUC of "
            "one split takes only a few values. Repeated k-fold with 3 to 5 folds gives larger "
            "test sets.",
            "The same seed gives the same splits, so two methods run with the same seed are "
            "compared on identical training and test sets.",
            "'Parallel jobs' runs several splits at the same time; -1 uses all CPU cores.",
        ]),
    "clu": dict(
        what="Groups the genes that passed the filter into clusters, using the training "
             "samples only. Genes with similar expression profiles fall into the same cluster.",
        tips=[
            "With z-score normalization, Euclidean and Pearson correlation distance order gene "
            "pairs in the same way.",
            "1 - |correlation| puts positively and negatively correlated genes in the same cluster. "
            "It is available for PAM and hierarchical clustering, not for k-means.",
            "k-means depends on its random start; more restarts give more stable clusters and "
            "take longer. PAM in this toolbox is deterministic.",
            "With the elimination scheme 'Cluster schedule' the number of clusters comes from "
            "the schedule and the rules for the number of clusters on this tab are not used.",
        ]),
    "rep": dict(
        what="Summarizes each cluster as one feature for the scoring model.",
        tips=[
            "'Cluster mean' is the representative of SVM-RCE-CW and RF-RCE-CW; 'Medoid gene' is "
            "the representative of Medoid-SVM-RCE and Medoid-RF-RCE.",
            "Mean, median and first principal component combine all genes of the cluster. The "
            "other rules pick one gene or a few genes that exist in the data.",
            "This step has no effect when clusters are scored by cross-validation on all their "
            "genes (SVM-RCE) or when intra-cluster pruning is selected.",
        ]),
    "sco": dict(
        what="Gives every cluster a score. Clusters with the lowest scores are eliminated.",
        tips=[
            "Joint models are trained once per level on all cluster features together, so the "
            "score of a cluster is adjusted for the other clusters.",
            "'Per-cluster cross-validation' is the scoring of the original SVM-RCE: one model "
            "per cluster and repetition. It is the slowest option; its run time grows with the "
            "number of clusters and the internal repeats.",
            "The metric weights define the score of per-cluster cross-validation as a weighted "
            "sum, as in SVM-RCE-R. Accuracy alone (weight 1) is the original SVM-RCE score.",
        ]),
    "eli": dict(
        what="Controls how many clusters are removed at each iteration and when the procedure "
             "stops.",
        tips=[
            "The linear schedule with k0 = 100 and reduction ratio 0.1 is the schedule of the "
            "published variants: 100, 90, ..., 10, 5, 2, 1.",
            "The geometric schedule halves the number of clusters and needs fewer levels.",
            "The last level of a schedule that ends in 1 keeps the genes of one cluster. "
            "Performance usually changes along the schedule; read the table by level in the "
            "results, not only the last level.",
            "'Stop when the number of genes is at most' prevents further elimination once the "
            "gene set is small.",
        ]),
    "clf": dict(
        what="The model that measures how well the remaining genes classify the test samples "
             "at every level. It does not influence which genes are selected.",
        tips=[
            "Linear SVM is the classifier of SVM-RCE, SVM-RCE-CW and Medoid-SVM-RCE; random "
            "forest is the classifier of the RF variants.",
            "The classifier is trained on the training samples only and evaluated once on the "
            "test samples of the split.",
        ]),
    "out": dict(
        what="Defines how the genes are ordered in the output gene table. It does not change "
             "which genes are selected or the performance results.",
        tips=[
            "The per-split rankings are combined with robust rank aggregation. A small score "
            "means the gene was ranked high in many splits.",
        ]),
}

QUICK_START = [
    ("Load a dataset", "Stage 'Data': upload a table with one row per sample, one column per "
                       "gene and one column with the class label. Choose the label column and "
                       "the two classes."),
    ("Choose a method", "Pick a preset in the left panel (for example SVM-RCE-CW or "
                        "Medoid-SVM-RCE). The preset fills in clustering, representative, "
                        "scoring, elimination and classifier."),
    ("Adjust the steps", "Stages 'Preprocess', 'Clustering', 'Scoring' and 'Evaluation': change "
                         "any parameter. Each tab has a box that explains the step and gives "
                         "tips; the question mark next to a parameter explains it."),
    ("Run", "Stage 'Run': check the settings and start. For a first trial set the MCCV "
            "iterations to 5 or 10."),
    ("Read and save the results", "Stage 'Results': performance by level, selected genes and "
                                  "stability. Download everything as one ZIP. The settings file "
                                  "in the ZIP reproduces the run."),
]

GLOSSARY = [
    ("Level", "One step of the elimination. With a cluster schedule the level is the number "
              "of clusters kept at that step. Level 'filter' is the gene set after the gene "
              "filter, before any elimination."),
    ("AUC", "Area under the ROC curve on the test samples. 0.5 corresponds to random "
            "classification, 1.0 to perfect ranking of the two classes."),
    ("Accuracy / balanced accuracy", "Fraction of correct test predictions; balanced accuracy "
                                     "is the mean of sensitivity and specificity."),
    ("Sensitivity / specificity", "Fraction of positive / negative test samples that are "
                                  "classified correctly."),
    ("MCC, Cohen's kappa", "Agreement measures between predictions and labels that account "
                           "for class imbalance; 0 is chance level, 1 is perfect agreement."),
    ("Mean ± SD", "Mean and standard deviation over the splits."),
    ("Stability (Nogueira)", "Agreement of the gene sets selected in different splits. 1 means "
                             "the same genes in every split; values near 0 mean the gene sets "
                             "overlap no more than expected by chance."),
    ("Jaccard", "Mean overlap of the gene sets of two splits: shared genes divided by all "
                "genes of the two sets."),
    ("Final-set frequency", "Fraction of splits in which a gene is in the last gene set."),
    ("RRA score", "Robust rank aggregation of the per-split gene rankings; smaller means "
                  "ranked high more consistently."),
    ("Selection time", "Time of clustering, scoring and elimination up to that level, "
                       "per split, without the evaluation classifier."),
]

TROUBLESHOOTING = [
    ("The launcher says that Python was not found.",
     "Install Python 3.10 or newer from python.org and tick 'Add python.exe to PATH' in the "
     "installer, then start the launcher again."),
    ("The launcher says that the other files were not found.",
     "The launcher was started inside the ZIP file. Extract the ZIP first (Windows: right-click "
     "> Extract All) and start the launcher in the extracted folder."),
    ("The label column is not detected.",
     "Choose it in the stage 'Data'. The label column must contain exactly the class names; "
     "if it has more than two classes, choose the two to compare."),
    ("Genes are in rows in my file.",
     "Tick 'Genes are in rows' in the stage 'Data'. The first column is then used as gene names."),
    ("The run is slow.",
     "Reduce the MCCV iterations for a trial, reduce the number of filtered genes, set "
     "'Parallel jobs' to -1, or avoid per-cluster cross-validation, which trains one model per "
     "cluster and repetition."),
    ("AUC is shown as 'nan' for some splits.",
     "The test set of that split contained one class only. Use a larger test fraction or "
     "k-fold cross-validation."),
    ("I want to repeat a run.",
     "Load the settings.json file of the result ZIP on the page 'Session' ('Load settings'), load "
     "the same dataset and press Run. The same seed gives the same splits."),
]
