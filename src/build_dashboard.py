"""Build the Power BI project files. Data comes from MySQL, the SQL results and the model outputs."""
import base64
import json
import shutil
import zlib
import numpy as np
import pandas as pd
from config import DATA, MODELS, ROOT, engine
from features import build

PB, NAME = ROOT / "powerbi", "HaulFleet"
SM, RP = PB / f"{NAME}.SemanticModel", PB / f"{NAME}.Report"
for old in (SM, RP):
    shutil.rmtree(old, ignore_errors=True)


def put(p, s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s if isinstance(s, str) else json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")


# data
db = engine()
site = lambda s: s.str.replace("DS_", "", regex=False).str.replace("_", " ")
res = lambda k: pd.read_csv(ROOT / f"sql/results/{k}.csv")
t = pd.read_sql("SELECT t.*, q.loading_unit, q.queue_min FROM trips t LEFT JOIN trip_loads q USING (cycle_id) ORDER BY start_time, cycle_id", db)
for k in ("minutes", "typical_min"):
    t[k] = t[k].astype(float)
loss = pd.read_sql("SELECT cycle_id, cause, lost_min FROM trip_loss", db)
x = build(t, pd.read_sql("SELECT * FROM cycles", db), pd.read_sql("SELECT * FROM delays", db))
pred = pd.read_csv(DATA / "test_predictions.csv").set_index("cycle_id")
bands = ["0-6 h", "6-12 h", "12-18 h", "18-24 h", "24-30 h", "30+ h"]
trips = pd.DataFrame({
    "Cycle ID": t.cycle_id, "Truck": t.truck, "Source": site(t.source), "Route": site(t.source) + " to " + site(t.destination),
    "Day": t.start_time.dt.strftime("%d %b"), "Hour": t.start_time.dt.hour, "Start": t.start_time.dt.strftime("%d %b %H:%M"),
    "Minutes": t.minutes.round(2), "Typical Minutes": t.typical_min.round(2), "Tonnes": t.tonnes.round(1), "Late": t.is_late.astype(int),
    "Lost Minutes": ((t.minutes - t.typical_min) * t.is_late).round(2), "Loading Unit": t.loading_unit, "Queue Minutes": t.queue_min.round(2),
    "Hours Since Refuel": pd.cut(x.hours_since_refuel, [-1, 6, 12, 18, 24, 30, 999], labels=bands, right=False).astype(object).where(x.hours_since_refuel.notna(), "Unknown"),
    "Refuel Order": pd.cut(x.hours_since_refuel, [-1, 6, 12, 18, 24, 30, 999], labels=False, right=False).fillna(9).astype(int),
    "Risk": t.cycle_id.map(pred.risk).round(4), "Risk Band": t.cycle_id.map(pred.risk_band)})
MAIN = {"Queue at shovel": "Queue at shovel", "Refuelling": "Refuelling", "Unscheduled Maintenance": "Unplanned maintenance", "Behind Delayed Machine": "Behind a delayed machine",
        "Emergency/Incident": "Emergency or incident", "No cause recorded": "No cause recorded"}
loss = pd.DataFrame({"Cycle ID": loss.cycle_id, "Cause": loss.cause.map(MAIN).fillna("Other logged delays"), "Lost Min": loss.lost_min.astype(float).round(3)})
loss = loss.groupby(["Cycle ID", "Cause"], as_index=False)["Lost Min"].sum().round(3)
f = res("17_truck_fleet")
trucks = pd.DataFrame({"Truck": f.truck, "Availability": f.availability_pct / 100, "Performance": f.performance_pct / 100})
LABEL = {"destination": "Destination", "hours_since_refuel": "Hours since refuel", "source": "Source", "route_pace_1h": "Recent pace on route", "trucks_from_source": "Trucks from source",
         "trucks_to_destination": "Trucks to destination", "source_queue_1h": "Recent queue at source", "trucks_on_route": "Trucks on route", "min_since_load": "Time since last load", "hour": "Hour of day",
         "units_stopped": "Shovels stopped"}
im = pd.read_csv(MODELS / "importance.csv")
drivers = pd.DataFrame({"Driver": im.feature.map(LABEL), "Weight": im.auc_drop}).dropna().head(9)
g = pd.read_csv(MODELS / "gains.csv")
gains = pd.DataFrame({"Checked": g.trips_flagged_pct, "Found": g.late_trips_found_pct, "Random": g.trips_flagged_pct})

I, D, S = "int64", "double", "string"
TABLES = {
    "Trips": (trips, {"Cycle ID": I, "Truck": S, "Source": S, "Route": S, "Day": S, "Hour": I, "Start": S, "Minutes": D, "Typical Minutes": D, "Tonnes": D, "Late": I, "Lost Minutes": D,
                      "Loading Unit": S, "Queue Minutes": D, "Hours Since Refuel": S, "Refuel Order": I, "Risk": D, "Risk Band": S}),
    "Losses": (loss, {"Cycle ID": I, "Cause": S, "Lost Min": D}), "Trucks": (trucks, {"Truck": S, "Availability": D, "Performance": D}),
    "Drivers": (drivers, {"Driver": S, "Weight": D}), "Gains": (gains, {"Checked": I, "Found": D, "Random": D})}
VISIBLE = {("Trips", c) for c in ("Truck", "Source", "Route", "Day", "Hour", "Start", "Loading Unit", "Hours Since Refuel", "Risk Band")} | {("Losses", "Cause"), ("Trucks", "Truck"), ("Drivers", "Driver"), ("Gains", "Checked")}
q = lambda n: n if n.replace("_", "").isalnum() else f"'{n}'"


def m_source(df, types):
    out = df.copy()
    for c, ty in types.items():
        if ty == I:
            out[c] = out[c].astype("Int64")
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    b64 = base64.b64encode(z.compress(out.to_csv(index=False).encode()) + z.flush()).decode()
    conv = ", ".join('{"%s", %s}' % (c, {I: "Int64.Type", D: "type number", S: "type text"}[ty]) for c, ty in types.items())
    return ["let", f'    Raw = Binary.Decompress(Binary.FromText("{b64}", BinaryEncoding.Base64), Compression.Deflate),',
            "    Rows = Table.PromoteHeaders(Csv.Document(Raw, [Delimiter = \",\", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]), [PromoteAllScalars = true]),",
            '    Blanks = Table.ReplaceValue(Rows, "", null, Replacer.ReplaceValue, Table.ColumnNames(Rows)),',
            f'    Typed = Table.TransformColumnTypes(Blanks, {{{conv}}}, "en-US")', "in", "    Typed"]


SIGN = "+0.0;-0.0;0.0"
MEASURES = [
    ("Trip Count", "COUNTROWS ( Trips )", "#,0"), ("Tonnes Hauled", "SUM ( Trips[Tonnes] )", "#,0"), ("Trip Hours", "SUM ( Trips[Minutes] ) / 60", "#,0"),
    ("Late Trips", "SUM ( Trips[Late] )", "#,0"), ("Late %", "DIVIDE ( [Late Trips], [Trip Count] )", "0.0%"), ("Lost Hours", "SUM ( Trips[Lost Minutes] ) / 60", "#,0"),
    ("Lost Time %", "DIVIDE ( [Lost Hours], [Trip Hours] )", "0.0%"), ("Tonnes per Hour", "DIVIDE ( [Tonnes Hauled], [Trip Hours] )", "#,0"),
    ("Hours Lost by Cause", "SUM ( Losses[Lost Min] ) / 60", "#,0"), ("Average Queue (min)", "AVERAGE ( Trips[Queue Minutes] )", "0.0"),
    ("Queue Hours", "SUM ( Trips[Queue Minutes] ) / 60", "#,0"), ("Usual Minutes", "DIVIDE ( SUM ( Trips[Typical Minutes] ), [Trip Count] )", "0.0"),
    ("Hours Lost, Top Routes", "IF ( RANKX ( ALLSELECTED ( Trips[Route] ), [Lost Hours] ) <= 12, [Lost Hours] )", "0.0"),
    ("Hours Lost, Top Trucks", "IF ( RANKX ( ALLSELECTED ( Trips[Truck] ), [Lost Hours] ) <= 12, [Lost Hours] )", "0.0"),
    ("Truck Availability", "AVERAGE ( Trucks[Availability] )", "0%"), ("Truck Performance", "AVERAGE ( Trucks[Performance] )", "0.0%"),
    ("Late Trips Caught", "SUM ( Gains[Found] ) / 100", "0%"), ("Picked at Random", "SUM ( Gains[Random] ) / 100", "0%"), ("Driver Weight", "SUM ( Drivers[Weight] )", "0.000"),
    ("Scored Trips", "COUNT ( Trips[Risk] )", "#,0"), ("High Risk Trips", 'CALCULATE ( [Trip Count], KEEPFILTERS ( Trips[Risk Band] = "High" ) )', "#,0"),
    ("Late % in Band", "CALCULATE ( [Late %], KEEPFILTERS ( NOT ISBLANK ( Trips[Risk Band] ) ) )", "0%"), ("Late % of High Risk", 'CALCULATE ( [Late %], KEEPFILTERS ( Trips[Risk Band] = "High" ) )', "0%"),
    ("Late % of All Scored", "CALCULATE ( [Late %], KEEPFILTERS ( NOT ISBLANK ( Trips[Risk Band] ) ) )", "0%"),
    ("Share Caught in High Risk", 'DIVIDE ( CALCULATE ( [Late Trips], KEEPFILTERS ( Trips[Risk Band] = "High" ) ), CALCULATE ( [Late Trips], KEEPFILTERS ( NOT ISBLANK ( Trips[Risk Band] ) ) ) )', "0%"),
    ("Trip Risk", 'CALCULATE ( MAX ( Trips[Risk] ), KEEPFILTERS ( Trips[Risk Band] = "High" ) )', "0%"),
    ("Actual Minutes", 'CALCULATE ( AVERAGE ( Trips[Minutes] ), KEEPFILTERS ( Trips[Risk Band] = "High" ) )', "0"), ("Usual for Route", 'CALCULATE ( AVERAGE ( Trips[Typical Minutes] ), KEEPFILTERS ( Trips[Risk Band] = "High" ) )', "0"),
    ("Cause Colour", 'SWITCH ( SELECTEDVALUE ( Losses[Cause] ), "No cause recorded", "#b4bcb8", "Queue at shovel", "#d9542b", "Refuelling", "#d9542b", "#008f7e" )', None),
    ("Refuel Colour", 'IF ( SELECTEDVALUE ( Trips[Hours Since Refuel] ) IN { "24-30 h", "30+ h" }, "#d9542b", "#008f7e" )', None),
    ("Queue Colour", 'IF ( [Average Queue (min)] >= 3.5, "#d9542b", "#008f7e" )', None)]

put(PB / f"{NAME}.pbip", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
put(SM / "definition.pbism", {"version": "4.2", "settings": {}})
put(SM / "definition/database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
put(SM / "definition/model.tmdl", "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-IE\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
    "annotation __PBI_TimeIntelligenceEnabled = 0\n\n" + "".join(f"ref table {q(k)}\n" for k in [*TABLES, "Key Measures"]))
put(SM / "definition/relationships.tmdl", "relationship losses_trips\n\tcrossFilteringBehavior: bothDirections\n\tfromColumn: Losses.'Cycle ID'\n\ttoColumn: Trips.'Cycle ID'\n\n"
    "relationship trips_trucks\n\tfromColumn: Trips.Truck\n\ttoColumn: Trucks.Truck\n\n")
for name, (df, types) in TABLES.items():
    s = f"table {q(name)}\n\n"
    for c, ty in types.items():
        s += f"\tcolumn {q(c)}\n\t\tdataType: {ty}\n" + ("" if (name, c) in VISIBLE else "\t\tisHidden\n") + ("\t\tisKey\n" if (name, c) in {("Trips", "Cycle ID"), ("Trucks", "Truck")} else "")
        s += f"\t\tsummarizeBy: none\n\t\tsourceColumn: {c}\n" + ("\t\tsortByColumn: 'Refuel Order'\n" if c == "Hours Since Refuel" else "") + "\n"
    put(SM / f"definition/tables/{name}.tmdl", s + f"\tpartition {q(name)} = m\n\t\tmode: import\n\t\tsource =\n" + "".join("\t\t\t\t" + l + "\n" for l in m_source(df, types)))
s = "table 'Key Measures'\n\n"
for k, dax, fmt in MEASURES:
    s += f"\tmeasure {q(k)} = {dax}\n" + (f"\t\tformatString: {fmt}\n" if fmt else "\t\tisHidden\n") + "\n"
put(SM / "definition/tables/Key Measures.tmdl", s + "\tcolumn Placeholder\n\t\tdataType: string\n\t\tisHidden\n\t\tsummarizeBy: none\n\t\tsourceColumn: Placeholder\n\n\tpartition 'Key Measures' = m\n\t\tmode: import\n\t\tsource =\n\t\t\t\tlet\n\t\t\t\t    Source = #table(type table [Placeholder = text], {})\n\t\t\t\tin\n\t\t\t\t    Source\n")

# report helpers
INK, MUTED, TEAL, RUST, PALE, GRID, CANVAS, RAIL = "#1c2321", "#5b6663", "#008f7e", "#d9542b", "#b4bcb8", "#e3e7e5", "#f3f5f4", "#15211f"
lit = lambda v: {"expr": {"Literal": {"Value": v}}}
st = lambda v: lit(f"'{v}'"); b = lambda v: lit("true" if v else "false"); n = lambda v: lit(f"{v}D"); col = lambda h: {"solid": {"color": st(h)}}
SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
def fld(x):
    t, p = x
    k = "Measure" if t == "Key Measures" else "Column"
    return {k: {"Expression": {"SourceRef": {"Entity": t}}, "Property": p}}
M = lambda p: ("Key Measures", p)
SHORT = {"Trip Count": "Trips", "Usual Minutes": "Usual min", "Lost Hours": "Hours lost", "Tonnes per Hour": "Tonnes/h", "Truck Availability": "Availability", "Truck Performance": "Performance",
         "Tonnes Hauled": "Tonnes", "Trip Risk": "Risk", "Usual for Route": "Usual min", "Actual Minutes": "Actual min", "Late %": "Late"}


def proj(x):
    return {"field": fld(x), "queryRef": ".".join(x), "nativeQueryRef": x[1], **({"displayName": SHORT[x[1]]} if x[0] == "Key Measures" and x[1] in SHORT else {})}



def container(title=None, sub=None, card=True):
    o = {"title": [{"properties": {"show": b(bool(title)), **({"text": st(title.replace("'", "''")), "fontSize": n(12), "bold": b(True), "fontColor": col(INK), "fontFamily": st("Segoe UI")} if title else {})}}],
         "background": [{"properties": {"show": b(card), **({"color": col("#ffffff"), "transparency": n(0)} if card else {})}}],
         "border": [{"properties": {"show": b(card), **({"color": col(GRID), "radius": n(10)} if card else {})}}],
         "dropShadow": [{"properties": {"show": b(False)}}], "visualHeader": [{"properties": {"show": b(False)}}]}
    if card: o["padding"] = [{"properties": {k: n(12) for k in ("top", "bottom", "left", "right")}}]
    if sub: o["subTitle"] = [{"properties": {"show": b(True), "text": st(sub.replace("'", "''")), "fontSize": n(9.5), "fontColor": col(MUTED), "fontFamily": st("Segoe UI")}}]
    return o
class Page:
    def __init__(s, pid, name): s.id, s.name, s.v = pid, name, []
    def add(s, kind, x, y, w, h, roles=None, objects=None, cont=None, sort=None, filters=None, extra=None):
        vis = {"visualType": kind}
        if roles:
            vis["query"] = {"queryState": {r: {"projections": [{**proj(f), **({"active": True} if r in ("Category", "Values") and kind != "tableEx" else {})} for f in fs]} for r, fs in roles.items()}}
            if sort: vis["query"]["sortDefinition"] = {"sort": [{"field": fld(sort[0]), "direction": sort[1]}], "isDefaultSort": False}
        vis["objects"] = objects or {}; vis["visualContainerObjects"] = cont or container(card=False); vis["drillFilterOtherVisuals"] = True; vis.update(extra or {})
        i = len(s.v); d = {"$schema": SCH + "visualContainer/2.0.0/schema.json", "name": f"{s.id}_v{i:02d}", "position": {"x": x, "y": y, "z": i * 1000, "height": h, "width": w, "tabOrder": i * 1000}, "visual": vis}
        if filters: d["filterConfig"] = {"filters": filters}
        s.v.append(d)
    def text(s, x, y, w, h, paras, card=False):
        P = [{"textRuns": [{"value": t, "textStyle": {"fontFamily": "Segoe UI", "fontSize": f"{z}pt", "color": c, **({"fontWeight": "bold"} if bold else {})}} for t, z, c, bold in runs]} for runs in paras]
        s.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": P}}]}, cont=container(card=card))
def exclude(x, val, i=0):
    a = x[0][0].lower()
    return {"name": f"flt_{x[1].replace(' ', '')}{i}", "field": fld(x), "type": "Categorical", "filter": {"Version": 2, "From": [{"Name": a, "Entity": x[0], "Type": 0}],
        "Where": [{"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": a}}, "Property": x[1]}}], "Values": [[{"Literal": {"Value": "null" if val is None else f"'{val}'"}}]]}}}}}]}, "howCreated": "User"}
