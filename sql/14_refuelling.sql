-- does risk rise with time since the truck last finished refuelling?
WITH x AS (
  SELECT t.is_late, (SELECT TIMESTAMPDIFF(MINUTE, MAX(d.end_time), t.start_time) / 60 FROM delays d
                     WHERE d.machine = t.truck AND d.cause = 'Refuelling' AND d.end_time <= t.start_time) AS hours_since,
         EXISTS (SELECT 1 FROM trip_loss l WHERE l.cycle_id = t.cycle_id AND l.cause = 'Refuelling') AS late_with_refuel
  FROM trips t)
SELECT CASE WHEN hours_since < 6 THEN '00-06' WHEN hours_since < 12 THEN '06-12' WHEN hours_since < 18 THEN '12-18' WHEN hours_since < 24 THEN '18-24'
            WHEN hours_since < 30 THEN '24-30' ELSE '30+' END AS hours_since_refuel,
       COUNT(*) AS trips, ROUND(100 * AVG(is_late), 1) AS late_pct, ROUND(100 * AVG(late_with_refuel), 1) AS late_with_refuel_pct
FROM x WHERE hours_since IS NOT NULL GROUP BY 1 ORDER BY 1;
