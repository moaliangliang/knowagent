@echo off
chcp 65001 > nul
title Windchill OData 接口测试工具
color 0A

echo ============================================
echo   Windchill OData REST API 测试工具
echo ============================================
echo.

set BASE_URL=http://localhost:7380/Windchill/servlet/odata/ProdMgmt

REM === 配置凭据 ===
set WC_USER=wcadmin
set WC_PASS=wcadmin

echo [1/4] 测试查询物料 (GET)...
echo.
echo curl -s -u %WC_USER%:%WC_PASS% "%BASE_URL%/Parts?$top=3"
echo.

REM 用 PowerShell 执行
powershell -Command "& {
    $pair = '%WC_USER%:%WC_PASS%'
    $bytes = [System.Text.Encoding]::ASCII.GetBytes($pair)
    $base64 = [System.Convert]::ToBase64String($bytes)
    $headers = @{
        'Authorization' = 'Basic ' + $base64
        'Accept' = 'application/json'
    }

    try {
        $result = Invoke-RestMethod -Uri '%BASE_URL%/Parts?$top=3' -Headers $headers -Method Get
        Write-Host '查询成功!' -ForegroundColor Green
        foreach ($part in $result.value) {
            Write-Host ('  [%s] %s - %s' -f $part.Number, $part.Name, $part.Version)
        }
        Write-Host ''

        REM 保存 session cookies（从响应中获取）
        $response = Invoke-WebRequest -Uri '%BASE_URL%/Parts?$top=1' -Headers $headers -SessionVariable sv
        $cookies = $sv.Cookies.GetCookies('http://localhost:7380')
        Write-Host ('获取到 %d 个 cookie' -f $cookies.Count)
        foreach ($c in $cookies) { Write-Host ('  Cookie: %s=%s' -f $c.Name, $c.Value) }
        Write-Host ''

        REM === 第二步：创建物料 ===
        Write-Host '[2/4] 测试创建物料 (POST)...' -ForegroundColor Cyan
        Write-Host ''

        $body = @{
            Number='API-TEST-' + (Get-Date -Format 'yyyyMMddHHmmss')
            Name='通过API创建的测试物料'
            DefaultUnit=@{Value='ea'}
        } | ConvertTo-Json

        Write-Host ('请求体: %s' -f $body)
        Write-Host ''

        try {
            $createResult = Invoke-RestMethod -Uri '%BASE_URL%/Parts' -Headers $headers -Method Post -Body $body -ContentType 'application/json' -WebSession $sv
            Write-Host '创建成功!' -ForegroundColor Green
            $createResult | ConvertTo-Json -Depth 10
        } catch {
            Write-Host ('创建失败: %s' -f $_.Exception.Message) -ForegroundColor Red
            Write-Host ''
            Write-Host '尝试方法2：添加 CSRF Headers...' -ForegroundColor Yellow

            $headers2 = @{
                'Authorization' = 'Basic ' + $base64
                'Accept' = 'application/json'
                'X-CSRF-TOKEN' = '%WC_USER%'
                'X-Requested-With' = 'XMLHttpRequest'
            }

            try {
                $createResult2 = Invoke-RestMethod -Uri '%BASE_URL%/Parts' -Headers $headers2 -Method Post -Body $body -ContentType 'application/json'
                Write-Host '方法2创建成功!' -ForegroundColor Green
                $createResult2 | ConvertTo-Json -Depth 10
            } catch {
                Write-Host ('方法2也失败: %s' -f $_.Exception.Message) -ForegroundColor Red
            }
        }

    } catch {
        Write-Host ('查询失败: %s' -f $_.Exception.Message) -ForegroundColor Red

        REM 尝试用 Negotiate 认证
        Write-Host ''
        Write-Host '尝试用 Windows 集成认证...' -ForegroundColor Yellow

        $secpass = ConvertTo-SecureString '%WC_PASS%' -AsPlainText -Force
        $cred = New-Object System.Management.Automation.PSCredential('%WC_USER%', $secpass)

        try {
            $gwResult = Invoke-RestMethod -Uri 'http://localhost:7380/Windchill/servlet/odata' -Credential $cred -Method Get
            Write-Host 'Windows 认证成功!' -ForegroundColor Green
            $gwResult | ConvertTo-Json -Depth 5
        } catch {
            Write-Host ('Windows 认证也失败: %s' -f $_.Exception.Message) -ForegroundColor Red
        }
    }

    Read-Host '`n按回车键退出...'
}"