def axes(cat=True, val=False, labels=True, fmt=None, colour=None, by=None, fs=10):
    o = {"categoryAxis": [{"properties": {"show": b(cat), "showAxisTitle": b(False), "fontSize": n(fs), "labelColor": col(MUTED), "gridlineShow": b(False), "maxMarginFactor": lit("45L")}}],
         "valueAxis": [{"properties": {"show": b(val), "showAxisTitle": b(False), "fontSize": n(9), "labelColor": col(MUTED), "gridlineShow": b(val), "gridlineColor": col(GRID)}}],
         "labels": [{"properties": {"show": b(labels), "fontSize": n(10), "color": col(INK)}}], "legend": [{"properties": {"show": b(False)}}]}
    if by: o["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": fld(M(by))}}}}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
    elif colour: o["dataPoint"] = [{"properties": {"fill": col(colour)}}]
    return o
def series(cols, legend=True, **k):
    o = axes(**k); o["dataPoint"] = [{"properties": {"fill": col(c)}, "selector": {"metadata": f"Key Measures.{m}"}} for m, c in cols.items()]
    o["legend"] = [{"properties": {"show": b(legend), "position": st("Top"), "fontSize": n(10), "labelColor": col(MUTED), "showTitle": b(False)}}]; return o


PAGES = [("overview", "Overview"), ("causes", "Causes"), ("routes", "Routes"), ("fleet", "Trucks"), ("model", "Late trip model")]
T = lambda c: ("Trips", c)
L, W = 208, 1056  # left edge and width of the content area


