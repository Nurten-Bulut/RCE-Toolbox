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

st.set_page_config(page_title="RCE Toolbox", layout="wide", initial_sidebar_state="collapsed")
HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "examples", "example_data.csv")
REPO_URL = "https://github.com/Nurten-Bulut/RCE-Toolbox"
ACCENT = "#6FA8DC"

# page id, label in the top bar, icon, number of the stage (None = utility page)
NAV = [("Home", "Overview", ":material/home:", None),
       ("Data", "Data", ":material/folder_open:", 1),
       ("Preprocess", "Preprocess", ":material/tune:", 2),
       ("Clustering", "Clustering", ":material/hub:", 3),
       ("Scoring", "Scoring", ":material/leaderboard:", 4),
       ("Evaluation", "Evaluation", ":material/fact_check:", 5),
       ("Run", "Run", ":material/play_arrow:", 6),
       ("Results", "Results", ":material/monitoring:", 7),
       ("Session", "Session", ":material/save:", None),
       ("Help", "Help", ":material/help:", None)]
PAGES = [n[0] for n in NAV]
STAGE_SECTIONS = {"Preprocess": ["pre", "val"], "Clustering": ["clu", "rep"],
                  "Scoring": ["sco", "eli"], "Evaluation": ["clf", "out"]}
STAGE_TEXT = {
    "Preprocess": "Prepare the expression values and define how the samples are split into "
                  "training and test sets. Preprocessing is fitted on the training samples of "
                  "every split.",
    "Clustering": "Group the filtered genes into clusters and choose how a cluster is "
                  "summarized for the scoring model.",
    "Scoring": "Score the clusters and define how many of them are removed at every level.",
    "Evaluation": "Choose the classifier that measures the remaining genes on the test samples "
                  "and how the genes are ranked in the output.",
}
SECTION_NAME = {prefix: title.split(". ", 1)[1] for prefix, title in rt.SECTIONS}
DATA_KEYS = {"data.transpose": False, "data.label": None, "data.pos": None, "data.neg": None,
             "data.drop": None}

