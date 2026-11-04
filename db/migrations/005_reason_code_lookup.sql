-- Add a synthetic reason-code lookup for not usable measurements and link
-- it from Measurement. Codes match the seed generator values #01 through #11.
-- The rows are static application lookup data, carried here so the foreign
-- key below validates against existing seed measurements.

CREATE TABLE `Reason_Code` (
  `code` VARCHAR(8) NOT NULL,
  `label` VARCHAR(255) NOT NULL,
  `description` TEXT,
  PRIMARY KEY (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT IGNORE INTO `Reason_Code` (`code`, `label`, `description`)
SELECT '#01', 'Synthetic reason 01', 'Synthetic demonstration reason code'
UNION ALL SELECT '#02', 'Synthetic reason 02', 'Synthetic demonstration reason code'
UNION ALL SELECT '#03', 'Synthetic reason 03', 'Synthetic demonstration reason code'
UNION ALL SELECT '#04', 'Synthetic reason 04', 'Synthetic demonstration reason code'
UNION ALL SELECT '#05', 'Synthetic reason 05', 'Synthetic demonstration reason code'
UNION ALL SELECT '#06', 'Synthetic reason 06', 'Synthetic demonstration reason code'
UNION ALL SELECT '#07', 'Synthetic reason 07', 'Synthetic demonstration reason code'
UNION ALL SELECT '#08', 'Synthetic reason 08', 'Synthetic demonstration reason code'
UNION ALL SELECT '#09', 'Synthetic reason 09', 'Synthetic demonstration reason code'
UNION ALL SELECT '#10', 'Synthetic reason 10', 'Synthetic demonstration reason code'
UNION ALL SELECT '#11', 'Synthetic reason 11', 'Synthetic demonstration reason code';

ALTER TABLE `Measurement`
  ADD CONSTRAINT `fk_meas_reason` FOREIGN KEY (`not_usable_reason_code`)
    REFERENCES `Reason_Code` (`code`) ON DELETE RESTRICT;
