"""Graphical interface of the RCE Toolbox.  Start with:  streamlit run app.py"""
import io
import json
import os
import zipfile

import pandas as pd
import streamlit as st

import rce_toolbox as rt
from rce_toolbox.core import METRICS

st.set_page_config(page_title="RCE Toolbox", layout="wide")
HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "examples", "example_data.csv")

# ----------------------------------------------------------------- state
# Streamlit drops the value of a widget that is not drawn in a run (hidden
# parameters). Re-assigning every key keeps the values the user has set.
for p in rt.PARAMS:
    st.session_state[p["key"]] = st.session_state.get(p["key"], p["default"])
st.session_state["preset"] = st.session_state.get("preset", "Custom")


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


def section(prefix):
    cfg = current_config()
    shown = [p for p in rt.PARAMS if p["key"].startswith(prefix + ".") and rt.visible(p, cfg)]
    cols = st.columns(2)
    for i, p in enumerate(shown):
        with cols[i % 2]:
            widget(p)
    if not shown:
        st.caption("This step has no settings with the current choices in steps 5 and 6.")


# ----------------------------------------------------------------- header
st.title("RCE Toolbox")
st.caption(f"Recursive cluster elimination for two-class gene expression data · "
           f"version {rt.__version__}")

with st.sidebar:
    st.header("Method")
    st.selectbox("Preset", list(rt.PRESETS), key="preset", on_change=apply_preset,
                 help="A preset fills in steps 3 to 7 (clustering, representative, scoring, "
                      "elimination, classifier). Preprocessing and validation are not changed. "
                      "Every value can be edited afterwards.")
    if st.session_state["preset"] in rt.PRESET_NOTES:
        st.caption(rt.PRESET_NOTES[st.session_state["preset"]])
    st.divider()
    st.header("Settings file")
    st.download_button("Save settings (JSON)",
                       json.dumps({"rce_toolbox_version": rt.__version__,
                                   "config": current_config()}, indent=2),
                       file_name="rce_settings.json", mime="application/json",
                       width="stretch")
    st.file_uploader("Load settings (JSON)", type=["json"], key="cfg_upload",
                     on_change=load_config_file)
    if st.session_state.get("cfg_msg"):
        st.caption(st.session_state["cfg_msg"])

tabs = st.tabs(["Data"] + [title for _, title in rt.SECTIONS] + ["Run", "Results"])

# ----------------------------------------------------------------- data
with tabs[0]:
    st.subheader("Dataset")
    st.markdown("One table with **one row per sample**, one column per gene and one column "
                "with the class label. Formats: CSV, TSV, TXT, XLSX.")
    c1, c2 = st.columns([3, 1])
    up = c1.file_uploader("Upload a dataset", type=["csv", "tsv", "txt", "xlsx"])
    use_example = c2.checkbox("Use the example dataset", value=False,
                              help="Simulated data: 80 samples, 600 genes.")
    transpose = st.checkbox("Genes are in rows (transpose the table)", value=False)
    df = None
    try:
        if up is not None:
            df = rt.load_table(io.BytesIO(up.getvalue()), name=up.name, transpose=transpose)
            st.session_state["data_name"] = os.path.splitext(up.name)[0]
        elif use_example and os.path.exists(EXAMPLE):
            df = rt.load_table(EXAMPLE, transpose=transpose)
            st.session_state["data_name"] = "example_data"
    except Exception as e:                                    # noqa: BLE001
        st.error(f"The file could not be read: {e}")
    st.session_state["xy"] = None
    if df is not None:
        st.caption(f"{df.shape[0]} rows × {df.shape[1]} columns")
        st.dataframe(df.iloc[:8, :12], width="stretch")
        cols = list(df.columns)
        guess = next((c for c in cols if c.lower() in ("class", "label", "type", "group")), cols[-1])
        a, b, c = st.columns(3)
        label_col = a.selectbox("Class label column", cols, index=cols.index(guess))
        classes = sorted(df[label_col].astype(str).str.strip().unique())
        if len(classes) < 2:
            st.error("The label column has fewer than two classes.")
        elif len(classes) > 50:
            st.error(f"'{label_col}' has {len(classes)} distinct values; it does not look like "
                     "a class label column.")
        else:
            words = ("pos", "positive", "1", "case", "patient", "tumor", "tumour", "cancer",
                     "disease")
            gp = next((x for x in classes if x.lower() in words), classes[-1])
            pos = b.selectbox("Positive class", classes, index=classes.index(gp))
            rest = [x for x in classes if x != pos]
            neg = c.selectbox("Negative class", rest, index=0)
            if len(classes) > 2:
                st.info(f"The label column has {len(classes)} classes. Only the samples of "
                        f"'{pos}' and '{neg}' are used.")
            non_num = [x for x in cols if x != label_col
                       and pd.to_numeric(df[x], errors="coerce").isna().all()]
            drop = st.multiselect("Columns to ignore (sample IDs etc.)",
                                  [x for x in cols if x != label_col], default=non_num)
            try:
                X, y, genes, info = rt.prepare_xy(df, label_col, pos, neg, drop)
                st.session_state["xy"] = (X, y, genes, info)
                m = st.columns(5)
                m[0].metric("Samples", info["n_samples"])
                m[1].metric("Genes", info["n_genes"])
                m[2].metric(f"Positive ({pos})", info["n_positive"])
                m[3].metric(f"Negative ({neg})", info["n_negative"])
                m[4].metric("Missing values", info["n_missing"])
                if min(info["n_positive"], info["n_negative"]) < 5:
                    st.warning("The smaller class has fewer than 5 samples; stratified "
                               "splitting may fail.")
            except Exception as e:                            # noqa: BLE001
                st.error(str(e))
    else:
        st.info("Upload a dataset or tick 'Use the example dataset'.")