def shell(pid, name, head, sub, slicers=True):
    p = Page(pid, name)
    box = lambda c: {"shape": [{"properties": {"tileShape": st("rectangle")}}], "fill": [{"properties": {"show": b(True)}}, {"properties": {"fillColor": col(c), "transparency": n(0)}, "selector": {"id": "default"}}], "outline": [{"properties": {"show": b(False)}}]}
    p.add("shape", 0, 0, 192, 720, objects=box(RAIL)); p.add("shape", 0, 0, 192, 6, objects=box(RUST))
    p.text(12, 24, 176, 84, [[("Haul fleet", 18, "#ffffff", True)], [("20 to 27 July 2020", 10, "#a9b8b3", False)]])
    for i, (tid, tn) in enumerate(PAGES):
        on = tid == pid; cont = container(card=False)
        cont["visualLink"] = [{"properties": {"show": b(True), "type": st("PageNavigation"), "navigationSection": st(tid)}}]
        p.add("actionButton", 12, 124 + i * 48, 168, 40, objects={"icon": [{"properties": {"show": b(False)}}], "outline": [{"properties": {"show": b(False)}}],
            "text": [{"properties": {"show": b(True)}}, {"properties": {"text": st(tn), "fontSize": n(11), "bold": b(on), "fontColor": col("#ffffff" if on else "#c3cfcb"), "fontFamily": st("Segoe UI"), "horizontalAlignment": st("left"), "leftMargin": n(12)}, "selector": {"id": "default"}}],
            "fill": [{"properties": {"show": b(True)}}, {"properties": {"fillColor": col(TEAL if on else RAIL), "transparency": n(0)}, "selector": {"id": "default"}}],
            "shape": [{"properties": {"tileShape": st("rectangleRounded"), "roundEdge": n(8)}}]}, cont=cont)
    p.text(L - 8, 8, 640 if slicers else W, 72, [[(head, 16, INK, True)], [(sub, 10.5, MUTED, False)]])
    if slicers:
        for j, (f_, lab) in enumerate([(T("Day"), "Day"), (T("Source"), "Loading area")]):
            p.add("slicer", 856 + j * 208, 12, 200, 56, {"Values": [f_]}, {"data": [{"properties": {"mode": st("Dropdown")}}], "selection": [{"properties": {"singleSelect": b(False), "selectAllCheckboxEnabled": b(True)}}],
                "header": [{"properties": {"show": b(True), "text": st(lab), "fontColor": col(MUTED), "textSize": n(9)}}], "items": [{"properties": {"fontColor": col(INK), "textSize": n(10)}}]},
                extra={"syncGroup": {"groupName": lab, "fieldChanges": True, "filterChanges": True}})
    return p


