SELECT route, COUNT(*) AS trips, ROUND(AVG(typical_min), 1) AS typical_min, ROUND(100 * AVG(is_late), 1) AS late_pct,
       ROUND(SUM(IF(is_late, minutes - typical_min, 0)) / 60, 1) AS lost_hours, ROUND(SUM(tonnes) / (SUM(minutes) / 60), 1) AS tonnes_per_hour,
       RANK() OVER (ORDER BY SUM(IF(is_late, minutes - typical_min, 0)) DESC) AS loss_rank
FROM trips GROUP BY route HAVING trips >= 100 ORDER BY loss_rank;
