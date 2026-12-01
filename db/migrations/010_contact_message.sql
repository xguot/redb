-- Add the contact form inbox (#22): messages anyone can send and curators answer.
-- user_id is set only when the sender was signed in, and handled_by is the curator
-- who closed the message. Both keep the message if that account is deleted.
--
-- MySQL refuses a CHECK on a column used by an ON DELETE SET NULL foreign key,
-- so no CHECK below mentions user_id or handled_by. The application sets them
-- from the session, never from the request body.

CREATE TABLE `Contact_Message` (
  `message_id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `email` VARCHAR(254) NOT NULL,
  `subject` VARCHAR(150) NOT NULL,
  `body` VARCHAR(5000) NOT NULL,
  `user_id` INT DEFAULT NULL,
  `status` VARCHAR(16) NOT NULL DEFAULT 'new',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `handled_by` INT DEFAULT NULL,
  `handled_at` DATETIME DEFAULT NULL,
  PRIMARY KEY (`message_id`),
  KEY `idx_contact_status_created` (`status`, `created_at`),
  KEY `idx_contact_email_created` (`email`, `created_at`),
  KEY `idx_contact_user` (`user_id`),
  KEY `idx_contact_handled_by` (`handled_by`),
  CONSTRAINT `fk_contact_user` FOREIGN KEY (`user_id`)
    REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `fk_contact_handled_by` FOREIGN KEY (`handled_by`)
    REFERENCES `User` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `chk_contact_status` CHECK (`status` IN ('new', 'handled')),
  CONSTRAINT `chk_contact_name` CHECK
    (CHAR_LENGTH(TRIM(`name`)) > 0 AND CHAR_LENGTH(`name`) = CHAR_LENGTH(TRIM(`name`))),
  CONSTRAINT `chk_contact_subject` CHECK
    (CHAR_LENGTH(TRIM(`subject`)) > 0 AND CHAR_LENGTH(`subject`) = CHAR_LENGTH(TRIM(`subject`))),
  CONSTRAINT `chk_contact_body` CHECK
    (CHAR_LENGTH(TRIM(`body`)) > 0 AND CHAR_LENGTH(`body`) = CHAR_LENGTH(TRIM(`body`))),
  CONSTRAINT `chk_contact_email` CHECK
    (`email` REGEXP '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'),
  CONSTRAINT `chk_contact_handled` CHECK (
    (`status` = 'new' AND `handled_at` IS NULL)
    OR (`status` = 'handled' AND `handled_at` IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