# ----------------------------------------------------------------- parameter tabs
INTRO = {
    "pre": "All steps except the log2 transform are fitted on the training samples of each "
           "split and then applied to the test samples. Order: missing-gene filter → "
           "imputation → gene filter → normalization.",
    "val": "The whole procedure is repeated on every split. Results are reported as the mean "
           "and standard deviation over the splits.",
    "clu": "The genes that pass the filter are clustered using the training samples.",
    "rep": "How one cluster is summarized for the scoring model.",
    "sco": "How the clusters are scored. Clusters with the lowest scores are eliminated.",
    "eli": "How many clusters are eliminated at each iteration and when the procedure stops.",
    "clf": "The model that measures the performance of the remaining genes on the test samples.",
    "out": "How the genes are ranked in the output table. This does not change which genes "
           "are selected or the performance results.",
}
for tab, (prefix, title) in zip(tabs[1:-2], rt.SECTIONS):
    with tab:
        st.subheader(title.split(". ", 1)[1])
        st.caption(INTRO[prefix])
        section(prefix)
        if prefix == "eli":
            cfg = current_config()
            if cfg["eli.scheme"] == "schedule" or (cfg["eli.scheme"] == "intra_prune"
                                                   and cfg["eli.prune_k"] == "schedule"):
                try:
                    st.info("Schedule: " + ", ".join(map(str, rt.parse_schedule(cfg))))
                except ValueError as e:
                    st.error(str(e))

# ----------------------------------------------------------------- run
with tabs[-2]:
    st.subheader("Run")
    cfg = current_config()
    problems = rt.validate(cfg)
    rows = []
    for prefix, title in rt.SECTIONS:
        for p in rt.PARAMS:
            if p["key"].startswith(prefix + ".") and rt.visible(p, cfg):
                v = cfg[p["key"]]
                rows.append(dict(Step=title, Parameter=p["label"],
                                 Value=p["options"][v] if p["kind"] == "select" else str(v)))
    with st.expander("Settings that will be used", expanded=False):
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    for msg in problems:
        st.error(msg)
    xy = st.session_state.get("xy")
    if xy is None:
        st.warning("No dataset is loaded (tab 'Data').")
    n_splits = cfg["val.n_iter"] if cfg["val.scheme"] == "mccv" else cfg["val.n_folds"] * cfg["val.n_repeats"]
    st.write(f"Splits to run: **{n_splits}**")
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
            st.success(f"Finished in {out['info']['total_sec']:.1f} s. Open the tab 'Results'.")
        except Exception as e:                                # noqa: BLE001
            bar.empty()
            st.error(f"The run stopped with an error: {e}")

# ----------------------------------------------------------------- results
with tabs[-1]:
    st.subheader("Results")
    res = st.session_state.get("result")
    if res is None:
        st.info("No results yet. Run an experiment in the tab 'Run'.")
    else:
        out, rcfg = res["out"], res["cfg"]
        summ, info = out["summary"], out["info"]
        last = summ.iloc[-1]
        st.caption(f"Dataset: {res['name']} · {info['n_splits']} splits · "
                   f"log2 applied: {info['log2_applied']} · total time {info['total_sec']:.1f} s")
        if summ["n_splits"].nunique() > 1:
            st.warning("Not all splits reached every step (column n_splits). Means at later "
                       "steps are over fewer splits.")
        fin = out["final"].set_index("metric")
        m = st.columns(5)
        pm = lambda k, f: f"{fin.loc[k, 'mean']:{f}} ± {fin.loc[k, 'std']:{f}}"   # noqa: E731
        m[0].metric("AUC (last level)", pm("auc", ".3f"))
        m[1].metric("Accuracy", pm("accuracy", ".3f"))
        m[2].metric("Genes", pm("n_genes", ".1f"))
        m[3].metric("Stability (Nogueira)", f"{last['nogueira']:.3f}")
        m[4].metric("Selection time / split", f"{fin.loc['selection_sec', 'mean']:.2f} s")
        st.caption("'Last level' is the last step each split reached. No level is chosen by "
                   "test performance.")

        st.markdown("**Performance by level** (mean over splits)")
        show = ["step", "level", "n_splits", "n_genes_mean", "n_genes_std"] + \
               [f"{k}_{s}" for k in METRICS for s in ("mean", "std")] + \
               ["jaccard", "nogueira", "selection_sec_mean"]
        st.dataframe(summ[show].round(4), width="stretch", hide_index=True)

        c1, c2 = st.columns(2)
        metric = c1.selectbox("Metric to plot", METRICS, index=0)
        xaxis = c2.selectbox("Horizontal axis", ["step", "mean number of genes"], index=0)
        plot = summ[["step", "n_genes_mean", f"{metric}_mean"]].rename(
            columns={f"{metric}_mean": metric, "n_genes_mean": "mean number of genes"})
        g1, g2 = st.columns(2)
        with g1:
            st.line_chart(plot, x=xaxis, y=metric, x_label=xaxis, y_label=f"mean test {metric}")
        with g2:
            st.line_chart(plot, x="step", y="mean number of genes", x_label="step",
                          y_label="mean number of genes")

        st.markdown("**Genes**")
        st.caption("final_set_frequency: fraction of splits in which the gene is in the last "
                   "gene set. rra_score: robust rank aggregation of the per-split gene rankings "
                   "(smaller = ranked high more consistently). level_frequency_score: number of "
                   "levels and splits in which the gene is present, divided by the largest "
                   "such count.")
        gshow = out["genes"].head(200).round(4)
        gshow["rra_score"] = out["genes"]["rra_score"].head(200).map("{:.2e}".format)
        st.dataframe(gshow, width="stretch", hide_index=True)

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
