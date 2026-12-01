"""Graphical interface of the RCE Toolbox.  Start with:  streamlit run app.py"""
import io
import json
import os
import zipfile

import pandas as pd
import streamlit as st

import rce_toolbox as rt
from rce_toolbox.core import METRICS
from rce_toolbox.help_text import GLOSSARY, QUICK_START, STEP_HELP, TROUBLESHOOTING

st.set_page_config(page_title="RCE Toolbox", layout="wide", initial_sidebar_state="expanded")
HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "examples", "example_data.csv")
REPO_URL = "https://github.com/Nurten-Bulut/RCE-Toolbox"

STEP_PAGES = [title for _, title in rt.SECTIONS]
PAGES = ["Home", "Data"] + STEP_PAGES + ["Run", "Results", "Help"]
PREFIX_OF = {title: prefix for prefix, title in rt.SECTIONS}
DATA_KEYS = {"data.transpose": False, "data.label": None, "data.pos": None, "data.neg": None,
             "data.drop": None}

st.markdown("""
<style>
.block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1250px;}
.rce-header {background: #1B4F72; color: #FFFFFF; padding: 0.9rem 1.3rem; border-radius: 6px;
             margin-bottom: 1.1rem; display: flex; justify-content: space-between;
             align-items: baseline; flex-wrap: wrap;}
.rce-header .name {font-size: 1.45rem; font-weight: 600; letter-spacing: 0.01em;}
.rce-header .sub {font-size: 0.9rem; opacity: 0.85;}
.rce-step {font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.08em; color: #5D6D7E;
           margin-bottom: -0.6rem;}
.rce-kv {font-size: 0.85rem; line-height: 1.5; color: #34495E;}
.rce-kv b {color: #1C2733;}
div[data-testid="stMetric"] {background: #F4F6F8; border: 1px solid #E1E6EB; border-radius: 6px;
                             padding: 0.7rem 0.9rem;}
div[data-testid="stMetricValue"] {font-size: 1.35rem;}
section[data-testid="stSidebar"] div[role="radiogroup"] label {padding: 0.12rem 0;}
</style>
""", unsafe_allow_html=True)

# ----------------------------------------------------------------- state
# Streamlit drops the value of a widget that is not drawn in a run. Re-assigning
# every key keeps the values the user has set on other pages.
for p in rt.PARAMS:
    st.session_state[p["key"]] = st.session_state.get(p["key"], p["default"])
for k, v in DATA_KEYS.items():
    st.session_state[k] = st.session_state.get(k, v)
st.session_state["preset"] = st.session_state.get("preset", "Custom")
st.session_state["page"] = st.session_state.get("page", "Home")


def current_config():
    return {p["key"]: st.session_state[p["key"]] for p in rt.PARAMS}


def apply_preset():
    name = st.session_state["preset"]
    if name == "Custom":
        return
    for p in rt.PARAMS:                       # steps 3 to 7 back to their defaults first
        if p["key"].split(".")[0] in ("clu", "rep", "sco", "eli", "clf"):
            st.session_state[p["key"]] = p["default"]
    for k, v in rt.PRESETS[name].items():
        st.session_state[k] = v


def reset_settings():
    for p in rt.PARAMS:
        st.session_state[p["key"]] = p["default"]
    st.session_state["preset"] = "Custom"
    st.session_state["cfg_msg"] = "All settings were reset to their defaults."


def load_config_file():
    f = st.session_state.get("cfg_upload")
    if f is None:
        return
    try:
        data = json.loads(f.getvalue().decode("utf-8"))
        data = data.get("config", data)
        for p in rt.PARAMS:
            if p["key"] in data:
                st.session_state[p["key"]] = type(p["default"])(data[p["key"]])
        st.session_state["preset"] = "Custom"
        st.session_state["cfg_msg"] = f"Settings loaded from {f.name}."
    except Exception as e:                                    # noqa: BLE001
        st.session_state["cfg_msg"] = f"Could not read the settings file: {e}"


def go(page):
    st.session_state["page"] = page


