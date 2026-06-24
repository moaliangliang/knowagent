@echo off
chcp 65001 >nul
title 关闭 Windchill OData CSRF 校验
color 0C

echo ════════════════════════════════════════════════════
echo   关闭 Windchill OData CSRF 校验
echo ════════════════════════════════════════════════════
echo.
echo 警告: 此操作将在内网环境中允许无需 CSRF Token
echo 即可通过 REST API 创建/修改数据。
echo.
echo 这通常只在内部网络环境使用。
echo.
choice /M "确认关闭 CSRF 校验"
if errorlevel 2 exit /b

echo.
echo 步骤1: 创建或修改 windchill\site.xconf...
set XCONF=D:\ptc\Windchill_12.1\Windchill\site.xconf

echo   - 添加 Property: wt.odata.csrf.disable=true
echo   - 在 Windchill 的 site.xconf 中添加配置行
echo.
echo ^<Property name="wt.odata.csrf.disable" override="true" targetFile="codebase/wt.properties"^>true^</Property^> >> %XCONF%
echo 已添加到 site.xconf

echo.
echo 步骤2: 应用配置更改...
cd /d D:\ptc\Windchill_12.1\Windchill\bin
xconfmanager -sync

echo.
echo 步骤3: 重启 Apache...
cd /d D:\ptc\Windchill_12.1\HTTPServer\bin
httpd.exe -k restart

echo.
echo ════════════════════════════════════════════════════
echo   配置已更改! 等待 Apache 重启后测试
echo ════════════════════════════════════════════════════
pause
