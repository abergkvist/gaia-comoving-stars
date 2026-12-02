// Demofrågor för COMOVES-grafen (fungerar i både Memgraph och Neo4j)

// 1. De största grupperna
MATCH (s:Star) WHERE s.community IS NOT NULL
RETURN s.community AS grupp, count(*) AS stjarnor,
       round(avg(s.distance_pc)) AS medelavstand_pc
ORDER BY stjarnor DESC LIMIT 10;

// 2. Närmaste gruppen till solen (minst 10 medlemmar)
MATCH (s:Star) WHERE s.community IS NOT NULL
WITH s.community AS grupp, count(*) AS n, avg(s.distance_pc) AS d
WHERE n >= 10
RETURN grupp, n, round(d) AS avstand_pc ORDER BY d LIMIT 5;

// 3. Visa en grupp med kanter (för grafvisualisering)
MATCH (a:Star)-[r:COMOVES]-(b:Star)
WHERE a.community = $grupp AND b.community = $grupp
RETURN a, r, b LIMIT 500;

// 4. "Broar": stjärnor med kanter till flera grupper
MATCH (s:Star)-[:COMOVES]-(n:Star)
WITH s, collect(DISTINCT n.community) AS grupper
WHERE size(grupper) > 1
RETURN s.source_id, s.community, grupper ORDER BY size(grupper) DESC LIMIT 20;

// 5. Gruppens gemensamma rörelse (medelhastighet och spridning)
MATCH (s:Star {community: $grupp})
RETURN count(*) AS n,
       avg(s.vx) AS vx, avg(s.vy) AS vy, avg(s.vz) AS vz,
       stDev(s.vx) AS sx, stDev(s.vy) AS sy, stDev(s.vz) AS sz;
