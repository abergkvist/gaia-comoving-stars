"""
Steg 3: Ladda stjärnor och kanter i Neo4j via Bolt och kör Leiden community detection.

  python scripts/03_load_graph.py                 # Neo4j från compose.yaml
  python scripts/03_load_graph.py --skip-load     # bara community detection

Kräver Graph Data Science-pluginet (gds.leiden.write).

Ut: egenskapen Star.community i databasen + data/processed/communities.csv
"""
import argparse
from pathlib import Path

import pandas as pd
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
BATCH = 5000

STAR_PROPS = ["source_id", "x", "y", "z", "vx", "vy", "vz", "distance_pc", "phot_g_mean_mag", "bp_rp"]


def batches(rows, size=BATCH):
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


def load(session):
    stars = pd.read_parquet(PROC / "stars.parquet")
    cols = [c for c in STAR_PROPS if c in stars.columns]
    stars = stars[cols].astype(object).where(stars[cols].notna(), None)
    stars["source_id"] = stars["source_id"].astype(int)
    edges = pd.read_csv(PROC / "edges.csv")

    print("Rensar tidigare Star-data ...")
    session.run("MATCH (s:Star) CALL (s) { DETACH DELETE s } IN TRANSACTIONS OF 10000 ROWS").consume()
    session.run("CREATE CONSTRAINT star_id IF NOT EXISTS FOR (s:Star) REQUIRE s.source_id IS UNIQUE").consume()

    rows = stars.to_dict("records")
    print(f"Laddar {len(rows):,} stjärnor ...")
    for b in batches(rows):
        session.run("UNWIND $rows AS r CREATE (s:Star) SET s = r", rows=b).consume()

    erows = edges.to_dict("records")
    print(f"Laddar {len(erows):,} COMOVES-kanter ...")
    for b in batches(erows):
        session.run(
            """UNWIND $rows AS r
               MATCH (a:Star {source_id: r.a}), (b:Star {source_id: r.b})
               CREATE (a)-[:COMOVES {dist_pc: r.dist_pc, dv_kms: r.dv_kms}]->(b)""",
            rows=b,
        ).consume()


def communities(session):
    print("Kör community detection ...")
    session.run("CALL gds.graph.drop('stars', false) YIELD graphName").consume()
    session.run(
        """CALL gds.graph.project('stars', 'Star',
             {COMOVES: {orientation: 'UNDIRECTED', properties: 'dv_kms'}})"""
    ).consume()
    session.run("CALL gds.leiden.write('stars', {writeProperty: 'community'})").consume()
    session.run("CALL gds.graph.drop('stars') YIELD graphName").consume()

    res = session.run("MATCH (s:Star) RETURN s.source_id AS source_id, s.community AS community")
    df = pd.DataFrame(res.data()).astype({"community": "Int64"})
    df.to_csv(PROC / "communities.csv", index=False)
    print("Största communities:", df["community"].value_counts().head(10).tolist())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default="bolt://localhost:7689")
    ap.add_argument("--user", default="neo4j")
    ap.add_argument("--password", default="gaia4secret")
    ap.add_argument("--database", default=None, help="Neo4j-databasnamn (default: standarddatabasen)")
    ap.add_argument("--skip-load", action="store_true")
    args = ap.parse_args()

    with GraphDatabase.driver(args.uri, auth=(args.user, args.password)) as driver:
        with driver.session(database=args.database) as session:
            if not args.skip_load:
                load(session)
            communities(session)


if __name__ == "__main__":
    main()
