# RCE Toolbox

A graphical tool for recursive cluster elimination (RCE) on two-class gene
expression data. Each step of the procedure (preprocessing, validation,
clustering, cluster representative, cluster scoring, elimination, classifier)
is chosen in the interface. Presets fill in the settings of the RCE variants
listed below.

Version 0.3.0.

## Start

Requirement: Python 3.10 or newer (https://www.python.org/downloads/). On
Windows, tick "Add python.exe to PATH" in the installer.

1. On the GitHub page choose **Code > Download ZIP** and unpack the file
   (Windows: right-click the ZIP > **Extract All**). Do not start the launcher
   from inside the ZIP.
2. Start the launcher in the unpacked folder:
   - Windows: double-click `run_windows.bat`
   - macOS: double-click `run_mac.command` (first time: right-click > Open)
   - Linux: `bash run_linux.sh`
3. The first start installs the packages into the folder `.venv` (a few
   minutes, internet required). Then a browser tab opens with the interface.
   The program runs on your computer; no data leave it.

Manual start: `pip install -r requirements.txt`, then `streamlit run app.py`.

## Interface

The top bar lists the stages of the workflow from left to right: 1 Data,
2 Preprocess, 3 Clustering, 4 Scoring, 5 Evaluation, 6 Run, 7 Results, followed
by Session and Help. Each stage has a left panel (description, preset, summary
of the current method, status of the dataset) and a main area. In the settings
stages the main area has one tab per step with the parameters, a box that
explains the step and a box with tips; the question mark next to a parameter
explains that parameter. The Session page saves, loads and resets the settings.
The Help page contains a quick start, the data format, a glossary of the
results and troubleshooting.

## Data format

One table (CSV, TSV, TXT or XLSX) with one row per sample, one column per gene
and one column with the class label. Columns that are not numeric (sample IDs)
can be ignored in the interface. If the label column has more than two
classes, two of them are chosen in the interface. `examples/example_data.csv`
is a simulated dataset for a first trial.

## Procedure

For every split of the validation scheme:

1. Class imbalance step (optional).
2. On the training samples: missing-gene filter, imputation, gene filter
   (top-N), normalization. The fitted steps are applied to the test samples.
3. Elimination loop: the remaining genes are clustered; each cluster is
   represented and scored; the clusters with the lowest scores are removed.
4. After each level a classifier is trained on the training samples with the
   remaining genes and evaluated on the test samples.

The log2 transform is the only step applied to the whole table; it uses no
labels and estimates no parameters. No level is selected by test performance;
the tool reports every level and the last one.

## Presets

A preset sets steps 3 to 7. Preprocessing and validation are not changed.

| Preset | Settings |
|---|---|
| SVM-RCE | k-means (correlation), each cluster scored by the cross-validated accuracy of a linear SVM on all its genes, cluster schedule. |
| SVM-RCE-CW | k-means (correlation), cluster mean as representative, joint linear SVM weights, cluster schedule. |
| RF-RCE-CW | k-means (correlation), cluster mean as representative, joint random forest importance, random forest classifier. |
| Medoid-SVM-RCE | PAM (Euclidean), medoid gene as representative, joint linear SVM weights, cluster schedule. |
| Medoid-RF-RCE | PAM (Euclidean), medoid gene as representative, joint random forest importance, random forest classifier. |
| Two-level silhouette / medoid / recursive | PAM (correlation), two-level partition with silhouette, medoid gene, joint linear SVM weights, 30% of the genes removed per iteration. |
| Intra-cluster pruning (scheduled / size-based) | PAM (correlation); in every cluster the 3 genes with the largest linear SVM weights are kept. |

## Parameters

### 1. Preprocessing

| Parameter | Options / range | Default |
|---|---|---|
| Log2 transform | Never; Auto (GEO2R rule); Always | Never |
| Max. missing fraction per gene | 0.0 to 1.0 | 1.0 |
| Missing value imputation | Gene median; Gene mean; Zero; KNN (samples) | Gene median |
| KNN neighbours | 1 to 50 | 5 |
| Gene filter | ANOVA F (= t-test squared for two classes); Welch t-test (unequal variances); Mann-Whitney U (Wilcoxon rank-sum); Levene test (difference in variance); Mutual information; Absolute difference of class means (log fold change); Variance (label-free); Median absolute deviation (label-free); No filter | ANOVA F (= t-test squared for two classes) |
| Genes kept by the filter (top-N) | 0 to 100000 | 1000 |
| Normalization | Z-score per gene; Min-max [0, 1] per gene; None | Z-score per gene |
| Class imbalance | No correction; Undersample the majority class; Balanced class weights in the models | Undersample the majority class |
| Undersampling rule | Limit the majority:minority ratio; KNIME workflow rule (2:1 or 1:1) | Limit the majority:minority ratio |
| Max. majority:minority ratio | 1.0 to 20.0 | 2.0 |
| Undersampling applied to | All samples, before the split; Training samples only | All samples, before the split |

### 2. Validation

| Parameter | Options / range | Default |
|---|---|---|
| Validation scheme | Monte Carlo cross-validation (repeated random split); Repeated stratified k-fold | Monte Carlo cross-validation (repeated random split) |
| MCCV iterations | 1 to 1000 | 100 |
| Test fraction | 0.05 to 0.5 | 0.1 |
| Folds | 2 to 20 | 5 |
| Repeats | 1 to 100 | 10 |
| Random seed | 0 to 1000000 | 42 |
| Parallel jobs | -1 to 256 | 1 |

### 3. Clustering

| Parameter | Options / range | Default |
|---|---|---|
| Clustering algorithm | k-means; k-medoids (PAM); Hierarchical (agglomerative) | k-means |
| Distance between genes | Euclidean; 1 - Pearson correlation; 1 - \|Pearson correlation\|; 1 - Spearman correlation | 1 - Pearson correlation |
| k-means restarts | 1 to 100 | 3 |
| Linkage | Average; Complete; Single; Ward (Euclidean only) | Average |
| Number of clusters | Fixed k; k = genes / target cluster size; Two-level, fixed L1 x L2; Two-level, square-root rule; Two-level, silhouette; One level, silhouette | Fixed k |
| k | 2 to 5000 | 50 |
| Target cluster size | 2 to 1000 | 10 |
| Level-1 clusters | 2 to 100 | 5 |
| Level-2 clusters per level-1 cluster | 1 to 100 | 10 |
| Do not split level-1 clusters smaller than | 2 to 1000 | 10 |
| Max. level-1 k searched | 2 to 50 | 10 |
| Do not split level-1 clusters smaller than | 3 to 1000 | 4 |

### 4. Representative

| Parameter | Options / range | Default |
|---|---|---|
| Representative of a cluster | Cluster mean (centroid); Cluster median; First principal component (eigengene); Medoid gene; Most relevant gene (Top-1); Random gene; Medoid + its nearest neighbours (r genes); Medoids of r sub-clusters; Medoid + farthest-point genes (r genes); r most relevant genes (Top-r); mRMR inside the cluster (r genes) | Cluster mean (centroid) |
| r (genes per cluster) | 2 to 50 | 3 |

### 5. Cluster scoring

| Parameter | Options / range | Default |
|---|---|---|
| Cluster scoring | Joint linear SVM, \|weight\|; Joint logistic regression, \|coefficient\|; Joint random forest, importance; Joint XGBoost, importance; Univariate F statistic of the cluster feature; Per-cluster cross-validation (SVM-RCE) | Joint linear SVM, \|weight\| |
| C (SVM / logistic regression) | 0.0001 to 1000.0 | 1.0 |
| Trees (RF / XGBoost) | 10 to 2000 | 100 |
| Max. tree depth (0 = unlimited) | 0 to 100 | 10 |
| Genes used per cluster | All genes of the cluster; Representative gene(s) only | All genes of the cluster |
| Model | Linear SVM; Logistic regression; Random forest; XGBoost; Gaussian naive Bayes | Linear SVM |
| Internal split | Repeated stratified hold-out; Repeated stratified k-fold | Repeated stratified hold-out |
| Internal repeats | 1 to 100 | 10 |
| Internal training fraction | 0.5 to 0.95 | 0.7 |
| Internal folds | 2 to 10 | 3 |
| Weight: accuracy | 0.0 to 1.0 | 1.0 |
| Weight: sensitivity | 0.0 to 1.0 | 0.0 |
| Weight: specificity | 0.0 to 1.0 | 0.0 |
| Weight: precision | 0.0 to 1.0 | 0.0 |
| Weight: F-measure | 0.0 to 1.0 | 0.0 |
| Weight: AUC | 0.0 to 1.0 | 0.0 |

### 6. Elimination

| Parameter | Options / range | Default |
|---|---|---|
| Elimination scheme | Cluster schedule (k = 100, 90, ..., 1); Remove a fraction of the clusters per iteration; Remove clusters until a fraction of the genes is removed; Single step (keep the top clusters once); Intra-cluster pruning (keep the top genes of every cluster) | Cluster schedule (k = 100, 90, ..., 1) |
| Schedule | Linear; Geometric (halving); Custom list | Linear |
| Initial number of clusters (k0) | 2 to 5000 | 100 |
| Reduction ratio of the linear schedule | 0.01 to 0.5 | 0.1 |
| Custom schedule (decreasing, comma-separated) | text | `100,90,80,70,60,50,40,30,20,10,5,2,1` |
| Fraction of clusters removed per iteration | 0.01 to 0.9 | 0.1 |
| Fraction of genes removed per iteration | 0.01 to 0.9 | 0.3 |
| Fraction of clusters kept | 0.01 to 0.99 | 0.1 |
| Clusters during pruning | From the schedule; From the rule in step 3 | From the schedule |
| Genes kept per cluster | 1 to 100 | 3 |
| Stop when the number of genes is at most | 1 to 10000 | 1 |
| Max. iterations | 1 to 10000 | 200 |

### 7. Classifier

| Parameter | Options / range | Default |
|---|---|---|
| Classifier | Linear SVM; RBF SVM; Random forest; Logistic regression; XGBoost; k-nearest neighbours; Gaussian naive Bayes | Linear SVM |
| C | 0.0001 to 1000.0 | 1.0 |
| Trees | 10 to 2000 | 100 |
| Max. tree depth (0 = library default) | 0 to 100 | 0 |
| Learning rate | 0.001 to 1.0 | 0.3 |
| Neighbours | 1 to 100 | 5 |
| Standardize the selected genes before the classifier | yes / no | yes |

### 8. Gene ranking

| Parameter | Options / range | Default |
|---|---|---|
| Ranking of the genes inside one split | Elimination order; Mean cluster rank over the levels | Elimination order |

## Output

Tab "Results" and the ZIP download:

- `summary_by_level.csv`: mean and standard deviation over the splits of AUC,
  accuracy, balanced accuracy, sensitivity, specificity, precision, F1, MCC,
  Cohen's kappa, number of genes and selection time at every level; mean
  pairwise Jaccard index and the stability estimator of Nogueira et al. (2018)
  of the gene sets.
- `summary_last_level.csv`: the same metrics at the last level of each split.
- `results_per_split.csv`: one row per split and level.
- `genes_ranked.csv`: frequency of each gene in the last gene set, the number
  of levels and splits in which the gene is present divided by the largest
  such count, mean rank, and the robust rank aggregation score (Kolde et al.,
  2012) of the per-split gene rankings (ranking rule: step 8).
- `gene_sets_per_split.csv`: the gene set of every split and level.
- `settings.json`: all settings of the run. It can be loaded again in the
  interface ("Load settings").

## Use without the interface

```python
import rce_toolbox as rt
df = rt.load_table("examples/example_data.csv")
X, y, genes, info = rt.prepare_xy(df, "class", positive_class="case", drop_columns=["sample"])
cfg = rt.default_config()
cfg.update(rt.PRESETS["Medoid-SVM-RCE"])
cfg["val.n_iter"] = 10
out = rt.run_experiment(X, y, genes, cfg)
print(out["summary"][["level", "n_genes_mean", "auc_mean"]])
```

## Notes on the implementation

- k-means with the distances "1 - Pearson correlation" and "1 - Spearman
  correlation" is run with scikit-learn on gene profiles that are centred and
  scaled to unit length. This is not the same algorithm as `amap::Kmeans` in R.
- PAM (k-medoids) is implemented in this package: BUILD initialization and
  SWAP until no swap lowers the total distance. It is deterministic. On test
  data it returned the same medoids as the PAM of the Python package
  `kmedoids`; it was not compared with `cluster::pam` in R.
- The Levene filter uses the group mean as centre.
- Random forest scoring uses scikit-learn, not H2O; linear SVM uses
  scikit-learn (`LinearSVC` for scoring, `SVC(kernel="linear")` for the
  classifier), not Weka LibSVM.

## Test

`python tests/test_core.py` runs every preset and every option value once on
the example data.

## Files

`app.py` interface · `rce_toolbox/help_text.py` help texts · `rce_toolbox/params.py` parameters and presets ·
`rce_toolbox/core.py` algorithms · `examples/` example data · `tests/` test ·
`run_*` launchers · `requirements.txt` packages.
