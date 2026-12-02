"""
Steg 3: Ladda stjärnor och kanter i Memgraph eller Neo4j via Bolt och kör community detection.

  python scripts/03_load_graph.py --db memgraph --uri bolt://localhost:7690   # compose.yaml, ingen auth
  python scripts/03_load_graph.py --db neo4j --uri bolt://localhost:7689 --user neo4j --password gaia4secret  # compose.yaml
  python scripts/03_load_graph.py --db memgraph --uri bolt://localhost:7690 --skip-load   # bara community detection

Memgraph: kräver MAGE (t.ex. docker-imagen memgraph/memgraph-mage) -> community_detection.get()  (Louvain)
Neo4j:    kräver Graph Data Science-pluginet -> gds.leiden.write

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


def load(session, db):
    stars = pd.read_parquet(PROC / "stars.parquet")
    cols = [c for c in STAR_PROPS if c in stars.columns]
    stars = stars[cols].astype(object).where(stars[cols].notna(), None)
    stars["source_id"] = stars["source_id"].astype(int)
    edges = pd.read_csv(PROC / "edges.csv")

    print("Rensar tidigare Star-data ...")
    if db == "memgraph":
        session.run("MATCH (s:Star) DETACH DELETE s").consume()
        session.run("CREATE INDEX ON :Star(source_id)").consume()
    else:
        session.run("MATCH (s:Star) CALL { WITH s DETACH DELETE s } IN TRANSACTIONS OF 10000 ROWS").consume()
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


def communities(session, db):
    print("Kör community detection ...")
    if db == "memgraph":
        session.run(
            """CALL community_detection.get()
               YIELD node, community_id
               // -1 = stjärna utan community; null hindrar att de räknas som en jättegrupp
               SET node.community = CASE WHEN community_id >= 0 THEN community_id END"""
        ).consume()
    else:
        session.run("CALL gds.graph.drop('stars', false) YIELD graphName").consume()
        session.run(
            """CALL gds.graph.project('stars', 'Star',
                 {COMOVES: {orientation: 'UNDIRECTED', properties: 'dv_kms'}})"""
        ).consume()
        session.run("CALL gds.leiden.write('stars', {writeProperty: 'community'})").consume()
        session.run("CALL gds.graph.drop('stars')").consume()

    res = session.run("MATCH (s:Star) RETURN s.source_id AS source_id, s.community AS community")
    df = pd.DataFrame(res.data()).astype({"community": "Int64"})
    df.to_csv(PROC / "communities.csv", index=False)
    print("Största communities:", df["community"].value_counts().head(10).tolist())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", choices=["memgraph", "neo4j"], default="memgraph")
    ap.add_argument("--uri", default="bolt://localhost:7687")
    ap.add_argument("--user", default="")
    ap.add_argument("--password", default="")
    ap.add_argument("--database", default=None, help="Neo4j-databasnamn (default: standarddatabasen)")
    ap.add_argument("--skip-load", action="store_true")
    args = ap.parse_args()

    auth = (args.user, args.password) if args.user else None
    with GraphDatabase.driver(args.uri, auth=auth) as driver:
        with driver.session(database=args.database) as session:
            if not args.skip_load:
                load(session, args.db)
            communities(session, args.db)


if __name__ == "__main__":
    main()
