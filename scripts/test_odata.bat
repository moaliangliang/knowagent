@echo off
chcp 65001 >nul
title Windchill OData 测试工具
color 0A

set WC_USER=wcadmin
set WC_PASS=wcadmin
set BASE=http://localhost:7380/Windchill/servlet/odata/ProdMgmt
set COOKIE=%TEMP%\wc_cookies.txt

echo ════════════════════════════════════════
echo   Windchill OData API 测试
echo ════════════════════════════════════════
echo.

REM 步骤1: 查询物料
echo [1/4] 查询物料 (GET)...
curl -s -u %WC_USER%:%WC_PASS% "%BASE%/Parts?$top=3"
echo.
echo ────────────────────────────────────────

REM 步骤2: 访问 WindchillGW 建立 Session
echo [2/4] 建立 Session...
curl -s -c %COOKIE% -u %WC_USER%:%WC_PASS% -L "http://localhost:7380/Windchill/servlet/WindchillGW" >nul
echo Session 已建立 (Cookie 已保存)

REM 步骤3: 用 Session Cookie 创建物料
echo [3/4] 创建物料 (POST)...
set BODY={"Number":"API-TEST-%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%","Name":"测试物料","DefaultUnit":{"Value":"ea"}}
set BODY=%BODY: =0%

curl -s -X POST -u %WC_USER%:%WC_PASS% -b %COOKIE% ^
  -H "Content-Type: application/json" ^
  -H "Accept: application/json" ^
  -d %BODY% ^
  "%BASE%/Parts"
echo.
echo ────────────────────────────────────────

REM 步骤4: 验证创建的物料
echo [4/4] 验证新物料...
curl -s -u %WC_USER%:%WC_PASS% "%BASE%/Parts?$filter=startswith(Number,'API-TEST')&$top=5"
echo.

echo.
echo ════════════════════════════════════════
echo   测试完成! 如创建失败，可以尝试
echo   执行下方 PowerShell 脚本
echo ════════════════════════════════════════
pause
