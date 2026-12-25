SELECT COUNT(*) AS trips, ROUND(SUM(tonnes)) AS tonnes, ROUND(SUM(minutes) / 60, 1) AS trip_hours, SUM(is_late) AS late_trips,
       ROUND(100 * AVG(is_late), 1) AS late_pct, ROUND(SUM(IF(is_late, minutes - typical_min, 0)) / 60, 1) AS lost_hours,
       ROUND(100 * SUM(IF(is_late, minutes - typical_min, 0)) / SUM(minutes), 1) AS lost_pct,
       ROUND(SUM(tonnes) / (SUM(minutes) / 60), 1) AS tonnes_per_hour
FROM trips;
