-- Complete the demo contract without changing previously applied migrations.
ALTER TABLE `Measurement`
  MODIFY `match_index_4648` INT DEFAULT NULL,
  MODIFY `grade` VARCHAR(16) DEFAULT NULL,
  ADD COLUMN `synthetic` BOOLEAN NOT NULL DEFAULT TRUE,
  ADD CONSTRAINT `chk_demo_only` CHECK (`synthetic` = TRUE),
  ADD CONSTRAINT `chk_review_grade` CHECK
    (`review_status` <> 'approved' OR `grade` IS NOT NULL),
  ADD CONSTRAINT `chk_grade_reason` CHECK (
    (`grade` IS NOT NULL AND `grade` = 'Not usable' AND `not_usable_reason_code` IS NOT NULL)
    OR ((`grade` IS NULL OR `grade` IN ('A', 'B', 'C')) AND `not_usable_reason_code` IS NULL));

-- Seed rows represent already reviewed demo examples. Future submissions default pending.
UPDATE `Measurement` SET `review_status` = 'approved', `reviewed_by` = 1,
  `reviewed_at` = CURRENT_TIMESTAMP WHERE `match_index_4648` IS NOT NULL;

ALTER TABLE `Structure` ADD COLUMN `composition_id` INT DEFAULT NULL,
  ADD CONSTRAINT `fk_structure_composition` FOREIGN KEY (`composition_id`)
    REFERENCES `Composition` (`composition_id`);

ALTER TABLE `Session` ADD COLUMN `revoked_at` DATETIME DEFAULT NULL,
  ADD KEY `idx_session_expiry` (`expires_at`),
  ADD CONSTRAINT `chk_session_expiry` CHECK (`expires_at` > `created_at`);

ALTER TABLE `Dataset_Version` ADD COLUMN `revision` BIGINT NOT NULL DEFAULT 1;

CREATE VIEW `benchmark_magnetic_properties` AS
  SELECT * FROM `Measurement` WHERE `review_status` = 'approved' AND `grade` IN ('A', 'B');
CREATE VIEW `usable_magnetic_properties` AS
  SELECT * FROM `Measurement` WHERE `review_status` = 'approved' AND `grade` IN ('A', 'B', 'C');

CREATE TRIGGER `measurement_revision_insert` AFTER INSERT ON `Measurement`
  FOR EACH ROW UPDATE `Dataset_Version` SET `revision` = `revision` + 1 WHERE `version_id` = 1;
CREATE TRIGGER `measurement_revision_update` AFTER UPDATE ON `Measurement`
  FOR EACH ROW UPDATE `Dataset_Version` SET `revision` = `revision` + 1 WHERE `version_id` = 1;
CREATE TRIGGER `measurement_revision_delete` AFTER DELETE ON `Measurement`
  FOR EACH ROW UPDATE `Dataset_Version` SET `revision` = `revision` + 1 WHERE `version_id` = 1;
