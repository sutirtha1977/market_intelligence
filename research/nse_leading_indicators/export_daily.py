"""Export NSE daily bars to one Parquet file per year. The database is only read.

Rows are written exactly as stored, with no cleaning. Run from the project root:
    .venv/bin/python -m research.nse_leading_indicators.export_daily
"""

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from research.nse_leading_indicators.db import TABLES, frame, get_engine

OUT = Path(__file__).resolve().parent / "export"
PRICE, SYMBOL, INFO = TABLES["price"], TABLES["symbol"], TABLES["info"]
FIRST_YEAR = 2005
ROWS_PER_CHUNK = 100_000
WORKERS = 3  # small enough for 8 GB of memory

FLOATS = ["open", "high", "low", "close", "adj_close", "turnover_lacs", "deliv_per"]
WHOLE = ["volume", "ttl_trd_qnty", "no_of_trades", "deliv_qty"]
COLUMNS = ["open", "high", "low", "close", "adj_close", "volume", "ttl_trd_qnty",
           "turnover_lacs", "no_of_trades", "deliv_qty", "deliv_per"]
SCHEMA = pa.schema(
    [("symbol", pa.dictionary(pa.int32(), pa.string())), ("date", pa.date32())]
    + [(c, pa.float64() if c in FLOATS else pa.int64()) for c in COLUMNS])
WHERE = "timeframe = '1d' AND date >= make_date(%(y)s, 1, 1) AND date < make_date(%(y)s + 1, 1, 1)"


def export_year(year: int) -> dict:
    names = frame(f"SELECT symbol_id, symbol FROM {SYMBOL} ORDER BY symbol_id")
    position = {sid: i for i, sid in enumerate(names["symbol_id"])}
    dictionary = pa.array(names["symbol"].tolist(), pa.string())
    path = OUT / f"nse_daily_{year}.parquet"
    partial = path.with_suffix(".partial")

    conn = get_engine().raw_connection()
    try:
        with conn.cursor(name=f"export_{year}") as cur, \
                pq.ParquetWriter(partial, SCHEMA, compression="zstd") as writer:
            cur.itersize = ROWS_PER_CHUNK
            cur.execute(f"SELECT symbol_id, date, {', '.join(COLUMNS)} FROM {PRICE} "
                        f"WHERE {WHERE} ORDER BY symbol_id, date", {"y": year})
            while rows := cur.fetchmany(ROWS_PER_CHUNK):
                ids, *rest = zip(*rows, strict=True)
                symbol = pa.DictionaryArray.from_arrays(
                    pa.array([position[i] for i in ids], pa.int32()), dictionary)
                writer.write_table(pa.Table.from_arrays(
                    [symbol] + [pa.array(v, f.type) for v, f in zip(rest, list(SCHEMA)[1:], strict=True)],
                    schema=SCHEMA))
    finally:
        conn.close()
    partial.replace(path)
    return verify(year, path)


def verify(year: int, path: Path) -> dict:
    """Compare the finished file with a fresh database query."""
    sums = ", ".join(f"sum({c})::float8 {c}" for c in COLUMNS)
    db = frame(f"SELECT count(*) n, count(DISTINCT symbol_id) symbols, min(date) lo, max(date) hi, {sums} "
               f"FROM {PRICE} WHERE {WHERE}", {"y": year}).iloc[0]
    table = pq.read_table(path)
    dates = pc.min_max(table["date"]).as_py()
    same = (table.num_rows == db["n"] and pc.count_distinct(table["symbol"].cast(pa.string())).as_py() == db["symbols"]
            and dates["min"] == db["lo"] and dates["max"] == db["hi"])
    bad = [c for c in COLUMNS
           if abs(float(pc.sum(table[c]).as_py()) - db[c]) > 1e-9 * max(1.0, abs(db[c]))]
    return {"year": year, "file": path.name, "db_rows": int(db["n"]), "file_rows": table.num_rows,
            "symbols": int(db["symbols"]), "MB": round(path.stat().st_size / 1e6, 2),
            "ok": bool(same and not bad), "bad_sums": ",".join(bad)}


def export_symbols() -> dict:
    d = frame(f'SELECT s.symbol, s.name, s.exchange, s.series, i.sector, i.industry, '
              f'i."sectorDisp" sector_display, i."industryDisp" industry_display '
              f"FROM {SYMBOL} s LEFT JOIN {INFO} i USING (symbol_id) ORDER BY s.symbol")
    path = OUT / "symbols.parquet"
    pq.write_table(pa.Table.from_pandas(d, preserve_index=False), path, compression="zstd")
    count = int(frame(f"SELECT count(*) n FROM {SYMBOL}")["n"].iloc[0])
    return {"db_rows": count, "file_rows": pq.read_metadata(path).num_rows,
            "with_sector": int(d["sector"].fillna("").ne("").sum()),
            "with_industry": int(d["industry"].fillna("").ne("").sum()),
            "MB": round(path.stat().st_size / 1e6, 3)}


def main():
    OUT.mkdir(exist_ok=True)
    last = int(frame(f"SELECT extract(year FROM max(date))::int y FROM {PRICE} WHERE timeframe='1d'")["y"].iloc[0])
    print("symbols:", export_symbols(), flush=True)
    results = []
    with ProcessPoolExecutor(WORKERS, mp_context=get_context("spawn")) as pool:
        for r in pool.map(export_year, range(last, FIRST_YEAR - 1, -1)):
            results.append(r)
            print(r, flush=True)
    total = int(frame(f"SELECT count(*) n FROM {PRICE} WHERE timeframe='1d' AND date >= '{FIRST_YEAR}-01-01'")["n"].iloc[0])
    rows = sum(r["file_rows"] for r in results)
    size = sum(f.stat().st_size for f in OUT.glob("*.parquet"))
    print(f"total rows: database {total}, files {rows} | total size {size / 1e6:.1f} MB | "
          f"all checks passed: {rows == total and all(r['ok'] for r in results)}")


if __name__ == "__main__":
    main()