def nav_buttons():
    i = PAGES.index(st.session_state["page"])
    st.write("")
    left, _, right = st.columns([1, 4, 1])
    if i > 0:
        left.button(f"← {PAGES[i - 1]}", on_click=go, args=(PAGES[i - 1],), width="stretch")
    if i < len(PAGES) - 1:
        right.button(f"{PAGES[i + 1]} →", on_click=go, args=(PAGES[i + 1],), width="stretch",
                     type="primary")


def widget(p):
    key, kind = p["key"], p["kind"]
    if kind == "select":
        opts = list(p["options"])
        if st.session_state[key] not in opts:
            st.session_state[key] = p["default"]
        st.selectbox(p["label"], opts, key=key, help=p["help"] or None,
                     format_func=lambda v: p["options"][v])
    elif kind == "int":
        st.number_input(p["label"], min_value=p.get("min"), max_value=p.get("max"),
                        step=p.get("step", 1), key=key, help=p["help"] or None)
    elif kind == "float":
        st.number_input(p["label"], min_value=float(p["min"]), max_value=float(p["max"]),
                        step=float(p.get("step", 0.1)), format=p.get("fmt", "%.2f"),
                        key=key, help=p["help"] or None)
    elif kind == "bool":
        st.checkbox(p["label"], key=key, help=p["help"] or None)
    else:
        st.text_input(p["label"], key=key, help=p["help"] or None)


def label_of(key):
    p = rt.BY_KEY[key] if hasattr(rt, "BY_KEY") else next(q for q in rt.PARAMS if q["key"] == key)
    v = st.session_state[key]
    return p["options"][v] if p["kind"] == "select" else str(v)


def method_summary(cfg):
    """Short description of the current method for the side panel."""
    scheme = cfg["eli.scheme"]
    rows = [("Filter", f"{label_of('pre.filter').split(' (')[0]}"
             + (f", top {cfg['pre.filter_top_k']}" if cfg["pre.filter"] != "none" else "")),
            ("Clustering", f"{label_of('clu.method')}, {label_of('clu.distance')}")]
    if scheme != "intra_prune":
        if not (cfg["sco.method"] == "per_cluster_cv" and cfg["sco.cv_genes"] == "all"):
            rows.append(("Representative", label_of("rep.rule")))
        rows.append(("Scoring", label_of("sco.method")))
    rows.append(("Elimination", label_of("eli.scheme").split(" (")[0]))
    rows.append(("Classifier", label_of("clf.model")))
    n = cfg["val.n_iter"] if cfg["val.scheme"] == "mccv" else cfg["val.n_folds"] * cfg["val.n_repeats"]
    rows.append(("Validation", f"{n} splits"))
    return rows


@st.cache_data(show_spinner="Reading the table…", max_entries=3)
def parse_table(raw, name, transpose):
    return rt.load_table(io.BytesIO(raw), name=name, transpose=transpose)


@st.cache_data(show_spinner="Preparing the data…", max_entries=3)
def prepare(raw, name, transpose, label, pos, neg, drop):
    df = parse_table(raw, name, transpose)
    return rt.prepare_xy(df, label, pos, neg, list(drop))


def set_dataset(raw, name):
    st.session_state["raw"] = (raw, name)
    st.session_state["xy"] = None
    for k, v in DATA_KEYS.items():
        st.session_state[k] = v


def on_upload():
    f = st.session_state.get("data_upload")
    if f is not None:
        set_dataset(f.getvalue(), f.name)


def load_example():
    with open(EXAMPLE, "rb") as fh:
        set_dataset(fh.read(), "example_data.csv")


def remove_dataset():
    st.session_state.pop("raw", None)
    st.session_state["xy"] = None


