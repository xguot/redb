-- Final table definitions after migrations 001-010.
-- Inspected from the deployed MySQL 8.4 demo on 2026-12-05.
-- Schema only: no scientific records, accounts, passwords, or session state.
-- For a populated installation use scripts/setup_demo.py instead.

CREATE TABLE `Composition` (
  `composition_id` int NOT NULL AUTO_INCREMENT,
  `canonical_formula` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `element_count` int NOT NULL,
  PRIMARY KEY (`composition_id`),
  UNIQUE KEY `uq_comp_formula` (`canonical_formula`),
  CONSTRAINT `chk_comp_elements` CHECK ((`element_count` > 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Dataset_Version` (
  `version_id` int NOT NULL,
  `version_key` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `seed_hash` char(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `description` text COLLATE utf8mb4_unicode_ci,
  `applied_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `revision` bigint NOT NULL DEFAULT '1',
  PRIMARY KEY (`version_id`),
  CONSTRAINT `chk_dataset_single` CHECK ((`version_id` = 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Publication` (
  `publication_id` int NOT NULL AUTO_INCREMENT,
  `doi` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title` text COLLATE utf8mb4_unicode_ci,
  `journal` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `volume` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `page_first` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `year` varchar(16) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`publication_id`),
  UNIQUE KEY `uq_pub_doi` (`doi`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Reason_Code` (
  `code` varchar(8) COLLATE utf8mb4_unicode_ci NOT NULL,
  `label` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `description` text COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Space_Groups` (
  `space_group_it_number` int NOT NULL,
  `space_group_hm` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`space_group_it_number`),
  UNIQUE KEY `uq_sg_hm` (`space_group_hm`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `User` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `username` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `email` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `role` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uq_user_name` (`username`),
  UNIQUE KEY `uq_user_email` (`email`),
  CONSTRAINT `chk_user_role` CHECK ((`role` in (_utf8mb4'curator',_utf8mb4'researcher',_utf8mb4'viewer')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `cif_metadata` (
  `id` int NOT NULL AUTO_INCREMENT,
  `audit_creation_date` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `audit_creation_method` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `chemical_formula_structural` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `chemical_formula_sum` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `chemical_name_mineral` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `chemical_compound_source` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `chemical_name_structure_type` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `database_code_PCD` int DEFAULT NULL,
  `chemical_melting_point` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `image_data` longtext COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cif_pcd` (`database_code_PCD`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `schema_migrations` (
  `version` int NOT NULL,
  `name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `checksum` char(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `applied_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Audit_Snapshot` (
  `snapshot_id` int NOT NULL AUTO_INCREMENT,
  `table_name` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `record_id` int NOT NULL,
  `action` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `before_state` json DEFAULT NULL,
  `after_state` json DEFAULT NULL,
  `changed_by` int DEFAULT NULL,
  `changed_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`snapshot_id`),
  KEY `idx_audit_target` (`table_name`,`record_id`),
  KEY `fk_audit_user` (`changed_by`),
  CONSTRAINT `fk_audit_user` FOREIGN KEY (`changed_by`) REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `chk_audit_action` CHECK ((`action` in (_utf8mb4'create',_utf8mb4'update',_utf8mb4'delete',_utf8mb4'review'))),
  CONSTRAINT `chk_audit_after_json` CHECK (json_valid(`after_state`)),
  CONSTRAINT `chk_audit_before_json` CHECK (json_valid(`before_state`))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Composition_Element` (
  `composition_id` int NOT NULL,
  `element_symbol` varchar(8) COLLATE utf8mb4_unicode_ci NOT NULL,
  `atomic_count` int NOT NULL,
  PRIMARY KEY (`composition_id`,`element_symbol`),
  CONSTRAINT `fk_ce_comp` FOREIGN KEY (`composition_id`) REFERENCES `Composition` (`composition_id`) ON DELETE CASCADE,
  CONSTRAINT `chk_ce_count` CHECK ((`atomic_count` > 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Contact_Message` (
  `message_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `email` varchar(254) COLLATE utf8mb4_unicode_ci NOT NULL,
  `subject` varchar(150) COLLATE utf8mb4_unicode_ci NOT NULL,
  `body` varchar(5000) COLLATE utf8mb4_unicode_ci NOT NULL,
  `user_id` int DEFAULT NULL,
  `status` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'new',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `handled_by` int DEFAULT NULL,
  `handled_at` datetime DEFAULT NULL,
  PRIMARY KEY (`message_id`),
  KEY `idx_contact_status_created` (`status`,`created_at`),
  KEY `idx_contact_email_created` (`email`,`created_at`),
  KEY `idx_contact_user` (`user_id`),
  KEY `idx_contact_handled_by` (`handled_by`),
  CONSTRAINT `fk_contact_handled_by` FOREIGN KEY (`handled_by`) REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `fk_contact_user` FOREIGN KEY (`user_id`) REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `chk_contact_body` CHECK (((char_length(trim(`body`)) > 0) and (char_length(`body`) = char_length(trim(`body`))))),
  CONSTRAINT `chk_contact_email` CHECK (regexp_like(`email`,_utf8mb4'^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$')),
  CONSTRAINT `chk_contact_handled` CHECK ((((`status` = _utf8mb4'new') and (`handled_at` is null)) or ((`status` = _utf8mb4'handled') and (`handled_at` is not null)))),
  CONSTRAINT `chk_contact_name` CHECK (((char_length(trim(`name`)) > 0) and (char_length(`name`) = char_length(trim(`name`))))),
  CONSTRAINT `chk_contact_status` CHECK ((`status` in (_utf8mb4'new',_utf8mb4'handled'))),
  CONSTRAINT `chk_contact_subject` CHECK (((char_length(trim(`subject`)) > 0) and (char_length(`subject`) = char_length(trim(`subject`)))))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Publication_Authors` (
  `publication_id` int NOT NULL,
  `author_name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`publication_id`,`author_name`),
  CONSTRAINT `fk_pa_pub` FOREIGN KEY (`publication_id`) REFERENCES `Publication` (`publication_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Session` (
  `session_id` int NOT NULL AUTO_INCREMENT,
  `token_hash` char(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `user_id` int NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `expires_at` datetime NOT NULL,
  `revoked_at` datetime DEFAULT NULL,
  PRIMARY KEY (`session_id`),
  UNIQUE KEY `uq_session_token` (`token_hash`),
  KEY `idx_session_user` (`user_id`),
  KEY `idx_session_expiry` (`expires_at`),
  CONSTRAINT `fk_session_user` FOREIGN KEY (`user_id`) REFERENCES `User` (`user_id`) ON DELETE CASCADE,
  CONSTRAINT `chk_session_expiry` CHECK ((`expires_at` > `created_at`))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Structure` (
  `structure_id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `canonical_formula` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_database` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_code` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `space_group_it_number` int DEFAULT NULL,
  `prototype` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `pearson_symbol` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `a` double DEFAULT NULL,
  `b` double DEFAULT NULL,
  `c` double DEFAULT NULL,
  `alpha` double DEFAULT NULL,
  `beta` double DEFAULT NULL,
  `gamma` double DEFAULT NULL,
  `Z` int DEFAULT NULL,
  `cif_path` varchar(512) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `composition_id` int DEFAULT NULL,
  PRIMARY KEY (`structure_id`),
  UNIQUE KEY `uq_struct_cif` (`cif_id`),
  UNIQUE KEY `uq_struct_src` (`source_database`,`source_code`),
  KEY `idx_struct_sg` (`space_group_it_number`),
  KEY `fk_structure_composition` (`composition_id`),
  CONSTRAINT `fk_struct_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_struct_sg` FOREIGN KEY (`space_group_it_number`) REFERENCES `Space_Groups` (`space_group_it_number`) ON DELETE SET NULL,
  CONSTRAINT `fk_structure_composition` FOREIGN KEY (`composition_id`) REFERENCES `Composition` (`composition_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `atom_site_data` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `atom_site_label` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `atom_site_type_symbol` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `atom_site_Wyckoff_symbol` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `atom_site_symmetry_multiplicity` int DEFAULT NULL,
  `atom_site_fract_x` double DEFAULT NULL,
  `atom_site_fract_y` double DEFAULT NULL,
  `atom_site_fract_z` double DEFAULT NULL,
  `atom_site_occupancy` double DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_atom_cif` (`cif_id`),
  CONSTRAINT `fk_atom_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `author_data` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `author_name` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `author_address` text COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`id`),
  KEY `idx_author_cif` (`cif_id`),
  CONSTRAINT `fk_author_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `cell_parameters` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `cell_length_a` double DEFAULT NULL,
  `cell_length_b` double DEFAULT NULL,
  `cell_length_c` double DEFAULT NULL,
  `cell_angle_alpha` double DEFAULT NULL,
  `cell_angle_beta` double DEFAULT NULL,
  `cell_angle_gamma` double DEFAULT NULL,
  `cell_formula_units_Z` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_cell_cif` (`cif_id`),
  CONSTRAINT `fk_cell_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `experimental_details` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `exptl_crystal_colour` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `exptl_crystal_density_meas` double DEFAULT NULL,
  `cell_measurement_temperature` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `cell_measurement_radiation` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `cell_measurement_reflns_used` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `diffrn_ambient_temperature` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `diffrn_measurement_device` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `diffrn_measurement_device_type` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `diffrn_radiation_type` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `diffrn_reflns_number` int DEFAULT NULL,
  `exptl_absorpt_coefficient_mu` double DEFAULT NULL,
  `exptl_absorpt_correction_type` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_expt_cif` (`cif_id`),
  CONSTRAINT `fk_expt_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `point_group_symmetry` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `point_group` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_pg_cif` (`cif_id`),
  CONSTRAINT `fk_pg_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `publication_data` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `publ_section_title` text COLLATE utf8mb4_unicode_ci,
  `journal_coden_ASTM` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `journal_year` varchar(16) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `journal_volume` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `journal_page_first` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `journal_page_last` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `journal_language` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_publ_cif` (`cif_id`),
  CONSTRAINT `fk_publ_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `refinement_details` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `computing_structure_solution` text COLLATE utf8mb4_unicode_ci,
  `refine_ls_number_parameters` int DEFAULT NULL,
  `refine_ls_number_reflns` int DEFAULT NULL,
  `refine_ls_R_factor_all` double DEFAULT NULL,
  `refine_ls_wR_factor_all` double DEFAULT NULL,
  `computing_structure_refinement` text COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_ref_cif` (`cif_id`),
  CONSTRAINT `fk_ref_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `symmetry_data` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `space_group_it_number` int NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_sym_cif` (`cif_id`),
  KEY `idx_sym_sg` (`space_group_it_number`),
  CONSTRAINT `fk_sym_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_sym_sg` FOREIGN KEY (`space_group_it_number`) REFERENCES `Space_Groups` (`space_group_it_number`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `symmetry_data_combined` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `U_value` double NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_sdc_cif_u` (`cif_id`,`U_value`),
  CONSTRAINT `fk_sdc_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `symmetry_positions` (
  `id` int NOT NULL AUTO_INCREMENT,
  `cif_id` int NOT NULL,
  `symmetry_equiv_pos_site_id` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `symmetry_equiv_pos_as_xyz` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_spos_cif` (`cif_id`),
  CONSTRAINT `fk_spos_cif` FOREIGN KEY (`cif_id`) REFERENCES `cif_metadata` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Measurement` (
  `measurement_id` int NOT NULL AUTO_INCREMENT,
  `structure_id` int NOT NULL,
  `publication_id` int NOT NULL,
  `submitted_by` int NOT NULL,
  `grade` varchar(16) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `review_status` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'pending',
  `reviewed_by` int DEFAULT NULL,
  `reviewed_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `match_index_4648` int DEFAULT NULL,
  `raw_properties` json NOT NULL,
  `normalized_properties` json DEFAULT NULL,
  `not_usable_reason_code` varchar(8) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `source_index` int DEFAULT NULL,
  `synthetic` tinyint(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`measurement_id`),
  UNIQUE KEY `uq_meas_match` (`match_index_4648`),
  UNIQUE KEY `uq_meas_source` (`submitted_by`,`source_index`),
  KEY `idx_meas_struct` (`structure_id`),
  KEY `idx_meas_pub` (`publication_id`),
  KEY `idx_meas_owner` (`submitted_by`),
  KEY `fk_meas_reviewer` (`reviewed_by`),
  KEY `fk_meas_reason` (`not_usable_reason_code`),
  CONSTRAINT `fk_meas_owner` FOREIGN KEY (`submitted_by`) REFERENCES `User` (`user_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_meas_pub` FOREIGN KEY (`publication_id`) REFERENCES `Publication` (`publication_id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_meas_reason` FOREIGN KEY (`not_usable_reason_code`) REFERENCES `Reason_Code` (`code`) ON DELETE RESTRICT,
  CONSTRAINT `fk_meas_reviewer` FOREIGN KEY (`reviewed_by`) REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `fk_meas_struct` FOREIGN KEY (`structure_id`) REFERENCES `Structure` (`structure_id`) ON DELETE RESTRICT,
  CONSTRAINT `chk_demo_only` CHECK ((`synthetic` = true)),
  CONSTRAINT `chk_grade_reason` CHECK ((((`grade` is not null) and (`grade` = _utf8mb4'Not usable') and (`not_usable_reason_code` is not null)) or (((`grade` is null) or (`grade` in (_utf8mb4'A',_utf8mb4'B',_utf8mb4'C'))) and (`not_usable_reason_code` is null)))),
  CONSTRAINT `chk_meas_grade` CHECK ((`grade` in (_utf8mb4'A',_utf8mb4'B',_utf8mb4'C',_utf8mb4'Not usable'))),
  CONSTRAINT `chk_meas_norm_json` CHECK (json_valid(`normalized_properties`)),
  CONSTRAINT `chk_meas_raw_json` CHECK (json_valid(`raw_properties`)),
  CONSTRAINT `chk_meas_review` CHECK ((`review_status` in (_utf8mb4'pending',_utf8mb4'approved',_utf8mb4'rejected'))),
  CONSTRAINT `chk_review_grade` CHECK (((`review_status` <> _utf8mb4'approved') or (`grade` is not null)))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Symmetry_Combined_A_terms` (
  `sdc_id` int NOT NULL,
  `term_label` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `value` double DEFAULT NULL,
  PRIMARY KEY (`sdc_id`,`term_label`),
  CONSTRAINT `fk_a_sdc` FOREIGN KEY (`sdc_id`) REFERENCES `symmetry_data_combined` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Symmetry_Combined_B_terms` (
  `sdc_id` int NOT NULL,
  `term_label` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `value` double DEFAULT NULL,
  PRIMARY KEY (`sdc_id`,`term_label`),
  CONSTRAINT `fk_b_sdc` FOREIGN KEY (`sdc_id`) REFERENCES `symmetry_data_combined` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `Normalized_Property` (
  `normalized_property_id` int NOT NULL AUTO_INCREMENT,
  `measurement_id` int NOT NULL,
  `property_name` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `value` double NOT NULL,
  `unit` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`normalized_property_id`),
  UNIQUE KEY `uq_norm_meas_name` (`measurement_id`,`property_name`),
  CONSTRAINT `fk_norm_meas` FOREIGN KEY (`measurement_id`) REFERENCES `Measurement` (`measurement_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