def kpis(p, items, y=88, h=92):
    w = (W - 12 * (len(items) - 1)) / len(items)
    for i, (m, lab, c) in enumerate(items):
        p.add("card", L + i * (w + 12), y, w, h, {"Values": [M(m)]}, {"labels": [{"properties": {"fontSize": n(25), "color": col(c), "fontFamily": st("Segoe UI Semibold"), "labelDisplayUnits": n(1)}}], "categoryLabels": [{"properties": {"show": b(False)}}]}, container(lab))


def note(p, x, y, w, h, title, lines):
    paras = [[(title, 12, INK, True)]]
    for l in lines: paras += [[(" ", 4, INK, False)], [(l, 10.5, "#36403d", False)]]
    p.text(x, y, w, h, paras, card=True)


def table(p, x, y, w, h, fields, widths, title, sub, sort, filters=None, totals=True):
    p.add("tableEx", x, y, w, h, {"Values": fields}, {"grid": [{"properties": {"gridVertical": b(False), "gridHorizontalColor": col(GRID), "rowPadding": n(3)}}],
        "columnHeaders": [{"properties": {"fontColor": col(MUTED), "bold": b(True), "fontSize": n(10), "backColor": col("#ffffff")}}],
        "values": [{"properties": {"fontSize": n(10), "fontColorPrimary": col(INK), "fontColorSecondary": col(INK), "backColorPrimary": col("#ffffff"), "backColorSecondary": col("#f7f9f8")}}], "total": [{"properties": {"totals": b(totals)}}],
        "columnWidth": [{"properties": {"value": n(k)}, "selector": {"metadata": ".".join(c)}} for c, k in zip(fields, widths)]}, container(title, sub), sort, filters)