# ----------------------------------------------------------------- side panel
with st.sidebar:
    st.markdown("### RCE Toolbox")
    st.caption(f"Version {rt.__version__}")
    st.radio("Workflow", PAGES, key="page", label_visibility="collapsed")
    st.divider()
    st.markdown("**Method**")
    st.selectbox("Preset", list(rt.PRESETS), key="preset", on_change=apply_preset,
                 help="A preset fills in steps 3 to 7 (clustering, representative, scoring, "
                      "elimination, classifier). Preprocessing and validation are not changed. "
                      "Every value can be edited afterwards.")
    st.markdown("<div class='rce-kv'>" + "<br>".join(
        f"<b>{k}:</b> {v}" for k, v in method_summary(current_config())) + "</div>",
        unsafe_allow_html=True)
    st.divider()
    raw_state = st.session_state.get("raw")
    xy_state = st.session_state.get("xy")
    st.markdown("**Status**")
    st.markdown("<div class='rce-kv'>"
                f"<b>Dataset:</b> {raw_state[1] if raw_state else 'not loaded'}<br>"
                + (f"<b>Samples × genes:</b> {xy_state[3]['n_samples']} × {xy_state[3]['n_genes']}<br>"
                   if xy_state else "")
                + f"<b>Results:</b> {'available' if st.session_state.get('result') else 'none'}"
                "</div>", unsafe_allow_html=True)
    st.divider()
    with st.expander("Settings file"):
        st.download_button("Save settings (JSON)",
                           json.dumps({"rce_toolbox_version": rt.__version__,
                                       "config": current_config()}, indent=2),
                           file_name="rce_settings.json", mime="application/json",
                           width="stretch")
        st.file_uploader("Load settings (JSON)", type=["json"], key="cfg_upload",
                         on_change=load_config_file)
        st.button("Reset all settings", on_click=reset_settings, width="stretch")
        if st.session_state.get("cfg_msg"):
            st.caption(st.session_state["cfg_msg"])

page = st.session_state["page"]
st.markdown("<div class='rce-header'><span class='name'>RCE Toolbox</span>"
            "<span class='sub'>Recursive cluster elimination for two-class gene expression data"
            "</span></div>", unsafe_allow_html=True)


# ----------------------------------------------------------------- pages
def page_home():
    st.subheader("Overview")
    st.write("RCE Toolbox selects genes for two-class classification by recursive cluster "
             "elimination: the genes are clustered, each cluster is scored, and the clusters "
             "with the lowest scores are removed. Every step of the procedure is configured "
             "on its own page, and the published RCE variants are available as presets.")
    st.graphviz_chart("""
    digraph {
      rankdir=LR; bgcolor="transparent"; nodesep=0.25; ranksep=0.35;
      node [shape=box, style="rounded,filled", fillcolor="#F4F6F8", color="#AEB6BF",
            fontname="Helvetica", fontsize=11, margin="0.14,0.08"];
      edge [color="#5D6D7E", arrowsize=0.7];
      data [label="Data"]; pre [label="1 Preprocessing"]; val [label="2 Validation\\nsplit"];
      clu [label="3 Clustering", fillcolor="#D6E4F0"]; rep [label="4 Representative", fillcolor="#D6E4F0"];
      sco [label="5 Cluster\\nscoring", fillcolor="#D6E4F0"]; eli [label="6 Elimination", fillcolor="#D6E4F0"];
      clf [label="7 Classifier"]; out [label="Results\\n8 Gene ranking"];
      data -> val -> pre -> clu -> rep -> sco -> eli -> clf -> out;
      eli -> clu [label="next level", fontname="Helvetica", fontsize=9, fontcolor="#5D6D7E",
                  constraint=false];
    }""", width="stretch")
    st.caption("Steps 3 to 6 are repeated at every level on the training samples of a split. "
               "The classifier is evaluated on the test samples after each level.")

    a, b = st.columns([3, 2])
    with a:
        st.markdown("#### Quick start")
        for i, (title, text) in enumerate(QUICK_START, 1):
            st.markdown(f"**{i}. {title}.** {text}")
    with b:
        st.markdown("#### Presets")
        with st.container(border=True):
            st.markdown("\n".join(f"- **{k}:** {v}" for k, v in rt.PRESET_NOTES.items()))
        st.caption("Choose a preset in the side panel. Three further presets cover a two-level "
                   "partition and intra-cluster pruning.")
    c1, c2, _ = st.columns([1, 1, 3])
    c1.button("Load the example dataset", on_click=lambda: (load_example(), go("Data")),
              width="stretch")
    c2.button("Open Help", on_click=go, args=("Help",), width="stretch")


