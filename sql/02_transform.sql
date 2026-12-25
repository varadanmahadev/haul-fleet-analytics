-- one row per usable truck trip, compared with the typical time for its route
-- left out: under 2 minutes (false starts) and over 3 hours (parked or in the workshop)
CREATE TABLE trips AS
WITH usable AS (
  SELECT cycle_id, machine AS truck, source, destination, CONCAT(source, ' > ', destination) AS route,
         start_time, end_time, TIMESTAMPDIFF(SECOND, start_time, end_time) / 60 AS minutes, payload_kg / 1000 AS tonnes
  FROM cycles
  WHERE cycle_type = 'truck' AND source IS NOT NULL AND destination IS NOT NULL AND destination <> 'NA'
    AND TIMESTAMPDIFF(SECOND, start_time, end_time) BETWEEN 120 AND 10800
), by_route AS (
  SELECT route, minutes, ROW_NUMBER() OVER (PARTITION BY route ORDER BY minutes) AS rn, COUNT(*) OVER (PARTITION BY route) AS n FROM usable
), by_source AS (
  SELECT source, minutes, ROW_NUMBER() OVER (PARTITION BY source ORDER BY minutes) AS rn, COUNT(*) OVER (PARTITION BY source) AS n FROM usable
), route_median AS (
  SELECT route, MAX(n) AS n, AVG(minutes) AS median_min FROM by_route WHERE rn IN (FLOOR((n + 1) / 2), CEIL((n + 1) / 2)) GROUP BY route
), source_median AS (
  SELECT source, AVG(minutes) AS median_min FROM by_source WHERE rn IN (FLOOR((n + 1) / 2), CEIL((n + 1) / 2)) GROUP BY source
)
SELECT u.*, IF(r.n >= 20, r.median_min, s.median_min) AS typical_min,
       u.minutes - IF(r.n >= 20, r.median_min, s.median_min) > 10 AS is_late
FROM usable u JOIN route_median r USING (route) JOIN source_median s USING (source);

ALTER TABLE trips ADD PRIMARY KEY (cycle_id), ADD INDEX (truck, start_time);

-- which shovel or loader filled each trip: same place, same payload, load finished during the trip
CREATE TABLE trip_loads AS
WITH pairs AS (
  SELECT t.cycle_id, l.cycle_id AS load_id, l.machine AS loading_unit, l.queue_sec / 60 AS queue_min
  FROM trips t JOIN cycles l ON l.cycle_type = 'loader' AND l.source = t.source AND l.payload_kg > 0
   AND ROUND(l.payload_kg) = ROUND(t.tonnes * 1000)
   AND l.end_time BETWEEN t.start_time - INTERVAL 1 MINUTE AND t.end_time + INTERVAL 1 MINUTE
), counted AS (
  SELECT *, COUNT(*) OVER (PARTITION BY cycle_id) AS per_trip, COUNT(*) OVER (PARTITION BY load_id) AS per_load FROM pairs
)
SELECT cycle_id, load_id, loading_unit, queue_min FROM counted WHERE per_trip = 1 AND per_load = 1;

ALTER TABLE trip_loads ADD PRIMARY KEY (cycle_id);

-- minutes lost on late trips, by cause:
--   1. delays logged on that truck during the trip
--   2. queue at the shovel beyond the normal (median) queue
--   3. whatever is left has no recorded cause
CREATE TABLE trip_loss AS
WITH late AS (
  SELECT cycle_id, truck, start_time, end_time, minutes - typical_min AS lost_min FROM trips WHERE is_late
), overlap_min AS (
  SELECT l.cycle_id, d.cause, d.category, l.lost_min,
         SUM(TIMESTAMPDIFF(SECOND, GREATEST(l.start_time, d.start_time), LEAST(l.end_time, d.end_time))) / 60 AS delay_min
  FROM late l JOIN delays d ON d.machine = l.truck AND d.start_time < l.end_time AND d.end_time > l.start_time
  GROUP BY l.cycle_id, d.cause, d.category, l.lost_min
), logged AS (
  -- overlapping delays are scaled down so a trip never explains more time than it lost
  SELECT cycle_id, cause, category, delay_min * LEAST(1, lost_min / SUM(delay_min) OVER (PARTITION BY cycle_id)) AS cause_min
  FROM overlap_min WHERE delay_min > 0
), ranked_queue AS (
  SELECT queue_min, ROW_NUMBER() OVER (ORDER BY queue_min) AS rn, COUNT(*) OVER () AS n FROM trip_loads
), normal_queue AS (
  SELECT AVG(queue_min) AS median_min FROM ranked_queue WHERE rn IN (FLOOR((n + 1) / 2), CEIL((n + 1) / 2))
), remaining AS (
  SELECT l.cycle_id, l.lost_min - COALESCE(g.explained, 0) AS left_min, GREATEST(COALESCE(q.queue_min, 0) - n.median_min, 0) AS extra_queue
  FROM late l CROSS JOIN normal_queue n LEFT JOIN trip_loads q USING (cycle_id)
  LEFT JOIN (SELECT cycle_id, SUM(cause_min) AS explained FROM logged GROUP BY cycle_id) g USING (cycle_id)
)
SELECT cycle_id, cause, category, cause_min AS lost_min FROM logged
UNION ALL
SELECT cycle_id, 'Queue at shovel', 'Found by matching loads', LEAST(left_min, extra_queue) FROM remaining WHERE LEAST(left_min, extra_queue) > 0.01
UNION ALL
SELECT cycle_id, 'No cause recorded', 'Not recorded', left_min - extra_queue FROM remaining WHERE left_min - extra_queue > 0.01;
