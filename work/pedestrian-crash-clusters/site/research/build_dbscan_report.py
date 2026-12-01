"""Render a human-readable DBSCAN report from the downloaded analysis artifacts."""
import json
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parent
meta=json.loads((ROOT/"dbscan_metadata.json").read_text(encoding="utf-8"))
summary=pd.read_csv(ROOT/"dbscan_sensitivity.csv")
detail=pd.read_csv(ROOT/"dbscan_cluster_detail.csv")

def table(df):
    cols=list(df.columns)
    out=["| "+" | ".join(cols)+" |","| "+" | ".join(["---"]*len(cols))+" |"]
    for _,r in df.iterrows():
        out.append("| "+" | ".join(str(r[c]).replace("|","/").replace("\n"," ") for c in cols)+" |")
    return "\n".join(out)

primary=detail[(detail.eps_m==75)&(detail.min_samples==5)].copy()
outside=primary[(~primary.near_current_priority_layer_25m)&(primary.train_events>=5)]
recurrent=primary[(primary.train_year_count>=2)&(primary.holdout_2025_events>=1)].copy()
distance_cutoffs=(10,25,50,100)
distance_screen={str(cutoff):int(((recurrent.distance_to_priority_corridor_m>cutoff)&(recurrent.distance_to_priority_intersection_m>cutoff)).sum()) for cutoff in distance_cutoffs}
primary_off_count=int((~primary.near_current_priority_layer_25m).sum())
summary_row=summary.query("eps_m == 75 and min_samples == 5").iloc[0]
cluster_summary={
    "query_timestamp_utc":meta["query_timestamp_utc"],
    "study_start":"2022-01-01","study_end":"2025-12-31",
    "train_events_2022_2024":int(meta["train_2022_2024_events"]),
    "holdout_events_2025":int(meta["holdout_2025_events"]),
    "primary_model":{"eps_m":75,"min_samples":5,"train_clusters":int(summary_row.clusters),
        "train_events_clustered":int(summary_row.train_events_clustered),
        "train_share_clustered_pct":float(summary_row.train_share_clustered_pct),
        "holdout_events_near_train_cores":int(summary_row.holdout_events_near_train_cores),
        "holdout_recurrence_pct":float(summary_row.holdout_recurrence_pct)},
    "centroid_overlay_rule":"A centroid is beyond a current DOT layer only when both distances exceed the selected cutoff; this is not a statement about the whole cluster.",
    "primary_centroids_more_than_25m_from_both_layers":primary_off_count,
    "temporal_screen":{"rule":"At least two distinct training years from 2022–2024 and at least one 2025 holdout event assigned within 75 m of a training core point.",
        "clusters_meeting_rule":int(len(recurrent)),"centroids_more_than_25m_from_both_layers":int(distance_screen["25"])},
    "distance_cutoff_sensitivity_m":distance_screen,
    "parameter_sensitivity_csv":"dbscan_sensitivity.csv","geojson":"dbscan_primary.geojson",
    "all_settings_geojson":"dbscan_clusters.geojson",
}
(ROOT/"dbscan_summary.json").write_text(json.dumps(cluster_summary,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
lines=["# NYC pedestrian-crash cluster pilot","",
 f"**API query timestamp UTC:** {meta['query_timestamp_utc']}  ",
 "**Study window:** 2022-01-01 through 2025-12-31, complete calendar years. ",
 f"**Filtered rows returned:** {meta['crash_rows_returned']:,}; valid in-city events: {meta['valid_in_city_events']:,}.",
 f"**Training:** {meta['train_2022_2024_events']:,} events in 2022–2024. **2025 holdout:** {meta['holdout_2025_events']:,} events.",
 f"**Official layers:** {meta['corridor_features']:,} current corridor geometries and {meta['intersection_features']:,} priority-intersection points.",
 "","## Parameter sensitivity and 2025 holdout","",table(summary),
 "","A 2025 event is assigned to the nearest training DBSCAN core point only if it is within that model's epsilon. This is a retrospective recurrence check, not a safety forecast.",
 "","## Primary model: 75 m, min_samples=5","",
 f"This setting found {int(summary_row.clusters):,} training clusters. Of these, {primary_off_count:,} centroids are more than 25 m from both current DOT layers. This is a centroid-only screen; it does not mean the whole cluster is outside either layer.",
 f"A stricter recurrence screen—at least two training years (2022–2024) and at least one 2025 event assigned within 75 m of a training core point—keeps {len(recurrent):,} clusters; {distance_screen['25']:,} of those centroids are more than 25 m from both DOT layers. These are candidate centroids for manual review, not confirmed gaps.",
 "","### Distance-cutoff sensitivity for the recurring subset","",
 table(pd.DataFrame([{"distance beyond both current DOT layers (m)":int(k),"candidate centroids":v} for k,v in distance_screen.items()])),
 "","### How stable is this DBSCAN setting?","",
 "The sensitivity table above reports all six settings: 50, 75, and 100 m neighborhoods with minimum cluster sizes of 3 and 5. Cluster counts and holdout recurrence change substantially; 75 m / 5 is a transparent primary setting, not a uniquely correct result.",
 "","### Highest-count cluster centroids more than 25 m from both DOT layers (clusters with at least five training events)",""]
if outside.empty:
    lines.append("No clusters met this display rule.")
else:
    cols=["cluster_id","train_events","train_injuries","train_deaths","train_years","holdout_2025_events","holdout_2025_injuries","holdout_2025_deaths","distance_to_priority_corridor_m","distance_to_priority_intersection_m","street_names"]
    lines.append(table(outside.sort_values(["train_events","train_deaths","holdout_2025_events"],ascending=False)[cols].head(25)))
lines += ["","## Reproduction and sources","",
 "Run analyze_crash_clusters.py with requests, pandas, GeoPandas, Shapely, scikit-learn, and NumPy installed, then run build_dbscan_report.py to regenerate this report and dbscan_summary.json from the saved CSV and GeoJSON outputs. Raw API responses are cached under raw/ (ignored by Git); delete cache files to retrieve again. Exact filters, query timestamp, projection, parameters, holdout assignment, and overlay rule are documented in dbscan_metadata.json.",
 "Sources: [NYPD crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95), [DOT corridors](https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/36nr-7fbp), [DOT intersections](https://data.cityofnewyork.us/Transportation/VZV-Priority-Intersections/tmt9-43em), [street centerline](https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/inkn-q76z).",
 "","## Limitations","",*[f"- {x}" for x in meta["limitations"]]]
(ROOT/"dbscan_report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
print(f"Wrote report and summary; primary centroids >25m from both layers: {primary_off_count}; temporal-screen candidates: {distance_screen['25']}")