def page_data():
    st.subheader("Dataset")
    st.write("One table with **one row per sample**, one column per gene and one column with "
             "the class label. Formats: CSV, TSV, TXT, XLSX.")
    raw = st.session_state.get("raw")
    if raw is None:
        c1, c2 = st.columns([3, 1])
        c1.file_uploader("Upload a dataset", type=["csv", "tsv", "txt", "xlsx"],
                         key="data_upload", on_change=on_upload)
        with c2:
            st.write("")
            st.write("")
            st.button("Load the example dataset", on_click=load_example, width="stretch",
                      help="Simulated data: 80 samples, 600 genes.")
        with st.expander("Tips", expanded=True):
            st.markdown("- The label column can have any name; it is chosen after the upload.\n"
                        "- Columns that are not numeric, such as sample IDs, are ignored.\n"
                        "- If genes are in rows, the table can be transposed after the upload.\n"
                        "- Missing values may be left empty; they are imputed in step 1.")
        return

    h1, h2 = st.columns([4, 1])
    h1.markdown(f"**Loaded file:** {raw[1]}")
    h2.button("Remove dataset", on_click=remove_dataset, width="stretch")
    st.checkbox("Genes are in rows (transpose the table)", key="data.transpose")
    try:
        df = parse_table(raw[0], raw[1], st.session_state["data.transpose"])
    except Exception as e:                                    # noqa: BLE001
        st.error(f"The file could not be read: {e}")
        return
    st.caption(f"{df.shape[0]} rows × {df.shape[1]} columns. First rows and columns:")
    st.dataframe(df.iloc[:6, :10], width="stretch")

    cols = list(df.columns)
    if st.session_state["data.label"] not in cols:
        st.session_state["data.label"] = next(
            (c for c in cols if c.lower() in ("class", "label", "type", "group")), cols[-1])
    a, b, c = st.columns(3)
    label_col = a.selectbox("Class label column", cols, key="data.label")
    classes = sorted(df[label_col].astype(str).str.strip().unique())
    if len(classes) < 2:
        st.error("The label column has fewer than two classes.")
        return
    if len(classes) > 50:
        st.error(f"'{label_col}' has {len(classes)} distinct values; it does not look like a "
                 "class label column.")
        return
    words = ("pos", "positive", "1", "case", "patient", "tumor", "tumour", "cancer", "disease")
    if st.session_state["data.pos"] not in classes:
        st.session_state["data.pos"] = next((x for x in classes if x.lower() in words), classes[-1])
    pos = b.selectbox("Positive class", classes, key="data.pos",
                      help="Sensitivity is reported for this class.")
    rest = [x for x in classes if x != pos]
    if st.session_state["data.neg"] not in rest:
        st.session_state["data.neg"] = rest[0]
    neg = c.selectbox("Negative class", rest, key="data.neg")
    if len(classes) > 2:
        st.info(f"The label column has {len(classes)} classes. Only the samples of '{pos}' "
                f"and '{neg}' are used.")
    others = [x for x in cols if x != label_col]
    if st.session_state["data.drop"] is None or any(x not in others for x in st.session_state["data.drop"]):
        st.session_state["data.drop"] = [x for x in others if df[x].dtype == object]
    drop = st.multiselect("Columns to ignore (sample IDs etc.)", others, key="data.drop")
    try:
        X, y, genes, info = prepare(raw[0], raw[1], st.session_state["data.transpose"],
                                    label_col, pos, neg, tuple(drop))
    except Exception as e:                                    # noqa: BLE001
        st.session_state["xy"] = None
        st.error(str(e))
        return
    st.session_state["xy"] = (X, y, genes, info)
    st.session_state["data_name"] = os.path.splitext(raw[1])[0]
    m = st.columns(5)
    m[0].metric("Samples", info["n_samples"])
    m[1].metric("Genes", info["n_genes"])
    m[2].metric(f"Positive ({pos})", info["n_positive"])
    m[3].metric(f"Negative ({neg})", info["n_negative"])
    m[4].metric("Missing values", info["n_missing"])
    small = min(info["n_positive"], info["n_negative"])
    if small < 5:
        st.warning("The smaller class has fewer than 5 samples; stratified splitting may fail.")
    elif info["n_samples"] < 30:
        st.info("With fewer than 30 samples a 10% test set has 2 or 3 samples. See the tips on "
                "the page '2. Validation'.")


