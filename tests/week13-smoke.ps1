#Requires -Version 7.2
[CmdletBinding()]
param(
    [uri]$ApiUrl,
    [switch]$TestSecondKey,
    [string]$OutFile
)

$ErrorActionPreference = 'Stop'
if (-not $ApiUrl) {
    $ApiUrl = [uri](Read-Host 'CloudFormation Outputs의 ApiUrl')
}
if (-not $ApiUrl.IsAbsoluteUri -or $ApiUrl.Scheme -ne 'https' -or
    $ApiUrl.UserInfo -or $ApiUrl.Query -or $ApiUrl.Fragment) {
    throw 'CloudFormation에서 ApiUrl을 다시 복사하세요. https 주소만 사용합니다.'
}
$baseUrl = $ApiUrl.AbsoluteUri.TrimEnd('/')
$headers = @{ 'x-api-key' = (Read-Host 'API Gateway 테스트 키 값' -MaskInput) }
if ([string]::IsNullOrWhiteSpace($headers['x-api-key'])) {
    throw 'API Gateway의 테스트 키 값을 입력하세요.'
}

function Invoke-TestRequest {
    param(
        [string]$Method,
        [string]$Path,
        [hashtable]$RequestHeaders = @{},
        [string]$Body
    )
    $arguments = @{
        Uri = "$baseUrl$Path"
        Method = $Method
        Headers = $RequestHeaders
        TimeoutSec = 30
        MaximumRedirection = 0
        SkipHttpErrorCheck = $true
    }
    if ($Method -eq 'POST') {
        $arguments.ContentType = 'application/json; charset=utf-8'
        $arguments.Body = $Body
    }
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    $result = Invoke-WebRequest @arguments
    $timer.Stop()
    $json = $null
    try {
        $json = $result.Content | ConvertFrom-Json -ErrorAction Stop
    } catch {
        # JSON이 아닌 응답도 HTTP 상태와 함께 실패로 기록한다.
    }
    [pscustomobject]@{
        status = [int]$result.StatusCode
        client_latency_ms = $timer.ElapsedMilliseconds
        body = $json
    }
}

function New-TestResult {
    param([string]$Name, [int]$Expected, $Response, [bool]$Matches)
    [pscustomobject]@{
        test = $Name
        expected_http = $Expected
        actual_http = $Response.status
        passed = ($Response.status -eq $Expected -and $Matches)
        request_id = $Response.body.request_id
        client_latency_ms = $Response.client_latency_ms
        response = $Response.body
    }
}

$requestId = 'week13-' + [guid]::NewGuid().ToString('N')
$notice = @{
    request_id = $requestId
    input = @{
        today = '2026-11-23'
        text = '내일 오후 3시에 공학관 401호에서 팀 회의를 합니다. 문의 010-0000-0000'
    }
} | ConvertTo-Json -Depth 4 -Compress

$results = @(
    $first = Invoke-TestRequest -Method POST -Path '/extract' -RequestHeaders $headers -Body $notice
    $event = $first.body.prediction.events | Select-Object -First 1
    New-TestResult 'extract' 200 $first (
        $first.body.request_id -eq $requestId -and
        $first.body.model_version -like '*:apac.amazon.nova-lite-v1:0' -and
        $null -ne $first.body.latency_ms -and
        $event.date -eq '2026-11-24' -and $event.start -eq '15:00' -and
        ($event.place -replace '\s+', '') -like '*공학관401호*')

    if ($first.status -eq 200) {
        $lookup = Invoke-TestRequest -Method GET -Path "/requests/$requestId" -RequestHeaders $headers
        $firstEvents = ConvertTo-Json -InputObject $first.body.prediction.events -Depth 8 -Compress
        $lookupEvents = ConvertTo-Json -InputObject $lookup.body.prediction.events -Depth 8 -Compress
        New-TestResult 'same-key-lookup' 200 $lookup (
            $lookup.body.request_id -eq $requestId -and
            $lookup.body.status -eq 'SUCCEEDED' -and $lookupEvents -eq $firstEvents -and
            $lookup.body.model_version -eq $first.body.model_version)

        $replay = Invoke-TestRequest -Method POST -Path '/extract' -RequestHeaders $headers -Body $notice
        $replayEvents = ConvertTo-Json -InputObject $replay.body.prediction.events -Depth 8 -Compress
        New-TestResult 'same-id-replay' 200 $replay (
            $replay.body.request_id -eq $requestId -and
            $replayEvents -eq $firstEvents -and $replay.body.model_version -eq $first.body.model_version)

        if ($TestSecondKey) {
            $otherKey = Read-Host '같은 사용량 계획에 연결한 두 번째 테스트 키 값' -MaskInput
            if ([string]::IsNullOrWhiteSpace($otherKey) -or $otherKey -eq $headers['x-api-key']) {
                throw '첫 번째와 다른 테스트 키 값을 입력하세요.'
            }
            $other = Invoke-TestRequest -Method GET -Path "/requests/$requestId" -RequestHeaders @{
                'x-api-key' = $otherKey
            }
            New-TestResult 'different-key-lookup' 404 $other (
                $other.body.error.type -eq 'not_found' -and $null -eq $other.body.prediction)
        }
    }

    $empty = '{"input":{"today":"2026-11-23","text":""}}'
    $badInput = Invoke-TestRequest -Method POST -Path '/extract' -RequestHeaders $headers -Body $empty
    New-TestResult 'empty-notice' 400 $badInput (
        $badInput.body.error.type -eq 'invalid_input' -and [bool]$badInput.body.request_id)

    $noKey = Invoke-TestRequest -Method POST -Path '/extract' -Body $notice
    New-TestResult 'missing-key' 403 $noKey (
        [bool]$noKey.body.request_id -and [bool]$noKey.body.error.type)
)
$report = [ordered]@{
    recorded_at = [DateTimeOffset]::Now.ToString('o')
    request_id = $requestId
    results = $results
}
$results | Format-Table test, expected_http, actual_http, passed, request_id, client_latency_ms -AutoSize
if ($OutFile) {
    $report | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $OutFile -Encoding utf8
    Write-Host "Saved $OutFile"
}
if ($results.passed -contains $false) {
    throw '기대와 다른 응답이 있습니다. 위 결과와 CloudWatch의 요청 로그를 확인하세요.'
}
