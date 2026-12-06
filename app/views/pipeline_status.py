import streamlit as st

import db
from src.analysis import loaders

st.title("Pipeline status")
st.caption("Live state of each layer: source snapshots (bronze), clean tables (silver), serving tables "
           "(gold), and the data checks.")

st.subheader("Source snapshots")
st.dataframe(loaders.read_metadata("source_snapshots"), hide_index=True, width="stretch")

st.subheader("Tables by layer")
counts = loaders.read_metadata("layer_row_counts")
cols = st.columns(3)
for col, layer in zip(cols, ["bronze (raw)", "silver (clean)", "gold (serving)"]):
    with col:
        st.markdown(f"**{layer.title()}**")
        st.dataframe(counts[counts.layer == layer].drop(columns="layer"), hide_index=True, width="stretch")

st.subheader("Data checks")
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

st.subheader("Run the pipeline")
st.markdown("From the repository root (writing raw and clean tables needs the `postgres` user):")
st.code("python -m src.pipeline --dry-run              # list the steps\n"
        "python -m src.pipeline                        # everything\n"
        "python -m src.pipeline --stages serving checks  # rebuild gold only", language="bash")
