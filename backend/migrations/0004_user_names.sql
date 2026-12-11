-- Separate first and last name for the profile page; `name` stays as "first last" for older code.
ALTER TABLE admin_users ADD COLUMN first_name VARCHAR(80) NOT NULL DEFAULT '', ADD COLUMN last_name VARCHAR(80) NOT NULL DEFAULT '';
UPDATE admin_users SET first_name = SUBSTRING_INDEX(TRIM(name), ' ', 1), last_name = TRIM(SUBSTRING(TRIM(name), LENGTH(SUBSTRING_INDEX(TRIM(name), ' ', 1)) + 1)) WHERE name <> '';
