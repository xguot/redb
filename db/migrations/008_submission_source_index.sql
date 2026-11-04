-- Add a nullable source index for new researcher submissions.
-- measurement_id is already auto-increment; the source index is the optional
-- identifier a researcher assigns. Multiple NULL values stay allowed.

ALTER TABLE `Measurement`
  ADD COLUMN `source_index` INT DEFAULT NULL AFTER `not_usable_reason_code`,
  ADD UNIQUE KEY `uq_meas_source` (`submitted_by`, `source_index`);
