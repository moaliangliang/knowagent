# Windchill OData API 测试脚本
# 用法: 在 VNC PowerShell 中运行: .\Test-WindchillOData.ps1

$wcUser = "wcadmin"
$wcPass = "wcadmin"
$baseUrl = "http://localhost:7380/Windchill/servlet/odata/ProdMgmt"
$cookieFile = "$env:TEMP\wc_session.txt"

Write-Host "════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "  Windchill OData API 测试" -ForegroundColor Cyan
Write-Host "════════════════════════════════════════" -ForegroundColor Cyan

# 构建 Basic Auth Header
$pair = "$($wcUser):$($wcPass)"
$bytes = [System.Text.Encoding]::ASCII.GetBytes($pair)
$base64 = [System.Convert]::ToBase64String($bytes)
$authHeader = "Basic $base64"

$headers = @{
    "Authorization" = $authHeader
    "Accept" = "application/json"
}

try {
    # ===== 第一步：查询物料 =====
    Write-Host "`n[1/5] 查询物料 (GET)..." -ForegroundColor Yellow
    $result = Invoke-RestMethod -Uri "$baseUrl/Parts`?`$top=3" -Headers $headers -Method Get
    Write-Host "成功获取 $($result.value.Count) 个物料:" -ForegroundColor Green
    foreach ($part in $result.value) {
        Write-Host "  → $($part.Number) - $($part.Name) (v$($part.Version))"
    }

    # ===== 第二步：通过 WindchillGW 建立 Session =====
    Write-Host "`n[2/5] 建立 Web Session..." -ForegroundColor Yellow
    $gwUrl = "http://localhost:7380/Windchill/servlet/WindchillGW"
    $session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
    $null = Invoke-WebRequest -Uri $gwUrl -Headers $headers -SessionVariable sessionVar -UseBasicParsing
    Write-Host "Session 已建立" -ForegroundColor Green

    # ===== 第三步：用 Session 创建物料（尝试多次） =====
    Write-Host "`n[3/5] 创建物料 (POST)..." -ForegroundColor Yellow
    $timestamp = Get-Date -Format "yyyyMMddHHmmss"
    $body = @{
        Number = "API-TEST-$timestamp"
        Name = "通过API创建的测试物料"
        DefaultUnit = @{ Value = "ea" }
    } | ConvertTo-Json -Depth 10

    Write-Host "请求数据: $body" -ForegroundColor Gray

    try {
        $createResult = Invoke-RestMethod -Uri "$baseUrl/Parts" -Method Post `
            -Headers $headers -Body $body -ContentType "application/json" `
            -WebSession $sessionVar
        Write-Host "✅ 创建成功!" -ForegroundColor Green
        $createResult | ConvertTo-Json -Depth 10
    }
    catch {
        Write-Host "❌ 创建失败: $($_.Exception.Message)" -ForegroundColor Red

        # 如果是 INVALID_NONCE，尝试不同的 Header 组合
        if ($_.Exception.Message -match "INVALID_NONCE") {
            Write-Host "尝试方法 B: 添加 CSRF Headers..." -ForegroundColor Yellow

            $headers2 = $headers.Clone()
            $headers2["X-CSRF-TOKEN"] = $wcUser
            $headers2["X-Requested-With"] = "XMLHttpRequest"

            try {
                $createResult2 = Invoke-RestMethod -Uri "$baseUrl/Parts" -Method Post `
                    -Headers $headers2 -Body $body -ContentType "application/json"
                Write-Host "✅ 方法B创建成功!" -ForegroundColor Green
                $createResult2 | ConvertTo-Json -Depth 10
            }
            catch {
                Write-Host "❌ 方法B失败: $($_.Exception.Message)" -ForegroundColor Red

                # 方法C: 先执行一次 POST（获取 JSESSIONID），再重试
                Write-Host "尝试方法 C: 两次请求（先获取 Session Cookie）..." -ForegroundColor Yellow

                $headers3 = $headers.Clone()
                $headers3["X-Requested-With"] = "XMLHttpRequest"

                # 第一次请求：忽略错误，获取 cookie
                try {
                    $null = Invoke-WebRequest -Uri "$baseUrl/Parts" -Method Post `
                        -Headers $headers3 -Body $body -ContentType "application/json" `
                        -SessionVariable session2
                } catch {
                    # 错误正常，但可能已获取 Session
                }

                # 如果 session2 有 cookies，用它们重试
                try {
                    $createResult3 = Invoke-RestMethod -Uri "$baseUrl/Parts" -Method Post `
                        -Headers $headers3 -Body $body -ContentType "application/json" `
                        -WebSession $session2
                    Write-Host "✅ 方法C创建成功!" -ForegroundColor Green
                    $createResult3 | ConvertTo-Json -Depth 10
                }
                catch {
                    Write-Host "❌ 方法C失败: $($_.Exception.Message)" -ForegroundColor Red
                }
            }
        }
    }

    # ===== 第四步：查询刚创建的物料 =====
    Write-Host "`n[4/5] 验证新物料..." -ForegroundColor Yellow
    $verify = Invoke-RestMethod -Uri "$baseUrl/Parts`?`$filter=startswith(Number,'API-TEST')&`$top=5" -Headers $headers -Method Get
    Write-Host "找到 $($verify.value.Count) 个测试物料" -ForegroundColor Green
    foreach ($part in $verify.value) {
        Write-Host "  → $($part.Number) - $($part.Name) [状态: $($part.State.Display)]"
    }
}
catch {
    Write-Host "`n❌ 步骤失败: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "详细信息: $($_.ErrorDetails)" -ForegroundColor DarkRed
}

Write-Host "`n════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "  测试完成" -ForegroundColor Cyan
Write-Host "════════════════════════════════════════" -ForegroundColor Cyan

Read-Host "`n按回车键退出..."
