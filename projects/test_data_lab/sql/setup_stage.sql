-- ==============================================================================
-- Test Data Lab：Stage 初始化与上传示例
-- 在 Snowsight 工作表中执行 DDL；PUT 需在 SnowSQL / Snowflake CLI 中执行
-- ==============================================================================

-- 1. Database / Schema / Stage
CREATE DATABASE IF NOT EXISTS TEST_DATA_DB;
CREATE SCHEMA IF NOT EXISTS TEST_DATA_DB.TEST_DATA;

CREATE STAGE IF NOT EXISTS TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
  COMMENT = 'Test Data Lab 的 CSV / Excel / PDF / HTML 源文件';

-- 2. 上传四个主文件（二进制必须 AUTO_COMPRESS=FALSE）
--    将下面的本地路径替换为你的实际路径
PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.csv
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.xlsx
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.pdf
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.htm
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- 3. 上传 HTML 依赖的图片、CSS 和子页，必须保留 test_data.files/ 子目录
PUT file://C:/Users/FX/Projects/SnowflakeBlog/projects/test_data_lab/data/test_data.files/*
  @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE/test_data.files AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- 4. 刷新目录表并确认
ALTER STAGE TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE REFRESH;
LIST @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE;
LIST @TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE/test_data.files;

-- 5. 应用运行角色授权（<APP_ROLE> 替换为实际角色）
-- GRANT USAGE ON DATABASE TEST_DATA_DB TO ROLE <APP_ROLE>;
-- GRANT USAGE ON SCHEMA TEST_DATA_DB.TEST_DATA TO ROLE <APP_ROLE>;
-- GRANT READ ON STAGE TEST_DATA_DB.TEST_DATA.TEST_DATA_STAGE TO ROLE <APP_ROLE>;
