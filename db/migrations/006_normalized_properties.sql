-- Add typed normalized properties for measurements with normalized values.
-- One row per measurement and property; the JSON column stays the source of
-- truth. Backfill runs through scripts/backfill_app_lookups.py.

CREATE TABLE `Normalized_Property` (
  `normalized_property_id` INT NOT NULL AUTO_INCREMENT,
  `measurement_id` INT NOT NULL,
  `property_name` VARCHAR(64) NOT NULL,
  `value` DOUBLE NOT NULL,
  `unit` VARCHAR(32) DEFAULT NULL,
  PRIMARY KEY (`normalized_property_id`),
  UNIQUE KEY `uq_norm_meas_name` (`measurement_id`, `property_name`),
  CONSTRAINT `fk_norm_meas` FOREIGN KEY (`measurement_id`)
    REFERENCES `Measurement` (`measurement_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
