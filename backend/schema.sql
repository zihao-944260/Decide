-- Decide MySQL schema (MySQL 5.7+; MySQL 8.0 recommended).
-- All timestamps are epoch milliseconds, matching the TypeScript cloud functions.
-- Execute with: mysql -u USER -p DATABASE < schema.sql

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `users` (
  `id` VARCHAR(191) NOT NULL,
  `open_id` VARCHAR(191) NOT NULL,
  `nick_name` VARCHAR(30) NOT NULL DEFAULT '',
  `avatar_url` VARCHAR(512) NOT NULL DEFAULT '',
  `status` TINYINT NOT NULL DEFAULT 0,
  `stats` JSON NOT NULL,
  `created_at` BIGINT NOT NULL,
  `updated_at` BIGINT NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_open_id` (`open_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `plans` (
  `id` VARCHAR(128) NOT NULL,
  `open_id` VARCHAR(191) NOT NULL,
  `title` VARCHAR(40) NOT NULL,
  `summary` VARCHAR(60) NOT NULL DEFAULT '',
  `blocks` JSON NOT NULL,
  `images` JSON NOT NULL,
  -- 契约收紧：deadline 语义为 epoch-ms 整数（0=不限），与 created_at/updated_at 统一为 BIGINT
  `deadline` BIGINT NOT NULL DEFAULT 0,
  `options_enabled` BOOLEAN NOT NULL DEFAULT FALSE,
  `options` JSON NOT NULL,
  `option_count` INT NOT NULL DEFAULT 0,
  `vote_agree` INT NOT NULL DEFAULT 0,
  `vote_disagree` INT NOT NULL DEFAULT 0,
  `comment_count` INT NOT NULL DEFAULT 0,
  `status` TINYINT NOT NULL DEFAULT 1,
  `created_at` BIGINT NOT NULL,
  `updated_at` BIGINT NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_plans_public_page` (`status`, `created_at`, `id`),
  KEY `idx_plans_author_page` (`open_id`, `status`, `created_at`, `id`),
  KEY `idx_plans_expire` (`status`, `deadline`, `id`),
  KEY `idx_plans_reconcile` (`status`, `id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `votes` (
  `id` VARCHAR(384) NOT NULL,
  `plan_id` VARCHAR(128) NOT NULL,
  `open_id` VARCHAR(191) NOT NULL,
  `type` TINYINT NOT NULL,
  `option_id` VARCHAR(64) NULL,
  `created_at` BIGINT NOT NULL,
  `updated_at` BIGINT NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_votes_plan_open` (`plan_id`, `open_id`),
  KEY `idx_votes_user_page` (`open_id`, `created_at`, `id`),
  KEY `idx_votes_plan_type` (`plan_id`, `type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `comments` (
  `id` VARCHAR(128) NOT NULL,
  `plan_id` VARCHAR(128) NOT NULL,
  `open_id` VARCHAR(191) NOT NULL,
  `content` TEXT NOT NULL,
  `seq` BIGINT NOT NULL,
  `status` TINYINT NOT NULL DEFAULT 0,
  `created_at` BIGINT NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_comments_plan_status_page` (`plan_id`, `status`, `seq`, `id`),
  KEY `idx_comments_plan_page` (`plan_id`, `seq`, `id`),
  KEY `idx_comments_plan_count` (`plan_id`, `status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `participations` (
  `id` VARCHAR(384) NOT NULL,
  `open_id` VARCHAR(191) NOT NULL,
  `plan_id` VARCHAR(128) NOT NULL,
  `last_action_at` BIGINT NOT NULL,
  `types` JSON NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_participations_open_plan` (`open_id`, `plan_id`),
  KEY `idx_participations_user_page` (`open_id`, `last_action_at`, `id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `counters` (
  `id` VARCHAR(191) NOT NULL,
  `value` BIGINT NOT NULL DEFAULT 0,
  `marker` VARCHAR(191) NOT NULL DEFAULT '',
  `updated_at` BIGINT NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `option_votes` (
  `plan_id` VARCHAR(128) NOT NULL,
  `option_id` VARCHAR(64) NOT NULL,
  `count` INT NOT NULL DEFAULT 0,
  PRIMARY KEY (`plan_id`, `option_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
