-- ==============================================================================
-- Stage 文件查看器：数据库、Stage 与授权初始化
-- 在 Snowsight 工作表中执行本文件；文件上传（PUT）需在 SnowSQL / Snowflake CLI 中执行
-- ==============================================================================

-- 1. 数据库与 Schema
CREATE DATABASE IF NOT EXISTS DOC_VIEWER_DB;
CREATE SCHEMA IF NOT EXISTS DOC_VIEWER_DB.DOCS;

-- 2. 内部 Stage（开启目录表，便于后续用 DIRECTORY() 做元数据检索）
CREATE STAGE IF NOT EXISTS DOC_VIEWER_DB.DOCS.DOC_STAGE
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
  COMMENT = 'Streamlit Stage 文件查看器的源文件存储';

-- 3. 上传文件（以下命令只能在 SnowSQL / Snowflake CLI 执行，工作表不支持 PUT）
--    重要：二进制文件必须 AUTO_COMPRESS=FALSE，否则读取到的是 gzip 字节流
-- PUT file://C:\data\*.pdf   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.xlsx  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.csv   @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\*.html  @DOC_VIEWER_DB.DOCS.DOC_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
-- PUT file://C:\data\finance\* @DOC_VIEWER_DB.DOCS.DOC_STAGE/finance AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- 4. 启用目录表时，上传后执行刷新
ALTER STAGE DOC_VIEWER_DB.DOCS.DOC_STAGE REFRESH;

-- 5. 应用运行角色授权（把 <APP_ROLE> 替换为实际角色，如 ACCOUNTADMIN 或业务角色）
-- GRANT USAGE ON DATABASE DOC_VIEWER_DB TO ROLE <APP_ROLE>;
-- GRANT USAGE ON SCHEMA DOC_VIEWER_DB.DOCS TO ROLE <APP_ROLE>;
-- GRANT READ ON STAGE DOC_VIEWER_DB.DOCS.DOC_STAGE TO ROLE <APP_ROLE>;

-- 6. 快速确认文件是否已进入 Stage
LIST @DOC_VIEWER_DB.DOCS.DOC_STAGE;
