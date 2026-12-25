DROP TABLE IF EXISTS trip_loss, trip_loads, trips, cycles, delays, machines;

CREATE TABLE machines (
  machine      VARCHAR(20) PRIMARY KEY,
  model        VARCHAR(50),
  machine_type VARCHAR(30)
);

CREATE TABLE cycles (
  cycle_id    INT PRIMARY KEY,
  machine     VARCHAR(20) NOT NULL,
  cycle_type  ENUM('truck', 'loader') NOT NULL,
  source      VARCHAR(50),
  destination VARCHAR(50),
  start_time  DATETIME NOT NULL,
  end_time    DATETIME NOT NULL,
  payload_kg  DOUBLE,
  queue_sec   DOUBLE,
  INDEX (cycle_type, source, end_time),
  INDEX (machine, start_time)
);

CREATE TABLE delays (
  delay_id   BIGINT PRIMARY KEY,
  machine    VARCHAR(20) NOT NULL,
  cause      VARCHAR(80),
  category   VARCHAR(50),
  start_time DATETIME NOT NULL,
  end_time   DATETIME NOT NULL,
  INDEX (machine, start_time, end_time)
);
