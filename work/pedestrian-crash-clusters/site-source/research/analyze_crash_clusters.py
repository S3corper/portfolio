"""NYC pedestrian crash DBSCAN with sensitivity and a 2025 temporal holdout."""
from __future__ import annotations
import json, math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from shapely.geometry import Point, mapping
from sklearn.cluster import DBSCAN

ROOT=Path(__file__).resolve().parent
OUT=ROOT; RAW=ROOT/"raw"
CRASH="h9gi-nx95"; CORRIDOR="36nr-7fbp"; INTERSECTION="tmt9-43em"
START="2022-01-01T00:00:00"; END="2026-01-01T00:00:00"; HOLDOUT="2025-01-01T00:00:00"
CRS="EPSG:2263"; RADII=(50,75,100); MIN_SAMPLES=(3,5); PRIORITY_NEAR_M=25
PAGE=50000; TIMEOUT=(20,180)

def get_json(url, params=None):
    r=requests.get(url,params=params,timeout=TIMEOUT,headers={"User-Agent":"MUSA6950 research"})
    r.raise_for_status()
    return r.json()

def cached(path, fn):
    if path.exists(): return json.loads(path.read_text(encoding="utf-8"))
    value=fn()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8")
    return value

def get_crashes():
    where=(f"crash_date >= '{START}' AND crash_date < '{END}' "
      "AND latitude IS NOT NULL AND longitude IS NOT NULL AND latitude != '0' AND longitude != '0' "
      "AND (number_of_pedestrians_injured > 0 OR number_of_pedestrians_killed > 0)")
    params={"$select":"collision_id,crash_date,borough,latitude,longitude,number_of_pedestrians_injured,number_of_pedestrians_killed,on_street_name,cross_street_name,off_street_name",
      "$where":where,"$order":"collision_id","$limit":PAGE}
    out=[]; offset=0
    while True:
        q={**params,"$offset":offset}
        part=get_json(f"https://data.cityofnewyork.us/resource/{CRASH}.json",q)
        if not part: break
        out.extend(part); offset+=len(part)
        if len(part)<PAGE: break
    return out,where

def get_geo(dataset):
    features=[]; offset=0
    while True:
        data=get_json(f"https://data.cityofnewyork.us/resource/{dataset}.geojson",{"$limit":50000,"$offset":offset})
        part=data.get("features",[])
        if not part: break
        features.extend(part); offset+=len(part)
        if len(part)<50000: break
    return {"type":"FeatureCollection","features":features}

def build_crashes(rows):
    rec=[]
    for r in rows:
        try:
            lon,lat=float(r["longitude"]),float(r["latitude"])
            date=pd.to_datetime(r["crash_date"],utc=True,errors="coerce")
            inj=int(float(r.get("number_of_pedestrians_injured") or 0))
            dead=int(float(r.get("number_of_pedestrians_killed") or 0))
            if not math.isfinite(lon+lat) or pd.isna(date) or not (-75<lon<-72 and 40<lat<42) or inj+dead==0: continue
            rec.append({**r,"collision_id":str(r.get("collision_id","")),"date":date,"year":date.year,
              "injuries":inj,"deaths":dead,"geometry":Point(lon,lat)})
        except (TypeError,ValueError,KeyError): continue
    if not rec: raise RuntimeError("No valid crash records after coordinate/outcome checks")
    return gpd.GeoDataFrame(rec,geometry="geometry",crs="EPSG:4326").to_crs(CRS).reset_index(drop=True)

def make_gdf(fc):
    x=gpd.GeoDataFrame.from_features(fc.get("features",[]),crs="EPSG:4326")
    if x.empty: raise RuntimeError("Official DOT layer is empty")
    return x.to_crs(CRS)

def min_dist(pt,gdf):
    return float(gdf.geometry.distance(pt).min()) if len(gdf) else float("inf")

def location_names(frame):
    c=Counter()
    for _,r in frame.iterrows():
        ns=[str(r.get(k) or "").strip() for k in ("on_street_name","cross_street_name","off_street_name")]
        v=" / ".join(dict.fromkeys(n for n in ns if n and n.lower()!="nan"))
        if v:c[v]+=1
    return "; ".join(n for n,_ in c.most_common(3))

def holdout_assign(core_xy,core_labels,test_xy,eps):
    assigned=np.full(len(test_xy),-1,dtype=int); dmin=np.full(len(test_xy),np.inf)
    if not len(test_xy) or not len(core_xy): return assigned,dmin
    for start in range(0,len(test_xy),1000):
        stop=min(start+1000,len(test_xy))
        delta=test_xy[start:stop,None,:]-core_xy[None,:,:]
        d2=np.einsum("ijk,ijk->ij",delta,delta)
        ids=d2.argmin(axis=1); ds=np.sqrt(d2[np.arange(len(ids)),ids])
        lab=core_labels[ids]; good=ds<=eps
        assigned[start:stop][good]=lab[good]; dmin[start:stop]=ds
    return assigned,dmin

