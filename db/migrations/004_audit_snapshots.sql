-- Add durable audit snapshots for reviewer and owner changes.
-- The application stores before and after states as JSON objects.

CREATE TABLE `Audit_Snapshot` (
  `snapshot_id` INT NOT NULL AUTO_INCREMENT,
  `table_name` VARCHAR(64) NOT NULL,
  `record_id` INT NOT NULL,
  `action` VARCHAR(16) NOT NULL,
  `before_state` JSON DEFAULT NULL,
  `after_state` JSON DEFAULT NULL,
  `changed_by` INT DEFAULT NULL,
  `changed_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`snapshot_id`),
  KEY `idx_audit_target` (`table_name`, `record_id`),
  CONSTRAINT `fk_audit_user` FOREIGN KEY (`changed_by`)
    REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `chk_audit_action` CHECK
    (`action` IN ('create', 'update', 'delete', 'review')),
  CONSTRAINT `chk_audit_before_json` CHECK (JSON_VALID(`before_state`)),
  CONSTRAINT `chk_audit_after_json` CHECK (JSON_VALID(`after_state`))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
