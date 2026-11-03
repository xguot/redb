-- RareEarth relational schema (Milestone 2)
-- Create the 19 normalized tables from the Milestone 1 E-R design.
-- Targets MariaDB (XAMPP) and MySQL 8.0; use utf8mb4_unicode_ci so the
-- data imports cleanly on both engines (MariaDB lacks utf8mb4_0900_ai_ci).

SET NAMES utf8mb4;
SET time_zone = '+00:00';
SET FOREIGN_KEY_CHECKS = 0;

CREATE DATABASE IF NOT EXISTS `rareeart_project`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `rareeart_project`;

-- Staging layer: parsed CIF records and their one-to-one children.

DROP TABLE IF EXISTS `Symmetry_Combined_B_terms`;
DROP TABLE IF EXISTS `Symmetry_Combined_A_terms`;
DROP TABLE IF EXISTS `symmetry_data_combined`;
DROP TABLE IF EXISTS `symmetry_positions`;
DROP TABLE IF EXISTS `symmetry_data`;
DROP TABLE IF EXISTS `refinement_details`;
DROP TABLE IF EXISTS `publication_data`;
DROP TABLE IF EXISTS `point_group_symmetry`;
DROP TABLE IF EXISTS `experimental_details`;
DROP TABLE IF EXISTS `cell_parameters`;
DROP TABLE IF EXISTS `author_data`;
DROP TABLE IF EXISTS `atom_site_data`;
DROP TABLE IF EXISTS `Measurement`;
DROP TABLE IF EXISTS `Publication_Authors`;
DROP TABLE IF EXISTS `Publication`;
DROP TABLE IF EXISTS `Structure`;
DROP TABLE IF EXISTS `User`;
DROP TABLE IF EXISTS `Space_Groups`;
DROP TABLE IF EXISTS `cif_metadata`;

CREATE TABLE `cif_metadata` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `audit_creation_date` VARCHAR(32) DEFAULT NULL,
  `audit_creation_method` VARCHAR(255) DEFAULT NULL,
  `chemical_formula_structural` VARCHAR(255) DEFAULT NULL,
  `chemical_formula_sum` VARCHAR(255) DEFAULT NULL,
  `chemical_name_mineral` VARCHAR(255) DEFAULT NULL,
  `chemical_compound_source` VARCHAR(255) DEFAULT NULL,
  `chemical_name_structure_type` VARCHAR(255) DEFAULT NULL,
  `database_code_PCD` INT DEFAULT NULL,
  `chemical_melting_point` VARCHAR(64) DEFAULT NULL,
  `image_data` LONGTEXT,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cif_pcd` (`database_code_PCD`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `atom_site_data` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `atom_site_label` VARCHAR(255) DEFAULT NULL,
  `atom_site_type_symbol` VARCHAR(255) DEFAULT NULL,
  `atom_site_Wyckoff_symbol` VARCHAR(255) DEFAULT NULL,
  `atom_site_symmetry_multiplicity` INT DEFAULT NULL,
  `atom_site_fract_x` DOUBLE DEFAULT NULL,
  `atom_site_fract_y` DOUBLE DEFAULT NULL,
  `atom_site_fract_z` DOUBLE DEFAULT NULL,
  `atom_site_occupancy` DOUBLE DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_atom_cif` (`cif_id`),
  CONSTRAINT `fk_atom_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `author_data` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `author_name` VARCHAR(255) DEFAULT NULL,
  `author_address` TEXT,
  PRIMARY KEY (`id`),
  KEY `idx_author_cif` (`cif_id`),
  CONSTRAINT `fk_author_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `cell_parameters` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `cell_length_a` DOUBLE DEFAULT NULL,
  `cell_length_b` DOUBLE DEFAULT NULL,
  `cell_length_c` DOUBLE DEFAULT NULL,
  `cell_angle_alpha` DOUBLE DEFAULT NULL,
  `cell_angle_beta` DOUBLE DEFAULT NULL,
  `cell_angle_gamma` DOUBLE DEFAULT NULL,
  `cell_formula_units_Z` INT DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cell_cif` (`cif_id`),
  CONSTRAINT `fk_cell_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `experimental_details` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `exptl_crystal_colour` VARCHAR(255) DEFAULT NULL,
  `exptl_crystal_density_meas` DOUBLE DEFAULT NULL,
  `cell_measurement_temperature` VARCHAR(64) DEFAULT NULL,
  `cell_measurement_radiation` VARCHAR(255) DEFAULT NULL,
  `cell_measurement_reflns_used` VARCHAR(64) DEFAULT NULL,
  `diffrn_ambient_temperature` VARCHAR(64) DEFAULT NULL,
  `diffrn_measurement_device` VARCHAR(255) DEFAULT NULL,
  `diffrn_measurement_device_type` VARCHAR(255) DEFAULT NULL,
  `diffrn_radiation_type` VARCHAR(255) DEFAULT NULL,
  `diffrn_reflns_number` INT DEFAULT NULL,
  `exptl_absorpt_coefficient_mu` DOUBLE DEFAULT NULL,
  `exptl_absorpt_correction_type` VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_expt_cif` (`cif_id`),
  CONSTRAINT `fk_expt_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `point_group_symmetry` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `point_group` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_pg_cif` (`cif_id`),
  CONSTRAINT `fk_pg_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `publication_data` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `publ_section_title` TEXT,
  `journal_coden_ASTM` VARCHAR(64) DEFAULT NULL,
  `journal_year` VARCHAR(16) DEFAULT NULL,
  `journal_volume` VARCHAR(64) DEFAULT NULL,
  `journal_page_first` VARCHAR(64) DEFAULT NULL,
  `journal_page_last` VARCHAR(64) DEFAULT NULL,
  `journal_language` VARCHAR(64) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_publ_cif` (`cif_id`),
  CONSTRAINT `fk_publ_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `refinement_details` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `computing_structure_solution` TEXT,
  `refine_ls_number_parameters` INT DEFAULT NULL,
  `refine_ls_number_reflns` INT DEFAULT NULL,
  `refine_ls_R_factor_all` DOUBLE DEFAULT NULL,
  `refine_ls_wR_factor_all` DOUBLE DEFAULT NULL,
  `computing_structure_refinement` TEXT,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_ref_cif` (`cif_id`),
  CONSTRAINT `fk_ref_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Space-group lookup shared by the staging and curated layers.

