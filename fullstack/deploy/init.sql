-- MySQL 初始化：建库与基础配置
-- 表结构由 SQLAlchemy 的 Base.metadata.create_all 自动创建（兼容 MySQL / SQLite）
CREATE DATABASE IF NOT EXISTS elderbuddy
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE elderbuddy;