def page_step(title):
    prefix = PREFIX_OF[title]
    number, name = title.split(". ", 1)
    st.markdown(f"<div class='rce-step'>Step {number} of {len(STEP_PAGES)}</div>",
                unsafe_allow_html=True)
    st.subheader(name)
    info = STEP_HELP[prefix]
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.write(info["what"])
        cfg = current_config()
        shown = [p for p in rt.PARAMS if p["key"].startswith(prefix + ".") and rt.visible(p, cfg)]
        if shown:
            with st.container(border=True):
                cols = st.columns(2)
                for i, p in enumerate(shown):
                    with cols[i % 2]:
                        widget(p)
        else:
            st.info("This step has no settings with the current choices in steps 5 and 6.")
        if prefix == "eli":
            cfg = current_config()
            if cfg["eli.scheme"] == "schedule" or (cfg["eli.scheme"] == "intra_prune"
                                                   and cfg["eli.prune_k"] == "schedule"):
                try:
                    st.info("Schedule: " + ", ".join(map(str, rt.parse_schedule(cfg))))
                except ValueError as e:
                    st.error(str(e))
    with right:
        with st.container(border=True):
            st.markdown("**Tips**")
            st.markdown("\n".join(f"- {t}" for t in info["tips"]))
            st.caption("The question mark next to a parameter explains that parameter.")


def page_run():
    st.subheader("Run")
    cfg = current_config()
    problems = rt.validate(cfg)
    xy = st.session_state.get("xy")
    n_splits = cfg["val.n_iter"] if cfg["val.scheme"] == "mccv" else cfg["val.n_folds"] * cfg["val.n_repeats"]

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("**Checks**")
        if xy is None:
            st.error("No dataset is loaded. Open the page 'Data'.")
        else:
            st.success(f"Dataset: {st.session_state.get('data_name', 'data')} "
                       f"({xy[3]['n_samples']} samples, {xy[3]['n_genes']} genes)")
        if problems:
            for msg in problems:
                st.error(msg)
        else:
            st.success("The settings are valid.")
        st.markdown(f"**Splits to run:** {n_splits}")
        rows = []
        for prefix, title in rt.SECTIONS:
            for p in rt.PARAMS:
                if p["key"].startswith(prefix + ".") and rt.visible(p, cfg):
                    v = cfg[p["key"]]
                    rows.append(dict(Step=title, Parameter=p["label"],
                                     Value=p["options"][v] if p["kind"] == "select" else str(v)))
        with st.expander("All settings that will be used"):
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        if st.button("Run", type="primary", disabled=bool(problems) or xy is None):
            X, y, genes, info = xy
            bar = st.progress(0.0, text="Starting…")
            try:
                out = rt.run_experiment(
                    X, y, genes, cfg,
                    progress=lambda d, t: bar.progress(d / t, text=f"Split {d} of {t}"))
                st.session_state["result"] = dict(out=out, cfg=cfg, data=info,
                                                  name=st.session_state.get("data_name", "data"))
                bar.progress(1.0, text="Finished.")
                st.success(f"Finished in {out['info']['total_sec']:.1f} s.")
                st.button("Open the results", on_click=go, args=("Results",), type="primary")
            except Exception as e:                            # noqa: BLE001
                bar.empty()
                st.error(f"The run stopped with an error: {e}")
    with right:
        with st.container(border=True):
            st.markdown("**Tips**")
            st.markdown(
                "- For a first trial set the MCCV iterations to 5 or 10 (page '2. Validation').\n"
                "- The window must stay open during the run. The progress bar counts the splits.\n"
                "- The run time grows with the number of splits, the number of filtered genes "
                "and the number of levels. Per-cluster cross-validation is the slowest scoring.\n"
                "- 'Parallel jobs' on the page '2. Validation' uses several CPU cores.\n"
                "- Save the settings in the side panel to repeat the run later.")


