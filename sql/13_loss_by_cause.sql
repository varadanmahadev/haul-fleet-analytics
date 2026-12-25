WITH c AS (SELECT cause, category, COUNT(DISTINCT cycle_id) AS late_trips, SUM(lost_min) / 60 AS lost_hours FROM trip_loss GROUP BY cause, category)
SELECT cause, category, late_trips, ROUND(lost_hours, 1) AS lost_hours, ROUND(100 * lost_hours / SUM(lost_hours) OVER (), 1) AS share_pct,
       ROUND(100 * SUM(lost_hours) OVER (ORDER BY lost_hours DESC) / SUM(lost_hours) OVER (), 1) AS running_pct
FROM c ORDER BY lost_hours DESC;