h = res("11_headline").iloc[0]; c = res("13_loss_by_cause").set_index("cause"); rf = res("14_refuelling").set_index("hours_since_refuel"); rt = res("15_routes"); sq = res("18_shovel_queues").set_index("loading_unit")
cmp_ = pd.read_csv(MODELS / "comparison.csv").iloc[-1]; met = json.loads((MODELS / "metrics.json").read_text())
early = (rf.trips[:4] * rf.late_pct[:4]).sum() / rf.trips[:4].sum(); late24 = (rf.trips[4:] * rf.late_pct[4:]).sum() / rf.trips[4:].sum()
worst = sq[sq.trips >= 300].avg_queue_min.sort_values(ascending=False)

top12 = t[t.is_late == 1].assign(l=t.minutes - t.typical_min).groupby("route").l.sum().sort_values(ascending=False)

p1 = shell("overview", "Overview", f"Late trips cost {h.lost_hours:,.0f} truck hours in eight days", "A late trip runs more than 10 minutes over the usual time for its route")
kpis(p1, [("Tonnes Hauled", "Tonnes hauled", INK), ("Trip Count", "Trips", INK), ("Late %", "Trips that ran late", RUST), ("Lost Hours", "Hours lost", RUST), ("Tonnes per Hour", "Tonnes per trip hour", TEAL)])
p1.add("clusteredBarChart", L, 192, 624, 300, {"Category": [("Losses", "Cause")], "Y": [M("Hours Lost by Cause")]}, axes(by="Cause Colour"), container("Where the hours went", "Hours lost on late trips, by cause"), (M("Hours Lost by Cause"), "Descending"))
p1.add("clusteredColumnChart", L, 504, 624, 200, {"Category": [T("Day")], "Y": [M("Lost Hours")]}, axes(colour=TEAL), container("Hours lost each day"), (T("Day"), "Ascending"))
note(p1, L + 636, 192, 420, 512, "What the eight days show", [
    f"Late trips lost {h.lost_hours:,.0f} hours, or {h.lost_pct:.1f}% of all trip time. At the fleet's average rate that is the time needed to haul about {h.lost_hours * h.tonnes_per_hour / 1000:,.0f} thousand tonnes.",
    f"Queues at shovels are the largest known cause, at {c.share_pct['Queue at shovel']:.0f}% of lost time. The delay log does not show them. They only appear after matching each load to its trip.",
    f"Refuelling comes next at {c.share_pct['Refuelling']:.0f}%, then unplanned maintenance at {c.share_pct['Unscheduled Maintenance']:.0f}%.",
    f"{100 * c.lost_hours['No cause recorded'] / c.lost_hours.sum():.0f}% of lost time has no recorded cause, so better delay logging would help.",
    "The tonnes figure is an upper limit. Shovels and crushers may not be able to handle every extra trip."])