st.markdown("""
<style>
section[data-testid="stSidebar"], div[data-testid="stSidebarCollapsedControl"] {display: none;}
.block-container {padding-top: 0.9rem; padding-bottom: 2rem; max-width: 1640px;
                  padding-left: 2rem; padding-right: 2rem;}
.st-key-topbar {background: #2A3042; border: 1px solid #3A4259; border-radius: 10px;
                padding: 0.55rem 0.9rem 0.45rem 0.9rem; margin-bottom: 0.9rem;}
.rce-brand {white-space: nowrap; font-size: 1.3rem; font-weight: 700; color: #FFFFFF; line-height: 1.2;}
.rce-brand span {display: block; font-size: 0.78rem; font-weight: 400; color: #9AA5BD;
                 letter-spacing: 0.02em;}
.st-key-topbar button {height: 3.2rem; border-radius: 8px; border: 1px solid transparent;
                       background: transparent; color: #C9D1E3; padding: 0 0.2rem;}
.st-key-topbar button p {font-size: 0.82rem; font-weight: 600; white-space: nowrap;
                         overflow: visible; text-overflow: clip;}
.st-key-topbar button div {overflow: visible;}
.st-key-topbar div[data-testid="stHorizontalBlock"] {gap: 0.3rem;}
.st-key-topbar button:hover {border-color: #4A5573; color: #FFFFFF; background: #323A50;}
.st-key-topbar button[kind="primary"] {background: #3B4662; border-color: #6FA8DC;
                                       color: #FFFFFF; box-shadow: inset 0 -3px 0 #6FA8DC;}
.st-key-panel, .st-key-main_card {background: #2A3042; border-radius: 10px;}
.rce-title {font-size: 1.15rem; font-weight: 700; color: #FFFFFF; margin-bottom: 0.3rem;}
.rce-sub {font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.09em; color: #9AA5BD;
          margin: 0.6rem 0 0.2rem 0;}
.rce-kv {font-size: 0.85rem; line-height: 1.55; color: #C9D1E3;}
.rce-kv b {color: #FFFFFF; font-weight: 600;}
.rce-ok {color: #7BD88F; font-size: 0.86rem;} .rce-no {color: #F2A65A; font-size: 0.86rem;}
.rce-how {background: #263248; border: 1px solid #3D5278; border-left: 4px solid #6FA8DC;
          border-radius: 8px; padding: 0.8rem 1rem; font-size: 0.88rem; line-height: 1.55;
          color: #D5DCEA; margin-bottom: 0.8rem;}
.rce-how b.t {display: block; color: #FFFFFF; font-size: 0.95rem; margin-bottom: 0.3rem;}
.rce-how ul {margin: 0.3rem 0 0 1.1rem; padding: 0;}
div[data-testid="stMetric"] {background: #2F3850; border: 1px solid #3F4A66; border-radius: 10px;
                             padding: 0.75rem 0.95rem;}
div[data-testid="stMetricValue"] {font-size: 1.5rem; font-weight: 700; color: #FFFFFF;}
div[data-testid="stMetricLabel"] p {font-size: 0.72rem; text-transform: uppercase;
                                    letter-spacing: 0.07em; color: #9AA5BD;}
button[data-baseweb="tab"] p {font-weight: 600;}
.rce-foot {margin-top: 1.4rem; font-size: 0.76rem; color: #7F8AA3;}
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
BY_KEY = {p["key"]: p for p in rt.PARAMS}


def current_config():
    return {p["key"]: st.session_state[p["key"]] for p in rt.PARAMS}


def apply_preset():
    name = st.session_state["preset"]
    if name == "Custom":
        return
    for p in rt.PARAMS:               # method steps back to their defaults first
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
    p, v = BY_KEY[key], st.session_state[key]
    return p["options"][v] if p["kind"] == "select" else str(v)


def n_splits_of(cfg):
    return cfg["val.n_iter"] if cfg["val.scheme"] == "mccv" else cfg["val.n_folds"] * cfg["val.n_repeats"]


def method_summary(cfg):
    scheme = cfg["eli.scheme"]
    rows = [("Filter", label_of("pre.filter").split(" (")[0]
             + (f", top {cfg['pre.filter_top_k']}" if cfg["pre.filter"] != "none" else "")),
            ("Clustering", f"{label_of('clu.method')}, {label_of('clu.distance')}")]
    if scheme != "intra_prune":
        if not (cfg["sco.method"] == "per_cluster_cv" and cfg["sco.cv_genes"] == "all"):
            rows.append(("Representative", label_of("rep.rule")))
        rows.append(("Scoring", label_of("sco.method")))
    rows.append(("Elimination", label_of("eli.scheme").split(" (")[0]))
    rows.append(("Classifier", label_of("clf.model")))
    rows.append(("Validation", f"{n_splits_of(cfg)} splits"))
    return rows


def how_box(title, text, tips=()):
    items = "".join(f"<li>{t}</li>" for t in tips)
    st.markdown(f"<div class='rce-how'><b class='t'>{title}</b>{text}"
                + (f"<ul>{items}</ul>" if items else "") + "</div>", unsafe_allow_html=True)


def sub(text):
    st.markdown(f"<div class='rce-sub'>{text}</div>", unsafe_allow_html=True)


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


def status_block():
    raw, xy = st.session_state.get("raw"), st.session_state.get("xy")
    sub("Status")
    if xy:
        st.markdown(f"<div class='rce-ok'>Dataset: {raw[1]}<br>{xy[3]['n_samples']} samples × "
                    f"{xy[3]['n_genes']} genes, 2 classes</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='rce-no'>No dataset loaded</div>", unsafe_allow_html=True)
    if st.session_state.get("result"):
        st.markdown("<div class='rce-ok'>Results available</div>", unsafe_allow_html=True)


def method_block():
    sub("Method")
    st.selectbox("Preset", list(rt.PRESETS), key="preset", on_change=apply_preset,
                 help="A preset fills in clustering, representative, scoring, elimination and "
                      "classifier. Preprocessing and validation are not changed. Every value "
                      "can be edited afterwards.")
    st.markdown("<div class='rce-kv'>" + "<br>".join(
        f"<b>{k}:</b> {v}" for k, v in method_summary(current_config())) + "</div>",
        unsafe_allow_html=True)


def next_button(page):
    i = PAGES.index(page)
    if i + 1 < len(PAGES) and NAV[i + 1][3] is not None:
        st.write("")
        st.button(f"Continue to {NAV[i + 1][1]}", on_click=go, args=(PAGES[i + 1],),
                  type="primary", width="stretch", icon=":material/arrow_forward:")


# ----------------------------------------------------------------- top bar
page = st.session_state["page"]
with st.container(key="topbar"):
    weights = [len(lab) + (5 if num else 3.5) for _, lab, _, num in NAV]
    cols = st.columns([sum(weights) * 0.2] + weights, vertical_alignment="center", gap="small")
    cols[0].markdown("<div class='rce-brand'>RCE Toolbox<span>Clustering · Scoring · "
                     "Elimination</span></div>", unsafe_allow_html=True)
    for col, (pid, label, icon, num) in zip(cols[1:], NAV):
        col.button(f"{num} {label}" if num else label, key=f"nav_{pid}", icon=icon,
                   on_click=go, args=(pid,), width="stretch",
                   type="primary" if pid == page else "secondary")


# ----------------------------------------------------------------- pages
def page_home():
    left, right = st.columns([1, 2.6], gap="medium")
    with left, st.container(border=True, key="panel"):
        st.markdown("<div class='rce-title'>Overview</div>", unsafe_allow_html=True)
        st.write("RCE Toolbox selects genes for two-class classification by recursive cluster "
                 "elimination. Work through the numbered stages in the top bar from left to right.")
        status_block()
        st.write("")
        st.button("Load the example dataset", on_click=lambda: (load_example(), go("Data")),
                  width="stretch", icon=":material/science:")
        st.button("Start with my data", on_click=go, args=("Data",), type="primary",
                  width="stretch", icon=":material/arrow_forward:")
        sub("Version")
        st.markdown(f"<div class='rce-kv'>{rt.__version__} · MIT licence</div>",
                    unsafe_allow_html=True)
    with right:
        how_box("What the toolbox does",
                "The genes are clustered, each cluster is scored, and the clusters with the "
                "lowest scores are removed. This is repeated with fewer clusters until the "
                "schedule ends. After every level a classifier is evaluated on test samples "
                "that were not used for the selection. Every step is a setting, and the "
                "published RCE variants are available as presets.")
        with st.container(border=True, key="main_card"):
            st.markdown("**Procedure**")
            st.graphviz_chart("""
            digraph {
              rankdir=LR; bgcolor="transparent"; nodesep=0.25; ranksep=0.32;
              node [shape=box, style="rounded,filled", fillcolor="#2F3850", color="#56627F",
                    fontname="Helvetica", fontsize=11, fontcolor="#E6EAF2", margin="0.14,0.08"];
              edge [color="#9AA5BD", arrowsize=0.7];
              data [label="Data"]; val [label="Split"]; pre [label="Preprocess"];
              clu [label="Clustering", fillcolor="#34507A"]; rep [label="Representative", fillcolor="#34507A"];
              sco [label="Cluster\\nscoring", fillcolor="#34507A"]; eli [label="Elimination", fillcolor="#34507A"];
              clf [label="Classifier"]; out [label="Results"];
              data -> val -> pre -> clu -> rep -> sco -> eli -> clf -> out;
              eli -> clu [label="next level", fontname="Helvetica", fontsize=9, fontcolor="#9AA5BD",
                          constraint=false];
            }""", width="stretch")
            st.caption("The four highlighted steps are repeated at every level on the training "
                       "samples of a split.")
        a, b = st.columns(2, gap="medium")
        with a, st.container(border=True):
            st.markdown("**Quick start**")
            for i, (title, text) in enumerate(QUICK_START, 1):
                st.markdown(f"**{i}. {title}.** {text}")
        with b, st.container(border=True):
            st.markdown("**Presets**")
            st.markdown("\n".join(f"- **{k}:** {v}" for k, v in rt.PRESET_NOTES.items()))
            st.caption("Three further presets cover a two-level partition and intra-cluster "
                       "pruning.")


def page_data():
    raw = st.session_state.get("raw")
    left, right = st.columns([1, 2.6], gap="medium")
    with left, st.container(border=True, key="panel"):
        st.markdown("<div class='rce-title'>1 · Data</div>", unsafe_allow_html=True)
        st.write("Load one table with one row per sample, one column per gene and one column "
                 "with the class label.")
        if raw is None:
            sub("Upload")
            st.file_uploader("Expression table (CSV, TSV, TXT, XLSX)",
                             type=["csv", "tsv", "txt", "xlsx"], key="data_upload",
                             on_change=on_upload)
            sub("Or")
            st.button("Load the example dataset", on_click=load_example, width="stretch",
                      icon=":material/science:", help="Simulated data: 80 samples, 600 genes.")
        else:
            sub("Loaded file")
            st.markdown(f"<div class='rce-ok'>{raw[1]}</div>", unsafe_allow_html=True)
            st.checkbox("Genes are in rows (transpose the table)", key="data.transpose")
            st.button("Remove dataset", on_click=remove_dataset, width="stretch",
                      icon=":material/delete:")
        status_block()
        if st.session_state.get("xy") is not None:
            next_button("Data")
    with right:
        how_box("How to load data",
                "<b>1.</b> Upload a table or load the example. <b>2.</b> Choose the label "
                "column and the two classes to compare. <b>3.</b> Mark columns that are not "
                "genes, such as sample IDs. <b>4.</b> Check the counts below, then continue to "
                "Preprocess.",
                ["Columns that are not numeric are ignored automatically.",
                 "Missing values may be left empty; they are imputed in the Preprocess stage.",
                 "If genes are in rows, tick 'Genes are in rows' after the upload."])
        if raw is None:
            with st.container(border=True, key="main_card"):
                st.markdown("**Expected format**")
                st.dataframe(pd.DataFrame({"sample": ["S001", "S002", "S003"],
                                           "gene_0001": [7.21, 6.98, 8.02],
                                           "gene_0002": [10.4, 11.1, 9.87],
                                           "…": ["…", "…", "…"],
                                           "class": ["case", "control", "case"]}),
                             hide_index=True)
            return
        try:
            df = parse_table(raw[0], raw[1], st.session_state["data.transpose"])
        except Exception as e:                                # noqa: BLE001
            st.error(f"The file could not be read: {e}")
            return
        cols = list(df.columns)
        if st.session_state["data.label"] not in cols:
            st.session_state["data.label"] = next(
                (c for c in cols if c.lower() in ("class", "label", "type", "group")), cols[-1])
        with st.container(border=True, key="main_card"):
            st.markdown("**Class label**")
            a, b, c = st.columns(3)
            label_col = a.selectbox("Class label column", cols, key="data.label")
            classes = sorted(df[label_col].astype(str).str.strip().unique())
            if len(classes) < 2:
                st.error("The label column has fewer than two classes.")
                return
            if len(classes) > 50:
                st.error(f"'{label_col}' has {len(classes)} distinct values; it does not look "
                         "like a class label column.")
                return
            words = ("pos", "positive", "1", "case", "patient", "tumor", "tumour", "cancer",
                     "disease")
            if st.session_state["data.pos"] not in classes:
                st.session_state["data.pos"] = next((x for x in classes if x.lower() in words),
                                                    classes[-1])
            pos = b.selectbox("Positive class", classes, key="data.pos",
                              help="Sensitivity is reported for this class.")
            rest = [x for x in classes if x != pos]
            if st.session_state["data.neg"] not in rest:
                st.session_state["data.neg"] = rest[0]
            neg = c.selectbox("Negative class", rest, key="data.neg")
            if len(classes) > 2:
                st.info(f"The label column has {len(classes)} classes. Only the samples of "
                        f"'{pos}' and '{neg}' are used.")
            others = [x for x in cols if x != label_col]
            if st.session_state["data.drop"] is None or any(
                    x not in others for x in st.session_state["data.drop"]):
                st.session_state["data.drop"] = [x for x in others if df[x].dtype == object]
            drop = st.multiselect("Columns to ignore (sample IDs etc.)", others, key="data.drop")
        try:
            X, y, genes, info = prepare(raw[0], raw[1], st.session_state["data.transpose"],
                                        label_col, pos, neg, tuple(drop))
        except Exception as e:                                # noqa: BLE001
            st.session_state["xy"] = None
            st.error(str(e))
            return
        first = st.session_state.get("xy") is None
        st.session_state["xy"] = (X, y, genes, info)
        st.session_state["data_name"] = os.path.splitext(raw[1])[0]
        m = st.columns(5)
        m[0].metric("Samples", info["n_samples"])
        m[1].metric("Genes", info["n_genes"])
        m[2].metric(f"Positive · {pos}", info["n_positive"])
        m[3].metric(f"Negative · {neg}", info["n_negative"])
        m[4].metric("Missing values", info["n_missing"])
        small = min(info["n_positive"], info["n_negative"])
        if small < 5:
            st.warning("The smaller class has fewer than 5 samples; stratified splitting may fail.")
        elif info["n_samples"] < 30:
            st.info("With fewer than 30 samples a 10% test set has 2 or 3 samples. See the tips "
                    "on the Validation tab of the Preprocess stage.")
        with st.container(border=True):
            st.markdown(f"**Preview** · {df.shape[0]} rows × {df.shape[1]} columns")
            st.dataframe(df.iloc[:6, :10], width="stretch")
        if first:
            st.rerun()                     # refresh the status in the left panel


def page_stage(stage):
    num = next(n[3] for n in NAV if n[0] == stage)
    left, right = st.columns([1, 2.6], gap="medium")
    with left, st.container(border=True, key="panel"):
        st.markdown(f"<div class='rce-title'>{num} · {stage}</div>", unsafe_allow_html=True)
        st.write(STAGE_TEXT[stage])
        method_block()
        status_block()
        next_button(stage)
    with right:
        sections = STAGE_SECTIONS[stage]
        tabs = st.tabs([SECTION_NAME[s] for s in sections])
        for tab, prefix in zip(tabs, sections):
            with tab:
                info = STEP_HELP[prefix]
                a, b = st.columns([1.25, 1], gap="medium")
                with a, st.container(border=True, key=f"card_{prefix}"):
                    st.markdown("**Settings**")
                    cfg = current_config()
                    shown = [p for p in rt.PARAMS
                             if p["key"].startswith(prefix + ".") and rt.visible(p, cfg)]
                    if shown:
                        cols = st.columns(2)
                        for i, p in enumerate(shown):
                            with cols[i % 2]:
                                widget(p)
                    else:
                        st.info("This step has no settings with the current choices on the "
                                "Scoring stage.")
                    if prefix == "eli":
                        cfg = current_config()
                        if cfg["eli.scheme"] == "schedule" or (
                                cfg["eli.scheme"] == "intra_prune" and cfg["eli.prune_k"] == "schedule"):
                            try:
                                sched = rt.parse_schedule(cfg)
                                st.success("Schedule: " + ", ".join(map(str, sched))
                                           + f" ({len(sched) - 1} levels)")
                            except ValueError as e:
                                st.error(str(e))
                with b:
                    how_box(f"How {SECTION_NAME[prefix].lower()} works", info["what"])
                    how_box("Tips", "", info["tips"])


def page_run():
    cfg = current_config()
    problems = rt.validate(cfg)
    xy = st.session_state.get("xy")
    n_splits = n_splits_of(cfg)
    left, right = st.columns([1, 2.6], gap="medium")
    with left, st.container(border=True, key="panel"):
        st.markdown("<div class='rce-title'>6 · Run</div>", unsafe_allow_html=True)
        st.write("Check the dataset and the settings, then start the run.")
        sub("Checks")
        if xy is None:
            st.markdown("<div class='rce-no'>No dataset loaded. Open the Data stage.</div>",
                        unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='rce-ok'>Dataset: {st.session_state.get('data_name', 'data')} "
                        f"({xy[3]['n_samples']} × {xy[3]['n_genes']})</div>",
                        unsafe_allow_html=True)
        if problems:
            for msg in problems:
                st.error(msg)
        else:
            st.markdown("<div class='rce-ok'>The settings are valid.</div>",
                        unsafe_allow_html=True)
        method_block()
        st.write("")
        run_clicked = st.button("Run", type="primary", width="stretch",
                                icon=":material/play_arrow:", key="run_button",
                                disabled=bool(problems) or xy is None)
    with right:
        how_box("How to run",
                "<b>1.</b> The checks on the left must be green. <b>2.</b> Press Run; the "
                "progress bar counts the splits. <b>3.</b> When the run has finished, open the "
                "Results stage.",
                ["For a first trial set the MCCV iterations to 5 or 10 (Preprocess, tab Validation).",
                 "The window must stay open during the run.",
                 "The run time grows with the number of splits, the number of filtered genes "
                 "and the number of levels. Per-cluster cross-validation is the slowest scoring.",
                 "'Parallel jobs' on the Validation tab uses several CPU cores.",
                 "Save the settings on the Session page to repeat the run later."])
        m = st.columns(4)
        m[0].metric("Splits", n_splits)
        m[1].metric("Filtered genes", cfg["pre.filter_top_k"] if cfg["pre.filter"] != "none" else "all")
        try:
            uses = cfg["eli.scheme"] == "schedule" or (cfg["eli.scheme"] == "intra_prune"
                                                       and cfg["eli.prune_k"] == "schedule")
            m[2].metric("Levels", len(rt.parse_schedule(cfg)) - 1 if uses else "by rule")
        except ValueError:
            m[2].metric("Levels", "–")
        m[3].metric("Parallel jobs", cfg["val.n_jobs"])
        if run_clicked:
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
                st.button("Open the results", on_click=go, args=("Results",), type="primary",
                          icon=":material/monitoring:")
            except Exception as e:                            # noqa: BLE001
                bar.empty()
                st.error(f"The run stopped with an error: {e}")
        rows = []
        for prefix, _ in rt.SECTIONS:
            for p in rt.PARAMS:
                if p["key"].startswith(prefix + ".") and rt.visible(p, cfg):
                    v = cfg[p["key"]]
                    rows.append(dict(Step=SECTION_NAME[prefix], Parameter=p["label"],
                                     Value=p["options"][v] if p["kind"] == "select" else str(v)))
        with st.expander("All settings that will be used"):
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def results_zip(res):
    out = res["out"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("settings.json", json.dumps(
            {"rce_toolbox_version": rt.__version__, "config": res["cfg"],
             "dataset": res["data"], "run": out["info"]}, indent=2, default=str))
        z.writestr("summary_by_level.csv", out["summary"].to_csv(index=False))
        z.writestr("summary_last_level.csv", out["final"].to_csv(index=False))
        z.writestr("results_per_split.csv", out["levels"].to_csv(index=False))
        z.writestr("genes_ranked.csv", out["genes"].to_csv(index=False))
        z.writestr("gene_sets_per_split.csv", out["gene_sets"].to_csv(index=False))
    return buf.getvalue()


def page_results():
    res = st.session_state.get("result")
    left, right = st.columns([1, 2.6], gap="medium")
    with left, st.container(border=True, key="panel"):
        st.markdown("<div class='rce-title'>7 · Results</div>", unsafe_allow_html=True)
        if res is None:
            st.write("No results yet. Start a run in the Run stage.")
            st.button("Go to Run", on_click=go, args=("Run",), width="stretch")
            return
        out, info = res["out"], res["out"]["info"]
        st.write("Performance, gene sets and stability of the last run.")
        sub("Run")
        st.markdown(f"<div class='rce-kv'><b>Dataset:</b> {res['name']}<br>"
                    f"<b>Splits:</b> {info['n_splits']}<br>"
                    f"<b>Total time:</b> {info['total_sec']:.1f} s<br>"
                    f"<b>Log2 applied:</b> {'yes' if info['log2_applied'] else 'no'}</div>",
                    unsafe_allow_html=True)
        sub("Download")
        st.download_button("All results (ZIP)", results_zip(res),
                           file_name=f"rce_results_{res['name']}.zip", mime="application/zip",
                           type="primary", width="stretch", icon=":material/download:")
        st.caption("Tables of every level and split, the gene table and the settings file "
                   "that reproduces the run.")
    summ = out["summary"]
    last = summ.iloc[-1]
    fin = out["final"].set_index("metric")

    def pm(k, f):
        return f"{fin.loc[k, 'mean']:{f}} ± {fin.loc[k, 'std']:{f}}"

    with right:
        if summ["n_splits"].nunique() > 1:
            st.warning("Not all splits reached every step (column n_splits). Means at later "
                       "steps are over fewer splits.")
        m = st.columns(4)
        m[0].metric("AUC · last level", pm("auc", ".3f"))
        m[1].metric("Genes · last level", pm("n_genes", ".1f"))
        m[2].metric("Stability · Nogueira", f"{last['nogueira']:.3f}")
        m[3].metric("AUC · after the filter", f"{summ.iloc[0]['auc_mean']:.3f}")
        t_sum, t_lev, t_gen, t_help = st.tabs(["Summary", "By level", "Genes",
                                               "How to read the results"])
        with t_sum:
            m2 = st.columns(6)
            m2[0].metric("Accuracy", f"{fin.loc['accuracy', 'mean']:.3f}")
            m2[1].metric("Sensitivity", f"{fin.loc['sensitivity', 'mean']:.3f}")
            m2[2].metric("Specificity", f"{fin.loc['specificity', 'mean']:.3f}")
            m2[3].metric("Balanced acc.", f"{fin.loc['balanced_accuracy', 'mean']:.3f}")
            m2[4].metric("MCC", f"{fin.loc['mcc', 'mean']:.3f}")
            m2[5].metric("Selection s / split", f"{fin.loc['selection_sec', 'mean']:.2f}")
            st.caption("Values are means over the splits at the last level each split reached. "
                       "No level is chosen by test performance.")
            c1, c2 = st.columns(2)
            metric = c1.selectbox("Metric to plot", METRICS, index=0)
            xaxis = c2.selectbox("Horizontal axis", ["step", "mean number of genes"], index=0)
            plot = summ[["step", "n_genes_mean", f"{metric}_mean"]].rename(
                columns={f"{metric}_mean": metric, "n_genes_mean": "mean number of genes"})
            g1, g2 = st.columns(2)
            with g1, st.container(border=True):
                st.markdown(f"**Mean test {metric} by level**")
                st.line_chart(plot, x=xaxis, y=metric, x_label=xaxis, y_label=metric,
                              color=ACCENT, height=300)
            with g2, st.container(border=True):
                st.markdown("**Mean number of genes by level**")
                st.line_chart(plot, x="step", y="mean number of genes", x_label="step",
                              y_label="genes", color=ACCENT, height=300)
        with t_lev:
            show = ["step", "level", "n_splits", "n_genes_mean", "n_genes_std"] + \
                   [f"{k}_{s}" for k in METRICS for s in ("mean", "std")] + \
                   ["jaccard", "nogueira", "selection_sec_mean"]
            st.dataframe(summ[show].round(4), width="stretch", hide_index=True)
            st.caption("Step 0 (level 'filter') is the gene set after the gene filter. With a "
                       "cluster schedule the level is the number of clusters kept.")
        with t_gen:
            g = out["genes"]
            top = g.sort_values("final_set_frequency", ascending=False).head(20)
            if top["final_set_frequency"].max() > 0:
                with st.container(border=True):
                    st.markdown("**Genes most often in the last gene set**")
                    st.bar_chart(top.set_index("gene")["final_set_frequency"], horizontal=True,
                                 x_label="fraction of splits", y_label="", color=ACCENT)
            gshow = g.head(200).round(4)
            gshow["rra_score"] = g["rra_score"].head(200).map("{:.2e}".format)
            st.markdown("**Gene table** · first 200 rows; the ZIP holds all genes")
            st.dataframe(gshow, width="stretch", hide_index=True)
        with t_help:
            how_box("Terms used in the results", "",
                    [f"<b>{k}.</b> {v}" for k, v in GLOSSARY])


def page_session():
    left, right = st.columns([1, 2.6], gap="medium")
    with left, st.container(border=True, key="panel"):
        st.markdown("<div class='rce-title'>Session</div>", unsafe_allow_html=True)
        st.write("Save the current settings to a file, load a saved file, or return to the "
                 "defaults.")
        sub("Save")
        st.download_button("Save settings (JSON)",
                           json.dumps({"rce_toolbox_version": rt.__version__,
                                       "config": current_config()}, indent=2),
                           file_name="rce_settings.json", mime="application/json",
                           width="stretch", icon=":material/save:")
        sub("Load")
        st.file_uploader("Settings file (JSON)", type=["json"], key="cfg_upload",
                         on_change=load_config_file)
        sub("Reset")
        st.button("Reset all settings", on_click=reset_settings, width="stretch",
                  icon=":material/restart_alt:")
        if st.session_state.get("cfg_msg"):
            st.caption(st.session_state["cfg_msg"])
        status_block()
    with right:
        how_box("How to repeat a run",
                "The result ZIP of every run contains <b>settings.json</b>. Load that file "
                "here, load the same dataset in the Data stage and press Run. The same seed "
                "gives the same splits, so the results are reproduced.")
        cfg = current_config()
        rows = []
        for prefix, _ in rt.SECTIONS:
            for p in rt.PARAMS:
                if p["key"].startswith(prefix + ".") and rt.visible(p, cfg):
                    v = cfg[p["key"]]
                    rows.append(dict(Step=SECTION_NAME[prefix], Parameter=p["label"],
                                     Value=p["options"][v] if p["kind"] == "select" else str(v),
                                     Default="yes" if v == p["default"] else "changed"))
        with st.container(border=True, key="main_card"):
            st.markdown("**Current settings**")
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=520)


def page_help():
    t1, t2, t3, t4, t5, t6 = st.tabs(["Quick start", "Data format", "Steps and presets",
                                      "Reading the results", "Troubleshooting", "About"])
    with t1:
        how_box("Quick start", "", [f"<b>{t}.</b> {x}" for t, x in QUICK_START])
        st.info("Every settings tab has a box that explains the step and a box with tips. The "
                "question mark next to a parameter explains that parameter.")
    with t2:
        how_box("Data format", "",
                ["One table: CSV, TSV, TXT or XLSX.",
                 "One row per sample, one column per gene. If genes are in rows, tick "
                 "'Genes are in rows' after the upload.",
                 "One column with the class label. Two classes are compared; if the column "
                 "has more, two of them are chosen.",
                 "Other columns that are not numeric (sample IDs) are ignored.",
                 "Missing values can be empty cells."])
        st.dataframe(pd.DataFrame({"sample": ["S001", "S002", "S003"],
                                   "gene_0001": [7.21, 6.98, 8.02],
                                   "gene_0002": [10.4, 11.1, 9.87],
                                   "…": ["…", "…", "…"],
                                   "class": ["case", "control", "case"]}),
                     hide_index=True)
    with t3:
        how_box("Steps", "", [f"<b>{SECTION_NAME[p]}.</b> {STEP_HELP[p]['what']}"
                              for p, _ in rt.SECTIONS])
        how_box("Presets", "A preset sets clustering, representative, scoring, elimination "
                           "and classifier. Preprocessing and validation are not changed.",
                [f"<b>{k}:</b> {v}" for k, v in rt.PRESET_NOTES.items()])
    with t4:
        how_box("Terms used in the results", "", [f"<b>{k}.</b> {v}" for k, v in GLOSSARY])
    with t5:
        for q, a in TROUBLESHOOTING:
            with st.expander(q):
                st.write(a)
    with t6:
        how_box(f"RCE Toolbox {rt.__version__}",
                f"Source code and documentation: {REPO_URL}<br>Licence: MIT. The program runs "
                "on this computer; no data are sent elsewhere.<br><br>The presets implement "
                "the methods described in:",
                ["Yousef M, Jung S, Showe LC, Showe MK. Recursive cluster elimination (RCE) "
                 "for classification and feature selection from gene expression data. BMC "
                 "Bioinformatics. 2007;8:144.",
                 "Yousef M, Bulut N, Bakir-Gungor B, Qaqish BF. Enhancing gene expression data "
                 "analysis through SVM-based recursive cluster elimination and weighted center "
                 "approaches. ICSTA'24. 2024; paper 144.",
                 "Bulut N, Qaqish BF, Bakir-Gungor B, Yousef M. Medoid-based SVM-RCE: efficient "
                 "feature selection for high-dimensional gene expression data analysis. "
                 "Applied Sciences. 2026;16:9045."])


if page == "Home":
    page_home()
elif page == "Data":
    page_data()
elif page in STAGE_SECTIONS:
    page_stage(page)
elif page == "Run":
    page_run()
elif page == "Results":
    page_results()
elif page == "Session":
    page_session()
else:
    page_help()
st.markdown(f"<div class='rce-foot'>RCE Toolbox {rt.__version__} · MIT licence · {REPO_URL}</div>",
            unsafe_allow_html=True)
