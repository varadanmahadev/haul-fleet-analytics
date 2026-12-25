-- availability = share of the eight days (192 h) not covered by equipment downtime; overlapping stops are merged first
WITH d AS (
  SELECT machine, start_time, LEAST(end_time, '2020-07-28') AS end_time FROM delays WHERE category LIKE '%Equipment Down' AND start_time < '2020-07-28'
), flagged AS (
  SELECT *, start_time > COALESCE(MAX(end_time) OVER (PARTITION BY machine ORDER BY start_time, end_time ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), '2000-01-01') AS new_stop FROM d
), grouped AS (
  SELECT *, SUM(new_stop) OVER (PARTITION BY machine ORDER BY start_time, end_time) AS stop_no FROM flagged
), stops AS (
  SELECT machine, TIMESTAMPDIFF(SECOND, MIN(start_time), MAX(end_time)) / 3600 AS hours FROM grouped GROUP BY machine, stop_no
), down AS (SELECT machine, SUM(hours) AS down_hours FROM stops GROUP BY machine)
SELECT t.truck, COUNT(*) AS trips, ROUND(SUM(t.tonnes)) AS tonnes, ROUND(100 * (1 - COALESCE(MAX(d.down_hours), 0) / 192), 1) AS availability_pct,
       ROUND(100 * SUM(t.typical_min) / SUM(t.minutes), 1) AS performance_pct, ROUND(100 * AVG(t.is_late), 1) AS late_pct,
       ROUND(SUM(IF(t.is_late, t.minutes - t.typical_min, 0)) / 60, 1) AS lost_hours
FROM trips t LEFT JOIN down d ON d.machine = t.truck GROUP BY t.truck ORDER BY lost_hours DESC;
