SELECT DATE(start_time) AS day, COUNT(*) AS trips, ROUND(SUM(tonnes)) AS tonnes, ROUND(100 * AVG(is_late), 1) AS late_pct,
       ROUND(SUM(IF(is_late, minutes - typical_min, 0)) / 60, 1) AS lost_hours, ROUND(SUM(tonnes) / (SUM(minutes) / 60), 1) AS tonnes_per_hour
FROM trips GROUP BY day ORDER BY day;