CREATE TABLE `Space_Groups` (
  `space_group_it_number` INT NOT NULL,
  `space_group_hm` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`space_group_it_number`),
  UNIQUE KEY `uq_sg_hm` (`space_group_hm`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `symmetry_data` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `space_group_it_number` INT NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_sym_cif` (`cif_id`),
  KEY `idx_sym_sg` (`space_group_it_number`),
  CONSTRAINT `fk_sym_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_sym_sg` FOREIGN KEY (`space_group_it_number`)
    REFERENCES `Space_Groups` (`space_group_it_number`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `symmetry_positions` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `symmetry_equiv_pos_site_id` VARCHAR(64) DEFAULT NULL,
  `symmetry_equiv_pos_as_xyz` VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_spos_cif` (`cif_id`),
  CONSTRAINT `fk_spos_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `symmetry_data_combined` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `U_value` DOUBLE NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_sdc_cif_u` (`cif_id`, `U_value`),
  CONSTRAINT `fk_sdc_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Symmetry_Combined_A_terms` (
  `sdc_id` INT NOT NULL,
  `term_label` VARCHAR(32) NOT NULL,
  `value` DOUBLE DEFAULT NULL,
  PRIMARY KEY (`sdc_id`, `term_label`),
  CONSTRAINT `fk_a_sdc` FOREIGN KEY (`sdc_id`)
    REFERENCES `symmetry_data_combined` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Symmetry_Combined_B_terms` (
  `sdc_id` INT NOT NULL,
  `term_label` VARCHAR(32) NOT NULL,
  `value` DOUBLE DEFAULT NULL,
  PRIMARY KEY (`sdc_id`, `term_label`),
  CONSTRAINT `fk_b_sdc` FOREIGN KEY (`sdc_id`)
    REFERENCES `symmetry_data_combined` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Curated layer: users, structures, publications, and measurements.

CREATE TABLE `User` (
  `user_id` INT NOT NULL AUTO_INCREMENT,
  `username` VARCHAR(64) NOT NULL,
  `email` VARCHAR(255) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `role` VARCHAR(32) NOT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uq_user_name` (`username`),
  UNIQUE KEY `uq_user_email` (`email`),
  CONSTRAINT `chk_user_role`
    CHECK (`role` IN ('curator', 'researcher', 'viewer'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Structure` (
  `structure_id` INT NOT NULL AUTO_INCREMENT,
  `cif_id` INT NOT NULL,
  `canonical_formula` VARCHAR(255) NOT NULL,
  `source_database` VARCHAR(32) NOT NULL,
  `source_code` VARCHAR(64) NOT NULL,
  `space_group_it_number` INT DEFAULT NULL,
  `prototype` VARCHAR(255) DEFAULT NULL,
  `pearson_symbol` VARCHAR(32) DEFAULT NULL,
  `a` DOUBLE DEFAULT NULL,
  `b` DOUBLE DEFAULT NULL,
  `c` DOUBLE DEFAULT NULL,
  `alpha` DOUBLE DEFAULT NULL,
  `beta` DOUBLE DEFAULT NULL,
  `gamma` DOUBLE DEFAULT NULL,
  `Z` INT DEFAULT NULL,
  `cif_path` VARCHAR(512) DEFAULT NULL,
  PRIMARY KEY (`structure_id`),
  UNIQUE KEY `uq_struct_cif` (`cif_id`),
  UNIQUE KEY `uq_struct_src` (`source_database`, `source_code`),
  KEY `idx_struct_sg` (`space_group_it_number`),
  CONSTRAINT `fk_struct_cif` FOREIGN KEY (`cif_id`)
    REFERENCES `cif_metadata` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_struct_sg` FOREIGN KEY (`space_group_it_number`)
    REFERENCES `Space_Groups` (`space_group_it_number`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Publication` (
  `publication_id` INT NOT NULL AUTO_INCREMENT,
  `doi` VARCHAR(255) NOT NULL,
  `title` TEXT,
  `journal` VARCHAR(255) DEFAULT NULL,
  `volume` VARCHAR(64) DEFAULT NULL,
  `page_first` VARCHAR(64) DEFAULT NULL,
  `year` VARCHAR(16) DEFAULT NULL,
  PRIMARY KEY (`publication_id`),
  UNIQUE KEY `uq_pub_doi` (`doi`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Publication_Authors` (
  `publication_id` INT NOT NULL,
  `author_name` VARCHAR(255) NOT NULL,
  PRIMARY KEY (`publication_id`, `author_name`),
  CONSTRAINT `fk_pa_pub` FOREIGN KEY (`publication_id`)
    REFERENCES `Publication` (`publication_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Measurement` (
  `measurement_id` INT NOT NULL AUTO_INCREMENT,
  `structure_id` INT NOT NULL,
  `publication_id` INT NOT NULL,
  `submitted_by` INT NOT NULL,
  `grade` VARCHAR(16) NOT NULL,
  `match_index_4648` INT NOT NULL,
  `raw_properties` JSON NOT NULL,
  `normalized_properties` JSON DEFAULT NULL,
  `not_usable_reason_code` VARCHAR(8) DEFAULT NULL,
  PRIMARY KEY (`measurement_id`),
  UNIQUE KEY `uq_meas_match` (`match_index_4648`),
  KEY `idx_meas_struct` (`structure_id`),
  KEY `idx_meas_pub` (`publication_id`),
  KEY `idx_meas_owner` (`submitted_by`),
  CONSTRAINT `fk_meas_struct` FOREIGN KEY (`structure_id`)
    REFERENCES `Structure` (`structure_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_meas_pub` FOREIGN KEY (`publication_id`)
    REFERENCES `Publication` (`publication_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_meas_owner` FOREIGN KEY (`submitted_by`)
    REFERENCES `User` (`user_id`) ON DELETE RESTRICT,
  CONSTRAINT `chk_meas_grade`
    CHECK (`grade` IN ('A', 'B', 'C', 'Not usable')),
  CONSTRAINT `chk_meas_raw_json`
    CHECK (JSON_VALID(`raw_properties`)),
  CONSTRAINT `chk_meas_norm_json`
    CHECK (JSON_VALID(`normalized_properties`))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