p2 = shell("causes", "Causes", "Queues and refuelling are the two biggest known causes", "Both follow patterns that dispatch can plan around")
p2.add("clusteredBarChart", L, 88, 624, 352, {"Category": [T("Loading Unit")], "Y": [M("Average Queue (min)")]}, axes(by="Queue Colour"), container("Average truck queue at each shovel and loader", "Minutes per trip. EX are shovels and WL are wheel loaders"), (M("Average Queue (min)"), "Descending"), [exclude(T("Loading Unit"), None)])
p2.add("clusteredColumnChart", L + 636, 88, 420, 352, {"Category": [T("Hours Since Refuel")], "Y": [M("Late %")]}, axes(by="Refuel Colour"), container("Late trips by hours since refuelling", "Share of trips that ran late"), None, [exclude(T("Hours Since Refuel"), "Unknown")])
p2.add("clusteredColumnChart", L, 452, 624, 252, {"Category": [T("Hour")], "Y": [M("Lost Hours")]}, axes(colour=TEAL), container("Hours lost by time of day", "Total over the eight days, by trip start hour"), (T("Hour"), "Ascending"))
note(p2, L + 636, 452, 420, 252, "What to do with this", [
    f"Trips late for any reason rise from {early:.0f}% to {late24:.0f}% once a truck passes 24 hours since refuelling. Nearly all of the rise is the refuelling stop itself, so time those stops for when shovels are busy.",
    f"{worst.index[0]} has the longest queue at {worst.iloc[0]:.1f} minutes a trip. Send trucks elsewhere when its queue builds.",
    "Loaders have short queues but fill trucks more slowly than shovels."])
