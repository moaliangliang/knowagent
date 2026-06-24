# Windchill OData API Test
$u="wcadmin"
$p="wcadmin"
$base="http://localhost:7380/Windchill/servlet/odata/ProdMgmt"

# Basic Auth header
$b=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${u}:${p}"))
$h=@{Authorization="Basic $b";Accept="application/json"}

Write-Host "===== Step 1: Query Parts =====" -ForegroundColor Cyan
$r=Invoke-RestMethod -Uri "$base/Parts`?`$top=5" -Headers $h -Method Get
Write-Host "Found $($r.value.Count) parts:" -ForegroundColor Green
$r.value|%{Write-Host "  $_($_.Number) - $($_.Name)"}

Write-Host "`n===== Step 2: Create Part =====" -ForegroundColor Cyan
$ts=Get-Date -Format "yyyyMMddHHmmss"
$body=@{Number="API-TEST-$ts";Name="TEST_CREATE";DefaultUnit=@{Value="ea"}}|ConvertTo-Json

Write-Host "Payload: $body" -ForegroundColor Gray

# Method A - Basic Auth POST
Write-Host "`n[Method A] Basic Auth POST..." -ForegroundColor Yellow
try {
  $r1=Invoke-RestMethod -Uri "$base/Parts" -Method Post -Headers $h -Body $body -ContentType "application/json"
  Write-Host "RESULT: $($r1|ConvertTo-Json)" -ForegroundColor Green
  Write-Host "SUCCESS Method A" -ForegroundColor Green
} catch {
  Write-Host "FAIL A: $($_.Exception.Message)" -ForegroundColor Red
}

# Method B - CSRF headers
Write-Host "`n[Method B] X-CSRF-TOKEN..." -ForegroundColor Yellow
$h2=$h.Clone()
$h2["X-CSRF-TOKEN"]="wcadmin"
$h2["X-Requested-With"]="XMLHttpRequest"
try {
  $r2=Invoke-RestMethod -Uri "$base/Parts" -Method Post -Headers $h2 -Body $body -ContentType "application/json"
  Write-Host "RESULT: $($r2|ConvertTo-Json)" -ForegroundColor Green
  Write-Host "SUCCESS Method B" -ForegroundColor Green
} catch {
  Write-Host "FAIL B: $($_.Exception.Message)" -ForegroundColor Red
}

# Method C - Two-step with WebSession
Write-Host "`n[Method C] Two-step POST..." -ForegroundColor Yellow
try {
  $null=Invoke-WebRequest -Uri "$base/Parts" -Method Post -Headers $h -Body $body -ContentType "application/json" -SessionVariable sv -UseBasicParsing -ErrorAction SilentlyContinue
  $r3=Invoke-RestMethod -Uri "$base/Parts" -Method Post -Headers $h -Body $body -ContentType "application/json" -WebSession $sv
  Write-Host "RESULT: $($r3|ConvertTo-Json)" -ForegroundColor Green
  Write-Host "SUCCESS Method C" -ForegroundColor Green
} catch {
  Write-Host "FAIL C: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "`n===== Step 3: Verify New Part =====" -ForegroundColor Cyan
$v=Invoke-RestMethod -Uri "$base/Parts`?`$filter=startswith(Number,'API-TEST')" -Headers $h -Method Get
Write-Host "Found $($v.value.Count) test parts" -ForegroundColor Green
$v.value|%{Write-Host "  $($_.Number) - $($_.Name) [$($_.State.Display)]"}

Read-Host "`nPress Enter to exit"
