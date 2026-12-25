SELECT c.machine, m.model, m.machine_type, COUNT(*) AS loads, ROUND(SUM(payload_kg) / 1e6, 1) AS kilotonnes,
       ROUND(SUM(payload_kg) / 1000 / (SUM(TIMESTAMPDIFF(SECOND, start_time, end_time)) / 3600)) AS tonnes_per_cycle_hour
FROM cycles c JOIN machines m USING (machine)
WHERE cycle_type = 'loader' AND payload_kg > 0 AND TIMESTAMPDIFF(SECOND, start_time, end_time) BETWEEN 30 AND 3600
GROUP BY c.machine, m.model, m.machine_type ORDER BY tonnes_per_cycle_hour DESC;
