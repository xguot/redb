-- Add dataset and version metadata with a single-row guard.
-- The import step records the seed hash and version key once per database.

CREATE TABLE `Dataset_Version` (
  `version_id` INT NOT NULL,
  `version_key` VARCHAR(64) NOT NULL,
  `seed_hash` CHAR(64) NOT NULL,
  `description` TEXT,
  `applied_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`version_id`),
  CONSTRAINT `chk_dataset_single` CHECK (`version_id` = 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
