import pandas as pd
from pathlib import Path

root = Path("data")
files = list(root.rglob("*"))
csvs = [f for f in files if f.suffix.lower() == ".csv"]

print("\n========== AERON DATA INSPECTION ==========")
print("Total files:", len([f for f in files if f.is_file()]))
print("CSV files:", len(csvs))

inventory = []

for file in csvs:
    try:
        df = pd.read_csv(file)
        print(f"\nFILE: {file}")
        print("Rows:", len(df))
        print("Columns:", list(df.columns))
        print("Missing values:", df.isna().sum().sum())
        print("Duplicate rows:", df.duplicated().sum())

        inventory.append({
            "file": str(file),
            "rows": len(df),
            "columns": ", ".join(df.columns.astype(str)),
            "missing_values": df.isna().sum().sum(),
            "duplicate_rows": df.duplicated().sum()
        })
    except Exception as e:
        print("ERROR:", e)

pd.DataFrame(inventory).to_csv("data_inventory.csv", index=False)
print("\nInventory saved: data_inventory.csv")
print("\n========== INSPECTION COMPLETE ==========")