def page_results():
    st.subheader("Results")
    res = st.session_state.get("result")
    if res is None:
        st.info("No results yet. Start a run on the page 'Run'.")
        return
    out, rcfg = res["out"], res["cfg"]
    summ, info = out["summary"], out["info"]
    last = summ.iloc[-1]
    fin = out["final"].set_index("metric")
    st.caption(f"Dataset: {res['name']} · {info['n_splits']} splits · "
               f"log2 applied: {info['log2_applied']} · total time {info['total_sec']:.1f} s")
    if summ["n_splits"].nunique() > 1:
        st.warning("Not all splits reached every step (column n_splits). Means at later steps "
                   "are over fewer splits.")

    def pm(k, f):
        return f"{fin.loc[k, 'mean']:{f}} ± {fin.loc[k, 'std']:{f}}"

    t_sum, t_lev, t_gen, t_dl = st.tabs(["Summary", "By level", "Genes", "Download"])
    with t_sum:
        st.markdown("**Last level** (mean ± SD over the splits)")
        m = st.columns(5)
        m[0].metric("AUC", pm("auc", ".3f"))
        m[1].metric("Accuracy", pm("accuracy", ".3f"))
        m[2].metric("Genes", pm("n_genes", ".1f"))
        m[3].metric("Stability (Nogueira)", f"{last['nogueira']:.3f}")
        m[4].metric("Selection time / split", f"{fin.loc['selection_sec', 'mean']:.2f} s")
        m2 = st.columns(5)
        m2[0].metric("Sensitivity", pm("sensitivity", ".3f"))
        m2[1].metric("Specificity", pm("specificity", ".3f"))
        m2[2].metric("Balanced accuracy", pm("balanced_accuracy", ".3f"))
        m2[3].metric("MCC", pm("mcc", ".3f"))
        m2[4].metric("AUC after the filter", f"{summ.iloc[0]['auc_mean']:.3f}")
        st.caption("'Last level' is the last step each split reached. No level is chosen by "
                   "test performance. 'AUC after the filter' is the test AUC with all filtered "
                   "genes, before any elimination.")
        c1, c2 = st.columns(2)
        metric = c1.selectbox("Metric to plot", METRICS, index=0)
        xaxis = c2.selectbox("Horizontal axis", ["step", "mean number of genes"], index=0)
        plot = summ[["step", "n_genes_mean", f"{metric}_mean"]].rename(
            columns={f"{metric}_mean": metric, "n_genes_mean": "mean number of genes"})
        g1, g2 = st.columns(2)
        with g1:
            st.line_chart(plot, x=xaxis, y=metric, x_label=xaxis, y_label=f"mean test {metric}",
                          color="#1B4F72")
        with g2:
            st.line_chart(plot, x="step", y="mean number of genes", x_label="step",
                          y_label="mean number of genes", color="#1B4F72")
        with st.expander("How to read these results"):
            st.markdown("\n".join(f"- **{k}.** {v}" for k, v in GLOSSARY))
    with t_lev:
        st.markdown("**Performance by level** (mean and SD over the splits)")
        show = ["step", "level", "n_splits", "n_genes_mean", "n_genes_std"] + \
               [f"{k}_{s}" for k in METRICS for s in ("mean", "std")] + \
               ["jaccard", "nogueira", "selection_sec_mean"]
        st.dataframe(summ[show].round(4), width="stretch", hide_index=True)
        st.caption("Step 0 (level 'filter') is the gene set after the gene filter. With a "
                   "cluster schedule the level is the number of clusters kept.")
    with t_gen:
        g = out["genes"]
        st.markdown("**Genes most often in the last gene set**")
        top = g.sort_values("final_set_frequency", ascending=False).head(20)
        if top["final_set_frequency"].max() > 0:
            st.bar_chart(top.set_index("gene")["final_set_frequency"], horizontal=True,
                         x_label="fraction of splits", y_label="", color="#1B4F72")
        st.markdown("**Gene table** (first 200 rows; the ZIP holds all genes)")
        gshow = g.head(200).round(4)
        gshow["rra_score"] = g["rra_score"].head(200).map("{:.2e}".format)
        st.dataframe(gshow, width="stretch", hide_index=True)
        st.caption("final_set_frequency: fraction of splits in which the gene is in the last "
                   "gene set. rra_score: robust rank aggregation of the per-split rankings "
                   "(smaller = ranked high more consistently). level_frequency_score: number "
                   "of levels and splits in which the gene is present, divided by the largest "
                   "such count.")
    with t_dl:
        st.write("The ZIP contains the summary by level, the results of every split, the gene "
                 "table, the gene set of every split and level, and the settings file.")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("settings.json", json.dumps(
                {"rce_toolbox_version": rt.__version__, "config": rcfg,
                 "dataset": res["data"], "run": info}, indent=2, default=str))
            z.writestr("summary_by_level.csv", summ.to_csv(index=False))
            z.writestr("summary_last_level.csv", out["final"].to_csv(index=False))
            z.writestr("results_per_split.csv", out["levels"].to_csv(index=False))
            z.writestr("genes_ranked.csv", out["genes"].to_csv(index=False))
            z.writestr("gene_sets_per_split.csv", out["gene_sets"].to_csv(index=False))
        st.download_button("Download all results (ZIP)", buf.getvalue(),
                           file_name=f"rce_results_{res['name']}.zip", mime="application/zip",
                           type="primary")
        st.caption("To repeat this run later: load settings.json in the side panel, load the "
                   "same dataset and press Run.")


