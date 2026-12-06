import streamlit as st

import db

st.title("Pipeline status")
st.caption("Live state of each layer: source snapshots (bronze), clean tables (silver), serving tables "
           "(gold), and the data checks.")

st.subheader("Source snapshots")
st.dataframe(db.sql_frame("""
    SELECT 'USDA PSD' AS dataset, snapshot_id, manifest ->> 'retrieved_on' AS retrieved_on
    FROM raw.usda_psd_snapshots
    UNION ALL SELECT 'FAOSTAT trade', snapshot_id, manifest ->> 'retrieved_on' FROM raw.fao_trade_snapshots
    UNION ALL SELECT 'FAOSTAT prices', snapshot_id, manifest ->> 'retrieved_on' FROM raw.fao_prices_snapshots
    UNION ALL SELECT 'ACP', string_agg(report_month, ', ' ORDER BY report_month), max(report_month)
    FROM raw.acp_reports
    ORDER BY 1, 3
"""), hide_index=True, width="stretch")

st.subheader("Tables by layer")
counts = db.sql_frame("""
    SELECT CASE t.table_schema WHEN 'raw' THEN 'bronze (raw)' WHEN 'clean' THEN 'silver (clean)'
                ELSE 'gold (serving)' END AS layer,
           t.table_schema || '.' || t.table_name AS table_name,
           (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I.%I',
                  t.table_schema, t.table_name), false, true, '')))[1]::text::bigint AS row_count
    FROM information_schema.tables AS t
    WHERE t.table_schema IN ('raw', 'clean', 'serving')
    ORDER BY t.table_schema = 'serving', t.table_schema = 'clean', t.table_name
""")
missing = db.missing_serving_tables()
for table in missing:
    counts.loc[len(counts)] = ["gold (serving)", f"serving.{table}", None]
cols = st.columns(2)
for col, layer in zip(cols, ["bronze (raw)", "silver (clean)"]):
    with col:
        st.markdown(f"**{layer.title()}**")
        st.dataframe(counts[counts.layer == layer].drop(columns="layer"), hide_index=True, width="stretch")
gold = counts[counts.layer == "gold (serving)"].drop(columns="layer").copy()
gold["status"] = gold.table_name.map(lambda n: "not published: built live in the app"
                                     if n.split(".", 1)[1] in missing else "published")
st.markdown("**Gold (Serving)**")
st.dataframe(gold, hide_index=True, width="stretch")

st.subheader("Data checks")
st.caption("Runs `sql/serving/checks.sql` live. Read-only; unpublished tables are checked as built in the app.")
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
