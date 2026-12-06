"""Data explorer: each pipeline layer as stored in PostgreSQL, the quality findings, and the checks."""

import streamlit as st

import db
from src.analysis import loaders

LAYERS = {
    "raw": "Source values exactly as extracted: one JSON payload per source row, nothing dropped.",
    "clean": "Typed and validated: keys enforced, quality issues fixed or flagged.",
    "serving": "Shaped for the research questions: joined, aggregated, and checked.",
}
LAYER_LABELS = {"raw": "bronze (raw)", "clean": "silver (clean)", "serving": "gold (serving)"}
DATASET_NAMES = {"acp": "ACP reports", "usda_psd": "USDA PSD", "fao_trade": "FAOSTAT trade",
                 "fao_prices": "FAOSTAT prices"}
SAMPLE_ROWS = 10

st.title("Data explorer")
st.caption("The data at each stage of the pipeline, read live from PostgreSQL.")

row_counts = loaders.read_metadata("layer_row_counts")
layers_tab, tables_tab, quality_tab, checks_tab = st.tabs(["Layers", "Tables", "Quality", "Checks"])

with layers_tab:
    st.subheader("Source snapshots")
    st.dataframe(loaders.read_metadata("source_snapshots"), hide_index=True, width="stretch")

    st.subheader("Tables by layer")
    for column, label in zip(st.columns(3), LAYER_LABELS.values()):
        with column:
            st.markdown(f"**{label.title()}**")
            st.dataframe(row_counts[row_counts.layer == label].drop(columns="layer"),
                         hide_index=True, width="stretch")

    st.subheader("Run the pipeline")
    st.markdown("From the repository root (writing raw and clean tables needs the `postgres` user):")
    st.code("python -m src.pipeline --dry-run                # list the steps\n"
            "python -m src.pipeline                          # everything\n"
            "python -m src.pipeline --stages serving checks  # rebuild gold only", language="bash")

with tables_tab:
    columns = loaders.read_metadata("table_columns")
    schema = st.radio("Layer", list(LAYERS), horizontal=True, format_func=lambda s: LAYER_LABELS[s].title())
    st.caption(LAYERS[schema])
    table_name = st.selectbox("Table", columns.loc[columns.table_schema == schema, "table_name"].unique())

    row_count = row_counts.loc[row_counts.table_name == f"{schema}.{table_name}", "row_count"].iloc[0]
    st.markdown(f"`{schema}.{table_name}` · {row_count:,} rows")
    left, right = st.columns([1, 3])
    with left:
        st.markdown("**Columns**")
        table_columns = columns[(columns.table_schema == schema) & (columns.table_name == table_name)]
        st.dataframe(table_columns[["column_name", "data_type"]], hide_index=True, width="stretch")
    with right:
        st.markdown(f"**First {SAMPLE_ROWS} rows**")
        st.dataframe(loaders.sample_rows(schema, table_name, SAMPLE_ROWS), hide_index=True, width="stretch")

with quality_tab:
    st.subheader("Source data quality")
    st.caption("Findings each dataset's clean step writes to `data/quality/<dataset>/quality_log.csv`. "
               "Records are summed over batches (ACP has one batch per report month).")
    findings = loaders.quality_findings()
    dataset = st.radio("Dataset", list(DATASET_NAMES), horizontal=True, format_func=lambda d: DATASET_NAMES[d])
    hide_passed = st.toggle("Hide checks that passed", value=True)

    shown = findings[findings.dataset == dataset]
    if hide_passed:
        shown = shown[shown.status != "pass"]
    by_check = (shown.groupby(["phase", "table", "check", "status", "severity", "decision"], dropna=False, sort=False)
                .agg(records=("records", "sum"), batches=("batch", "nunique")).reset_index())
    by_check = by_check[["phase", "table", "check", "status", "severity", "records", "batches", "decision"]]
    st.dataframe(by_check.dropna(axis="columns", how="all"), hide_index=True, width="stretch")
    with st.expander("Every batch"):
        st.dataframe(shown.dropna(axis="columns", how="all"), hide_index=True, width="stretch")

    st.subheader("Serving-layer decisions")
    st.caption("Records affected by choices made when building the serving tables "
               "(`sql/pipeline_metadata/serving_decisions.sql`).")
    st.dataframe(loaders.read_metadata("serving_decisions"), hide_index=True, width="stretch")

with checks_tab:
    st.caption("Runs `sql/quality_checks/serving_checks.sql` live. Read-only.")
    if st.button("Run checks now", type="primary"):
        with st.spinner("Running checks..."):
            checks = db.run_serving_checks()
        failed = checks[checks.status == "FAIL"]
        if failed.empty:
            st.success(f"All {len(checks)} checks passed.", icon="✅")
        else:
            st.error(f"{len(failed)} of {len(checks)} checks failed.", icon="❌")
        st.dataframe(checks, hide_index=True, width="stretch")
