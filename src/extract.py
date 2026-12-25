"""Recover the source tables from the original Power BI file and write tidy CSVs to data/.

Usage: python src/extract.py "<path to PowerBi_capstone_supplychain.pbix>"
"""
import sys
import pandas as pd
from pbixray import PBIXRay
from config import DATA

m = PBIXRay(sys.argv[1])
table = lambda name: m.get_table(f"supplychain {name}")

moves = table("movement_data")[["Movement_Id", "Payload"]].drop_duplicates("Movement_Id")
c = table("cycle_data").merge(moves, on="Movement_Id", how="left").rename(columns={
    "Machine_Name": "machine", "Cycle_Type": "cycle_type", "Source Location": "source", "Destination Location": "destination",
    "CYCLE START TIME": "start_time", "CYCLE END TIME": "end_time", "Payload": "payload_kg", "Source Wait Time": "queue_sec"})
c["cycle_type"] = c.cycle_type.map({"TruckCycle": "truck", "LoaderCycle": "loader"})
for k in ("start_time", "end_time"):
    c[k] = c[k].dt.round("s")
c = c.drop_duplicates(["machine", "cycle_type", "start_time", "end_time", "source", "destination"]).sort_values(["start_time", "machine", "end_time"])
c.insert(0, "cycle_id", range(1, len(c) + 1))
c[["cycle_id", "machine", "cycle_type", "source", "destination", "start_time", "end_time", "payload_kg", "queue_sec"]].to_csv(DATA / "cycles.csv", index=False, na_rep="\\N")

d = table("delay_data").rename(columns={"Delay OID": "delay_id", "Machine_Name": "machine", "Delay Class Name": "delay_class",
    "Delay Class Category Name": "category", "Delay_Start_Timestamp": "start_time", "Delay_Finish_Timestamp": "end_time"}).drop_duplicates("delay_id")
for k in ("start_time", "end_time"):
    d[k] = d[k].dt.round("s")
d["cause"] = d.delay_class.str.replace(r"^\d+[_ ]", "", regex=True).str.replace("_", " ")
d.sort_values(["start_time", "delay_id"])[["delay_id", "machine", "cause", "category", "start_time", "end_time"]].to_csv(DATA / "delays.csv", index=False, na_rep="\\N")

e = table("equipment_master")[["Name", "Class", "Type_Id"]].merge(table("equipmenttypemaster"), on="Type_Id")
e = e.groupby("Name").agg(model=("Class", "first"), machine_type=("Equipment_Type", "first")).reset_index().rename(columns={"Name": "machine"})
e["machine_type"] = e.machine_type.str.replace(" Classes| Class| Unit", "", regex=True)
e.to_csv(DATA / "machines.csv", index=False, na_rep="\\N")
print(len(c), "cycles,", len(d), "delays,", len(e), "machines")
