-- Add review and timestamp columns to Measurement.
-- Review status is distinct from quality grade per the team plan. Existing
-- seed rows default to pending and carry no reviewer.

ALTER TABLE `Measurement`
  ADD COLUMN `review_status` VARCHAR(16) NOT NULL DEFAULT 'pending'
    AFTER `grade`,
  ADD COLUMN `reviewed_by` INT DEFAULT NULL AFTER `review_status`,
  ADD COLUMN `reviewed_at` DATETIME DEFAULT NULL AFTER `reviewed_by`,
  ADD COLUMN `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    AFTER `reviewed_at`,
  ADD COLUMN `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ON UPDATE CURRENT_TIMESTAMP AFTER `created_at`,
  ADD CONSTRAINT `fk_meas_reviewer` FOREIGN KEY (`reviewed_by`)
    REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  ADD CONSTRAINT `chk_meas_review` CHECK
    (`review_status` IN ('pending', 'approved', 'rejected'));