def md_table(df):
    cols=list(df.columns)
    lines=["| "+" | ".join(cols)+" |","| "+" | ".join(["---"]*len(cols))+" |"]
    for _,row in df.iterrows():
        lines.append("| "+" | ".join(str(row[c]).replace("|","/").replace("\n"," ") for c in cols)+" |")
    return "\n".join(lines)

def main():
    RAW.mkdir(parents=True,exist_ok=True)
    queried=datetime.now(timezone.utc).isoformat(timespec="seconds")
    crashrows,where=cached(RAW/"dbscan_crashes_2022_2025.json",get_crashes)
    corrfc=cached(RAW/"dbscan_corridors.geojson.json",lambda:get_geo(CORRIDOR))
    intfc=cached(RAW/"dbscan_intersections.geojson.json",lambda:get_geo(INTERSECTION))
    crashes=build_crashes(crashrows); corridors=make_gdf(corrfc); intersections=make_gdf(intfc)
    train=crashes[crashes.date<pd.Timestamp(HOLDOUT, tz="UTC")].reset_index(drop=True)
    test=crashes[crashes.date>=pd.Timestamp(HOLDOUT, tz="UTC")].reset_index(drop=True)
    if train.empty or test.empty: raise RuntimeError(f"Empty period: train={len(train)} holdout={len(test)}")
    xy=np.c_[train.geometry.x.to_numpy(),train.geometry.y.to_numpy()]
    txy=np.c_[test.geometry.x.to_numpy(),test.geometry.y.to_numpy()]
    # EPSG:2263 coordinates are US survey feet, so convert eps meters to feet.
    summaries=[]; details=[]; features=[]
    for radius in RADII:
      eps=radius*3.280839895
      for min_n in MIN_SAMPLES:
        model=DBSCAN(eps=eps,min_samples=min_n,metric="euclidean").fit(xy)
        labels=model.labels_; coreids=model.core_sample_indices_
        test_labels,test_d=holdout_assign(xy[coreids],labels[coreids],txy,eps)
        cluster_ids=sorted(set(labels)-{-1})
        summary={"eps_m":radius,"min_samples":min_n,"train_events":len(train),"clusters":len(cluster_ids),
          "train_events_clustered":int((labels>=0).sum()),"train_share_clustered_pct":round(float((labels>=0).mean()*100),2),
          "holdout_2025_events":len(test),"holdout_events_near_train_cores":int((test_labels>=0).sum()),
          "holdout_recurrence_pct":round(float((test_labels>=0).mean()*100),2),
          "holdout_injuries_near_clusters":int(test.loc[test_labels>=0,"injuries"].sum()),
          "holdout_deaths_near_clusters":int(test.loc[test_labels>=0,"deaths"].sum()),
          "clusters_with_train_events_in_3plus_years":sum(train.loc[labels==cid,"year"].nunique()>=3 for cid in cluster_ids)}
        summaries.append(summary)
        for cid in cluster_ids:
          frame=train.loc[labels==cid]; pt=frame.geometry.union_all().centroid
          dc=min_dist(pt,corridors); di=min_dist(pt,intersections)
          held=test.loc[test_labels==cid]
          props={"eps_m":radius,"min_samples":min_n,"cluster_id":int(cid),
            "train_events":int(len(frame)),"train_injuries":int(frame.injuries.sum()),"train_deaths":int(frame.deaths.sum()),
            "train_years":",".join(map(str,sorted(frame.year.unique()))),"train_year_count":int(frame.year.nunique()),
            "holdout_2025_events":int(len(held)),"holdout_2025_injuries":int(held.injuries.sum()),"holdout_2025_deaths":int(held.deaths.sum()),
            "distance_to_priority_corridor_m":round(dc,2),"distance_to_priority_intersection_m":round(di,2),
            "near_current_priority_layer_25m":bool(min(dc,di)<=PRIORITY_NEAR_M),"street_names":location_names(frame)}
          details.append(props)
          pt_wgs84=gpd.GeoSeries([pt],crs=CRS).to_crs('EPSG:4326').iloc[0]
          features.append({'type':'Feature','geometry':mapping(pt_wgs84),'properties':props})
    sdf=pd.DataFrame(summaries).sort_values(["eps_m","min_samples"])
    ddf=pd.DataFrame(details).sort_values(["eps_m","min_samples","train_events"],ascending=[True,True,False])
    sdf.to_csv(OUT/"dbscan_sensitivity.csv",index=False)
    ddf.to_csv(OUT/"dbscan_cluster_detail.csv",index=False)
    (OUT/"dbscan_clusters.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features},ensure_ascii=False),encoding="utf-8")
    primary_features=[f for f in features if f["properties"]["eps_m"]==75 and f["properties"]["min_samples"]==5]
    (OUT/"dbscan_primary.geojson").write_text(json.dumps({"type":"FeatureCollection","features":primary_features},ensure_ascii=False),encoding="utf-8")
    meta={"query_timestamp_utc":queried,"api_crash_url":f"https://data.cityofnewyork.us/resource/{CRASH}.json",
      "crash_where":where,"crash_rows_returned":len(crashrows),"valid_in_city_events":len(crashes),
      "train_2022_2024_events":len(train),"holdout_2025_events":len(test),
      "corridor_api_url":f"https://data.cityofnewyork.us/resource/{CORRIDOR}.geojson","corridor_features":len(corridors),
      "intersection_api_url":f"https://data.cityofnewyork.us/resource/{INTERSECTION}.geojson","intersection_features":len(intersections),
      "crs":CRS,"geojson_output_crs":"EPSG:4326","eps_m":[*RADII],"min_samples":[*MIN_SAMPLES],"metric":"Euclidean; EPSG:2263 US survey feet, meter radii converted to feet",
      "holdout_rule":"Fit DBSCAN using 2022-2024 only; assign each 2025 event to nearest training core point if within eps, otherwise unassigned.",
      "overlay_rule":"Cluster centroid distance to current DOT corridor line or priority-intersection point <=25m; current published geometry, not frozen historical. The flag refers to centroid proximity, not the entire cluster boundary.",
      "limitations":["Police-reported events may be incomplete/revised; coordinates may be imprecise.",
      "The NYPD public table does not contain the same serious-injury/KSI classification as DOT's priority-study data.",
      "No pedestrian/vehicle exposure denominator; clusters are counts, not personal risk or safety grades.",
      "DBSCAN results depend on distance and min-sample settings; sensitivity is reported.",
      "Current priority layers may not provide a frozen 2023 snapshot, so overlap is a current-map comparison, not a causal treatment/control comparison.",
      "Centroid proximity simplifies cluster geometry; review map and source street labels manually.",
      "Holdout recurrence is descriptive temporal checking, not independent proof of predictive accuracy."],
      "artifacts":["dbscan_sensitivity.csv","dbscan_cluster_detail.csv","dbscan_clusters.geojson","dbscan_primary.geojson","dbscan_report.md"]}
    (OUT/"dbscan_metadata.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    outside=ddf[(ddf.eps_m==75)&(ddf.min_samples==5)&(~ddf.near_current_priority_layer_25m)&(ddf.train_events>=5)]
    report=["# NYC pedestrian-crash cluster pilot","",
      f"**API query timestamp UTC:** {queried}  ",
      "**Study window:** 2022-01-01 through 2025-12-31, complete calendar years. ",
      f"**Returned filtered rows:** {len(crashrows):,}; valid NYC events after checks: {len(crashes):,}.",
      f"**Training:** {len(train):,} events in 2022–2024. **2025 holdout:** {len(test):,} events.",
      f"**Official layers:** {len(corridors):,} current corridor geometries and {len(intersections):,} priority-intersection points.",
      "","## Sensitivity and 2025 holdout","",md_table(sdf),
      "","For holdout recurrence, 2025 events are associated with the nearest training DBSCAN core point if its distance is within that model's epsilon. This checks whether locations recur near clusters found before 2025; it is not a safety forecast.","",
      "## Cluster centroids outside both current DOT layers (training clusters with at least five events)",""]
    if outside.empty: report.append("None in this run at the displayed threshold. This does not mean all safety needs are covered.")
    else: report.append(md_table(outside.sort_values("train_events",ascending=False).head(25)))
    report += ["","## Interpretation","",
      "These are candidate locations for closer review, not official safety grades. “Outside” refers to the cluster centroid being more than 25 m from both current DOT layers; it does not mean the entire cluster is outside them. An off-list centroid is not necessarily overlooked by DOT. Recorded crash counts do not measure individual risk because walking exposure is unknown.",
      "","## Reproduction and sources","",
      "Run analyze_crash_clusters.py with requests, pandas, GeoPandas, Shapely, scikit-learn installed. Raw API responses are cached in raw/ and ignored by Git; delete those cache files to fetch fresh data. The exact query, retrieval time, parameter grid, CRS, holdout rule, and overlay rule are in dbscan_metadata.json.",
      "Sources: [NYPD crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95), [DOT corridors](https://data.cityofnewyork.us/Transportation/VZV-Priority-Corridors/36nr-7fbp), [DOT intersections](https://data.cityofnewyork.us/Transportation/VZV-Priority-Intersections/tmt9-43em), [street centerline](https://data.cityofnewyork.us/City-Government/NYC-Street-Centerline-CSCL-/inkn-q76z).",
      "","## Limitations","",*[f"- {x}" for x in meta["limitations"]]]
    (OUT/"dbscan_report.md").write_text("\n".join(report)+"\n",encoding="utf-8")
    print(json.dumps({"query_timestamp_utc":queried,"rows":len(crashrows),"valid_events":len(crashes),
      "train":len(train),"holdout":len(test),"corridors":len(corridors),"intersections":len(intersections),
      "summary":summaries,"clusters_outside_priority_layers_with_5plus_events":len(outside),
      "artifacts":meta["artifacts"]},indent=2))

if __name__=="__main__": main()








