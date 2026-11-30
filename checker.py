import sys
from pathlib import Path
import pandas as pd
import numpy as np
from html import escape

COLUMNS = [
    "station_id", "channel", "start_utc",
    "end_utc", "issue", "action", "note"
]

RANGES = {
    "temp_c": (-60, 60),
    "rh_pct": (0, 100),
    "pressure_hpa": (300, 1100),
    "wind_kmh": (0, 200),
    "wind_dir_deg": (0, 360),
    "rain_mm": (0, 500),
    "ghi_wm2": (0, 1600)
}

REQUIRED = {"timestamp_utc", *RANGES}


def fmt(value):
    if pd.isna(value):
        return ""
    return pd.Timestamp(value).strftime("%Y-%m-%d %H:%M")


def main(pack):

    pack = Path(pack).expanduser().resolve()
    data_dir = pack / "data"

    if not data_dir.is_dir():
        raise SystemExit(f"Data folder not found: {data_dir}")

    files = sorted(data_dir.glob("*.csv"))

    if not files:
        raise SystemExit("No station CSV files found.")

    flags = []
    summaries = []

    def add(station, channel, start, end, issue, action, note):
        flags.append({
            "station_id": station,
            "channel": channel,
            "start_utc": fmt(start),
            "end_utc": fmt(end),
            "issue": issue,
            "action": action,
            "note": note
        })

    metadata_file = pack / "stations.csv"

    metadata = (
        pd.read_csv(metadata_file)
        if metadata_file.exists()
        else pd.DataFrame()
    )

    metadata_ids = (
        set(metadata["station_id"].astype(str))
        if "station_id" in metadata.columns
        else None
    )

    for file in files:

        station = file.stem
        print(f"Checking {station}...")

        df = pd.read_csv(file)

        missing_columns = REQUIRED - set(df.columns)

        if missing_columns:
            raise ValueError(
                f"{station}: missing columns {sorted(missing_columns)}"
            )

        df["timestamp_utc"] = pd.to_datetime(
            df["timestamp_utc"], errors="coerce"
        )

        invalid_ts = df["timestamp_utc"].isna()

        for _ in range(int(invalid_ts.sum())):
            add(
                station, "timestamp_utc", None, None,
                "Invalid timestamp", "exclude",
                "Timestamp could not be parsed."
            )

        df = df.loc[~invalid_ts].copy()
        df = df.sort_values("timestamp_utc")

        if df.empty:
            continue

        start = df["timestamp_utc"].min()
        end = df["timestamp_utc"].max()
        before = len(flags)

        # Duplicate timestamps
        duplicated = df["timestamp_utc"].duplicated(keep=False)

        if duplicated.any():
            d = df.loc[duplicated, "timestamp_utc"]
            add(
                station, "all", d.min(), d.max(),
                "Duplicate timestamps", "keep",
                f"{int(duplicated.sum())} rows have timestamps "
                "already present. Resolve before aggregation."
            )

        # Missing expected timestamps
        actual = pd.DatetimeIndex(
            df["timestamp_utc"].drop_duplicates().sort_values()
        )

        expected = pd.date_range(
            actual.min(), actual.max(), freq="10min"
        )

        missing_times = expected.difference(actual)

        if len(missing_times):

            # Group consecutive missing timestamps
            groups = []
            current = [missing_times[0]]

            for t in missing_times[1:]:
                if t - current[-1] == pd.Timedelta(minutes=10):
                    current.append(t)
                else:
                    groups.append(current)
                    current = [t]

            groups.append(current)

            for group in groups:
                add(
                    station, "all", group[0], group[-1],
                    "Missing 10-minute observations", "keep",
                    f"{len(group)} expected timestamps are absent. "
                    "No values have been imputed."
                )

        # Missing values and physical bounds
        for col, (low, high) in RANGES.items():

            values = pd.to_numeric(df[col], errors="coerce")

            missing = values.isna()

            if missing.any():
                bad = df.loc[missing, "timestamp_utc"]

                add(
                    station, col, bad.min(), bad.max(),
                    "Missing or non-numeric readings", "exclude",
                    f"{int(missing.sum())} readings unavailable "
                    "or non-numeric."
                )

            invalid = values.notna() & (
                (values < low) | (values > high)
            )

            if invalid.any():

                bad = df.loc[invalid, "timestamp_utc"]

                add(
                    station, col, bad.min(), bad.max(),
                    "Outside broad physical screening range",
                    "exclude",
                    f"{int(invalid.sum())} values outside "
                    f"{low} to {high}. Confirm sensor specifications."
                )

        # Consecutive identical values: possible flatline
        for col in RANGES:

            values = pd.to_numeric(df[col], errors="coerce")

            same = values.notna() & values.eq(values.shift())

            run_id = (~same).cumsum()

            runs = same.groupby(run_id).sum()

            long_runs = runs[runs >= 12]

            for group_id in long_runs.index:

                mask = (run_id == group_id) & same
                times = df.loc[mask, "timestamp_utc"]

                add(
                    station, col, times.min(), times.max(),
                    "Possible sensor flatline", "keep",
                    "At least 12 consecutive unchanged readings. "
                    "Could be genuine stable conditions; inspect logger."
                )

        # Abrupt changes using robust median absolute deviation
        for col in RANGES:

            values = pd.to_numeric(df[col], errors="coerce")

            diff = values.diff()
            valid = diff.dropna()

            if len(valid) < 30:
                continue

            median = valid.median()
            mad = (valid - median).abs().median()

            if mad <= 0 or pd.isna(mad):
                continue

            threshold = max(8 * 1.4826 * mad, 0.01)

            unusual = (
                diff.notna() &
                ((diff - median).abs() > threshold)
            )

            if unusual.any():

                times = df.loc[unusual, "timestamp_utc"]

                add(
                    station, col, times.min(), times.max(),
                    "Unusual abrupt changes", "keep",
                    f"{int(unusual.sum())} large first differences "
                    "against robust MAD threshold {threshold:.3f}. "
                    "Weather events may be genuine."
                )

        # Metadata consistency
        if metadata_ids is not None and station not in metadata_ids:
            add(
                station, "metadata", start, end,
                "Station missing from metadata", "keep",
                "Station identifier is absent from stations.csv."
            )

        station_flags = flags[before:]

        summaries.append({
            "station_id": station,
            "observations": len(df),
            "start_utc": fmt(start),
            "end_utc": fmt(end),
            "flags": len(station_flags),
            "exclude": sum(
                x["action"] == "exclude" for x in station_flags
            ),
            "keep": sum(
                x["action"] == "keep" for x in station_flags
            )
        })

    flag_df = pd.DataFrame(flags, columns=COLUMNS)
    summary_df = pd.DataFrame(summaries)

    flag_df.to_csv("flags.csv", index=False)
    summary_df.to_csv("station_summary.csv", index=False)

    # Priority is provisional: exclusion candidates and data gaps
    if not summary_df.empty:

        gap_counts = {}

        for station in summary_df["station_id"]:
            gap_counts[station] = sum(
                f["station_id"] == station and
                f["issue"] == "Missing 10-minute observations"
                for f in flags
            )

        summary_df["gap_events"] = (
            summary_df["station_id"].map(gap_counts)
        )

        summary_df["priority_score"] = (
            summary_df["exclude"] * 3 +
            summary_df["gap_events"] * 2
        )

        summary_df.to_csv("station_summary.csv", index=False)

        ranked = summary_df.sort_values(
            ["priority_score", "exclude", "gap_events"],
            ascending=False
        )

        priority = ranked.iloc[0]
        second = ranked.iloc[1] if len(ranked) > 1 else None

        recommendation = (
            f"Provisional first inspection: {priority['station_id']}. "
            f"Screening score: {priority['priority_score']}. "
            "Verify the flagged periods and logger operation first."
        )

        if second is not None:
            recommendation += (
                f" Second-ranked station: {second['station_id']}."
            )

    else:
        recommendation = "No station results available."

    # Coordinator report
    total = int(summary_df["observations"].sum())
    excluded = int((flag_df["action"] == "exclude").sum())
    kept = int((flag_df["action"] == "keep").sum())

    table = summary_df.to_html(
        index=False, border=0, classes="table"
    )

    flag_table = flag_df.to_html(
        index=False, border=0, classes="table"
    )

    report = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Aeron Network Health Report</title>