p3 = shell("routes", "Routes", f"Twelve of {t.route.nunique()} routes hold {top12[:12].sum() / top12.sum():.0%} of the lost hours", "Find the routes where a fix would save the most hours")
p3.add("clusteredBarChart", L, 88, 468, 616, {"Category": [T("Route")], "Y": [M("Hours Lost, Top Routes")]}, axes(colour=RUST), container("Hours lost, top 12 routes"), (M("Hours Lost, Top Routes"), "Descending"))
table(p3, L + 480, 88, 576, 616, [T("Route")] + [M(k) for k in ("Trip Count", "Usual Minutes", "Late %", "Lost Hours", "Tonnes per Hour")], [190, 66, 76, 58, 70, 76], "All routes", "Rates on routes with few trips are less reliable", (M("Lost Hours"), "Descending"))
p4 = shell("fleet", "Trucks", "Compare trucks on uptime and trip speed", "Availability is the share of the eight days not lost to equipment downtime")
p4.add("scatterChart", L, 88, 624, 356, {"Category": [("Trucks", "Truck")], "X": [M("Truck Availability")], "Y": [M("Truck Performance")], "Size": [M("Lost Hours")]}, {
    "categoryAxis": [{"properties": {"show": b(True), "showAxisTitle": b(True), "axisTitle": st("Availability"), "fontSize": n(9), "labelColor": col(MUTED), "titleColor": col(MUTED), "gridlineColor": col(GRID)}}],
    "valueAxis": [{"properties": {"show": b(True), "showAxisTitle": b(True), "axisTitle": st("Performance"), "fontSize": n(9), "labelColor": col(MUTED), "titleColor": col(MUTED), "gridlineColor": col(GRID)}}],
    "legend": [{"properties": {"show": b(False)}}], "dataPoint": [{"properties": {"fill": col(TEAL)}}], "bubbles": [{"properties": {"bubbleSize": n(-15)}}]}, container("Availability and performance", "One dot per truck for all eight days. Performance is usual trip time divided by actual"))
