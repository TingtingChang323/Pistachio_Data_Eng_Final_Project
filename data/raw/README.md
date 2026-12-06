# Raw source files

Not committed. All source files are stored unchanged in S3 under the same paths as this folder:
`s3://pistachio-project/raw/` (us-east-1).

| Dataset | Path | Size |
|---|---|---|
| ACP reports | `acp/<YYYY-MM>/<YYYY_MM>.pdf` (2025-09 to 2026-10, 14 files) | 3.4 MB |
| USDA PSD | `usda_psd/2026-11-22/psd.xls` | 141 KB |
| FAOSTAT prices | `fao_prices/2026-11-23/FAOSTAT_data_en_11-23-2026.csv` | 19 KB |
| FAOSTAT trade | `fao_trade/2026-11-23/Trade_DetailedTradeMatrix_E_All_Data_(Normalized).zip` | 476 MB |

Download (needs bucket access):

```bash
aws s3 cp s3://pistachio-project/raw/ data/raw/ --recursive
```