def page_help():
    st.subheader("Help")
    t1, t2, t3, t4, t5, t6 = st.tabs(["Quick start", "Data format", "Steps and presets",
                                      "Reading the results", "Troubleshooting", "About"])
    with t1:
        for i, (title, text) in enumerate(QUICK_START, 1):
            st.markdown(f"**{i}. {title}.** {text}")
        st.info("Every step page has a 'Tips' box. The question mark next to a parameter "
                "explains that parameter.")
    with t2:
        st.markdown(
            "- One table: CSV, TSV, TXT or XLSX.\n"
            "- One row per sample, one column per gene. If genes are in rows, tick "
            "'Genes are in rows' after the upload.\n"
            "- One column with the class label. Two classes are compared; if the column has "
            "more, two of them are chosen.\n"
            "- Other columns that are not numeric (sample IDs) are ignored.\n"
            "- Missing values can be empty cells.")
        st.markdown("Example:")
        st.dataframe(pd.DataFrame({"sample": ["S001", "S002", "S003"],
                                   "gene_0001": [7.21, 6.98, 8.02],
                                   "gene_0002": [10.4, 11.1, 9.87],
                                   "…": ["…", "…", "…"],
                                   "class": ["case", "control", "case"]}),
                     hide_index=True)
    with t3:
        st.markdown("**Steps**")
        for prefix, title in rt.SECTIONS:
            st.markdown(f"**{title}.** {STEP_HELP[prefix]['what']}")
        st.markdown("**Presets**")
        st.markdown("\n".join(f"- **{k}:** {v}" for k, v in rt.PRESET_NOTES.items()))
        st.caption("A preset sets steps 3 to 7. Preprocessing and validation are not changed.")
    with t4:
        st.markdown("\n".join(f"- **{k}.** {v}" for k, v in GLOSSARY))
    with t5:
        for q, a in TROUBLESHOOTING:
            with st.expander(q):
                st.write(a)
    with t6:
        st.markdown(
            f"**RCE Toolbox** version {rt.__version__}\n\n"
            f"Source code and documentation: {REPO_URL}\n\n"
            "Licence: MIT. The program runs on this computer; no data are sent elsewhere.\n\n"
            "The presets implement the methods described in:\n"
            "- Yousef M, Jung S, Showe LC, Showe MK. Recursive cluster elimination (RCE) for "
            "classification and feature selection from gene expression data. BMC "
            "Bioinformatics. 2007;8:144.\n"
            "- Yousef M, Bulut N, Bakir-Gungor B, Qaqish BF. Enhancing gene expression data "
            "analysis through SVM-based recursive cluster elimination and weighted center "
            "approaches. ICSTA'24. 2024; paper 144.\n"
            "- Bulut N, Qaqish BF, Bakir-Gungor B, Yousef M. Medoid-based SVM-RCE: efficient "
            "feature selection for high-dimensional gene expression data analysis. Applied "
            "Sciences. 2026;16:9045.")


if page == "Home":
    page_home()
elif page == "Data":
    page_data()
elif page in STEP_PAGES:
    page_step(page)
elif page == "Run":
    page_run()
elif page == "Results":
    page_results()
else:
    page_help()
nav_buttons()
st.markdown(f"<div style='margin-top:1.5rem; font-size:0.78rem; color:#85929E;'>RCE Toolbox "
            f"{rt.__version__} · MIT licence · {REPO_URL}</div>", unsafe_allow_html=True)
