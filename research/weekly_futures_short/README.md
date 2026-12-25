# Weekly Futures short study

What did the next five weekly closes do after a futures stock met all seven
conditions in the same completed week?

1. Close < SMA 20
2. Close < SMA 50
3. Close < SMA 200
4. Previous week's RSI 9 > its WMA 21
5. RSI 9 < its WMA 21
6. RSI 9 < its EMA 3
7. WMA 21 of RSI 9 below its previous value

```bash
python -m research.weekly_futures_short
```

It only reads the database and writes to the git-ignored `results/` folder.
Classification, missing weeks, exclusions and margins work as described in
[`../weekly_sma20_breakdown/README.md`](../weekly_sma20_breakdown/README.md);
that code is reused, so keep both folders.

- Condition 3 follows the intended rule. When this study was written, the app's
  Futures short scanner used `close > SMA 200`; the report shows that version too.
- Averages are stored as 0 until a stock has enough history. Those weeks are not
  signals, so a stock needs 200 weekly bars first.
- Comparisons: the `> SMA 200` version, a simple SMA 20 break, and any falling
  week already below all three averages. The last one shows what the RSI
  conditions add.
- Uses stored weekly bars only. The first study found no overlapping weeks for
  these stocks and got nearly the same answer from rebuilt weeks.
