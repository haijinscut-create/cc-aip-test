@echo off
REM API Crawler v2.0 启动脚本
REM 使用方法: run_crawler_v2.bat [config_file] [start] [end] [workers]

setlocal

set CONFIG_FILE=%1
set START_INDEX=%2
set END_INDEX=%3
set WORKERS=%4

if "%CONFIG_FILE%"=="" (
    set CONFIG_FILE=api_config.json
)

echo ========================================
echo API Crawler v2.0 - 多进程版本
echo ========================================
echo 配置文件: %CONFIG_FILE%
echo ========================================
echo.

if "%START_INDEX%"=="" (
    python api_crawler_v2.py --config %CONFIG_FILE%
) else if "%END_INDEX%"=="" (
    python api_crawler_v2.py --config %CONFIG_FILE% --start %START_INDEX%
) else if "%WORKERS%"=="" (
    python api_crawler_v2.py --config %CONFIG_FILE% --start %START_INDEX% --end %END_INDEX%
) else (
    python api_crawler_v2.py --config %CONFIG_FILE% --start %START_INDEX% --end %END_INDEX% --workers %WORKERS%
)

echo.
echo ========================================
echo 爬取完成！查看结果：
echo - results/crawled_results.json
echo - results/crawled.log
echo ========================================
pause