<style>
@page {{ size: A4; margin: 14mm; }}
body {{ font-family: Arial, sans-serif; color: #243447;
       max-width: 1000px; margin: 35px auto; }}
h1 {{ font-size: 27px; }}
h2 {{ font-size: 17px; margin-top: 24px; }}
.card {{ background: #edf4f2; padding: 16px;
         border-left: 5px solid #267b68; }}
table {{ border-collapse: collapse; width: 100%;
         font-size: 10px; }}
th,td {{ padding: 7px; border-bottom: 1px solid #ddd;
         text-align: left; }}
th {{ background: #e8eef2; }}
small {{ color: #64748b; }}
</style>
</head>
<body>
<h1>AERON | Weather Network Health</h1>
<small>Six-week station data | Screening report</small>

<div class="card">
<h2>Technician decision</h2>
<p>{escape(recommendation)}</p>
<p>This ranking is a screening priority, not proof of hardware failure.</p>
</div>

<h2>Network overview</h2>
<p>Stations analysed: {len(summary_df)}<br>
Observations: {total:,}<br>
Flags: {len(flag_df)}<br>
Exclusion candidates: {excluded}<br>
Review candidates: {kept}</p>

<h2>Station health</h2>
{table}

<h2>Climate-summary suitability</h2>
<p>Do not automatically discard unusual weather observations.
Exclude only readings that violate defensible physical or
measurement constraints. Review all other flags before use.
The supplied data has not been independently validated against
calibrated reference instruments.</p>

<h2>Important limitations</h2>
<p>The inspected station CSV schema contains weather measurements.
Raw GPS sentences and volunteer maintenance notes were not found
in the inspected data folder. They have not been analysed.
Physical limits are broad screening assumptions and should be
checked against instrument specifications.</p>

<h2>Flag register</h2>
{flag_table}

</body></html>"""

    Path("report.html").write_text(report, encoding="utf-8")

    print("\n========== AERON ANALYSIS COMPLETE ==========")
    print("Stations:", len(summary_df))
    print("Observations:", total)
    print("Flags:", len(flag_df))
    print("Exclusion candidates:", excluded)
    print("Review candidates:", kept)
    print("\n", recommendation)
    print("\nGenerated:")
    print("  flags.csv")
    print("  station_summary.csv")
    print("  report.html")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(
            'Usage: python checker.py "/path/to/data-pack"'
        )

    main(sys.argv[1])