p4.add("clusteredBarChart", L + 636, 88, 420, 356, {"Category": [T("Truck")], "Y": [M("Hours Lost, Top Trucks")]}, axes(colour=RUST), container("Hours lost, top 12 trucks"), (M("Hours Lost, Top Trucks"), "Descending"))
table(p4, L, 456, W, 248, [("Trucks", "Truck")] + [M(k) for k in ("Trip Count", "Tonnes Hauled", "Truck Availability", "Truck Performance", "Late %", "Lost Hours")], [130, 130, 150, 160, 160, 130, 140], "Truck detail", None, (M("Lost Hours"), "Descending"))
p5 = shell("model", "Late trip model", f"Checking 1 trip in 10 catches {cmp_.late_trips_found_in_top_10pct:.0%} of late trips", f"Tested on {met['test_trips']:,} trips from 26 and 27 July, which the model had not seen", False)
kpis(p5, [("Scored Trips", "Trips scored", INK), ("High Risk Trips", "Flagged as high risk", INK), ("Share Caught in High Risk", "Late trips caught", TEAL), ("Late % of High Risk", "Late, flagged trips", RUST), ("Late % of All Scored", "Late, all trips", INK)])
p5.add("lineChart", L, 192, 516, 268, {"Category": [("Gains", "Checked")], "Y": [M("Late Trips Caught"), M("Picked at Random")]}, series({"Late Trips Caught": TEAL, "Picked at Random": PALE}, labels=False, val=True), container("Late trips caught as more trips are checked", "Riskiest trips first. Bottom axis: percent of trips checked"), (("Gains", "Checked"), "Ascending"))
p5.add("clusteredBarChart", L + 528, 192, 528, 268, {"Category": [("Drivers", "Driver")], "Y": [M("Driver Weight")]}, axes(colour=TEAL), container("What the model relies on most", "Drop in AUC when each input is scrambled"), (M("Driver Weight"), "Descending"))
table(p5, L, 472, 636, 232, [T("Start"), T("Truck"), T("Route")] + [M(k) for k in ("Trip Risk", "Usual for Route", "Actual Minutes")], [100, 64, 214, 54, 80, 80], "Highest risk trips", None, (M("Trip Risk"), "Descending"), totals=False)
note(p5, L + 648, 472, 408, 232, "How to use it", [f"About {1 - cmp_.late_rate_in_top_10pct:.0%} of flagged trips still finish on time. Use the list to decide where to look first.",
    f"AUC is {cmp_.auc:.2f}, where 0.5 is guessing. It beats a simple late rate by route, which scores {pd.read_csv(MODELS / 'comparison.csv').auc[0]:.2f}.", "Eight days from one mine is a small sample. Test it on new data first."])

put(RP / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
put(RP / "definition/version.json", {"$schema": SCH + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
put(RP / "StaticResources/RegisteredResources/HaulTheme.json", {"name": "HaulTheme", "dataColors": [TEAL, RUST, "#d9a13b", "#5a7d9a", "#8a6fa8", "#7a8f3c", PALE, INK], "background": "#ffffff", "foreground": INK, "tableAccent": TEAL})
put(RP / "definition/report.json", {"$schema": SCH + "report/1.0.0/schema.json", "layoutOptimization": "None", "themeCollection": {"customTheme": {"name": "HaulTheme.json", "reportVersionAtImport": "5.60", "type": "RegisteredResources"}},
    "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "HaulTheme.json", "path": "HaulTheme.json", "type": "CustomTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True, "useEnhancedTooltips": True}})
P = [p1, p2, p3, p4, p5]
put(RP / "definition/pages/pages.json", {"$schema": SCH + "pagesMetadata/1.0.0/schema.json", "pageOrder": [p.id for p in P], "activePageName": "overview"})
for p in P:
    put(RP / f"definition/pages/{p.id}/page.json", {"$schema": SCH + "page/1.0.0/schema.json", "name": p.id, "displayName": p.name, "displayOption": "FitToPage", "height": 720, "width": 1280, "objects": {"background": [{"properties": {"color": col(CANVAS), "transparency": n(0)}}]}})
    for v in p.v: put(RP / f"definition/pages/{p.id}/visuals/{v['name']}/visual.json", v)
print(sum(len(p.v) for p in P), "visuals on", len(P), "pages")
