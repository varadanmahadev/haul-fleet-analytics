SELECT q.loading_unit, m.model, COUNT(*) AS trips, ROUND(AVG(q.queue_min), 1) AS avg_queue_min, ROUND(SUM(q.queue_min) / 60, 1) AS queue_hours,
       ROUND(100 * AVG(q.queue_min > 5), 1) AS over_5_min_pct, ROUND(100 * AVG(t.is_late), 1) AS late_pct
FROM trip_loads q JOIN trips t USING (cycle_id) JOIN machines m ON m.machine = q.loading_unit
GROUP BY q.loading_unit, m.model ORDER BY queue_hours DESC;
