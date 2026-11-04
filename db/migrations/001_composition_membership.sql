-- Add composition and element membership tables for the curated layer.
-- Backfill runs separately through scripts/backfill_app_lookups.py after the
-- synthetic seed import and all migrations are applied.

CREATE TABLE `Composition` (
  `composition_id` INT NOT NULL AUTO_INCREMENT,
  `canonical_formula` VARCHAR(255) NOT NULL,
  `element_count` INT NOT NULL,
  PRIMARY KEY (`composition_id`),
  UNIQUE KEY `uq_comp_formula` (`canonical_formula`),
  CONSTRAINT `chk_comp_elements` CHECK (`element_count` > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Composition_Element` (
  `composition_id` INT NOT NULL,
  `element_symbol` VARCHAR(8) NOT NULL,
  `atomic_count` INT NOT NULL,
  PRIMARY KEY (`composition_id`, `element_symbol`),
  CONSTRAINT `fk_ce_comp` FOREIGN KEY (`composition_id`)
    REFERENCES `Composition` (`composition_id`) ON DELETE CASCADE,
  CONSTRAINT `chk_ce_count` CHECK (`atomic_count` > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
