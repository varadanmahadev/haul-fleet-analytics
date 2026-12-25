SELECT 'Truck cycles' AS check_name, COUNT(*) AS value FROM cycles WHERE cycle_type = 'truck'
UNION ALL SELECT 'Under 2 minutes', COUNT(*) FROM cycles WHERE cycle_type = 'truck' AND TIMESTAMPDIFF(SECOND, start_time, end_time) < 120
UNION ALL SELECT 'Over 3 hours', COUNT(*) FROM cycles WHERE cycle_type = 'truck' AND TIMESTAMPDIFF(SECOND, start_time, end_time) > 10800
UNION ALL SELECT 'Usable trips', COUNT(*) FROM trips
UNION ALL SELECT 'Trips with no load recorded', COUNT(*) FROM trips WHERE tonnes = 0
UNION ALL SELECT 'Trucks', COUNT(DISTINCT truck) FROM trips
UNION ALL SELECT 'Trips matched to a loading unit', COUNT(*) FROM trip_loads;
