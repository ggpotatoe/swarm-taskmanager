# Runs the required tests (functional, scaling, self-healing, persistence)
# and saves the command output as evidence to ./evidence/.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\test.ps1 [-BaseUrl http://localhost:8080]
param(
    [string]$BaseUrl = "http://localhost:8080",
    [string]$Stack   = "projekt"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$evidence = Join-Path $root "evidence"
New-Item -ItemType Directory -Force $evidence | Out-Null
$log = Join-Path $evidence ("test-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")

function Write-Log([string]$text) { $text | Tee-Object -FilePath $log -Append }
function Run([string]$cmd) {
    Write-Log "`n> $cmd"
    (Invoke-Expression "$cmd 2>&1" | Out-String).TrimEnd() | Tee-Object -FilePath $log -Append
}
function Wait-Replicas([string]$service, [int]$want, [int]$timeoutSec = 120) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        $r = docker service ls --filter "name=$service" --format "{{.Replicas}}"
        if ($r -eq "$want/$want") { return }
        Start-Sleep 2
    }
    throw "$service did not reach $want replicas"
}
function Wait-Api([int]$timeoutSec = 120) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        try { Invoke-RestMethod "$BaseUrl/api/tasks" -TimeoutSec 3 | Out-Null; return } catch { Start-Sleep 2 }
    }
    throw "API not reachable"
}

Write-Log "=== Swarm Task Manager tests - $(Get-Date) ==="
Run "docker node ls"
Run "docker stack services $Stack"
Run "docker stack ps $Stack --no-trunc --format 'table {{.Name}}\t{{.Image}}\t{{.CurrentState}}'"

# 1) Functional test: create + read back
Write-Log "`n=== 1. FUNCTIONAL: create and read back a task ==="
$title = "teszt-feladat-" + (Get-Random)
$created = Invoke-RestMethod -Method Post "$BaseUrl/api/tasks" -ContentType "application/json" -Body (@{ title = $title } | ConvertTo-Json)
Write-Log ("created: " + ($created | ConvertTo-Json -Compress))
$found = (Invoke-RestMethod "$BaseUrl/api/tasks") | Where-Object { $_.id -eq $created.id }
if ($found.title -ne $title) { throw "functional test FAILED" }
Write-Log "PASS - task #$($created.id) read back"

# Load balancing between api replicas
Write-Log "`n--- which api replica answered (10 requests) ---"
1..10 | ForEach-Object { (Invoke-RestMethod "$BaseUrl/api/info").replica } | Group-Object | ForEach-Object { Write-Log ("{0}: {1}x" -f $_.Name, $_.Count) }

# 2) Scaling 2 -> 3
Write-Log "`n=== 2. SCALING: ${Stack}_api 2 -> 3 ==="
Run "docker service scale ${Stack}_api=3 --detach"
Wait-Replicas "${Stack}_api" 3
Run "docker service ps ${Stack}_api --filter desired-state=running"
Write-Log "PASS - 3/3 replicas running"

# 3) Self-healing: kill one api container
Write-Log "`n=== 3. SELF-HEALING: kill one api task container ==="
$victim = (docker ps --filter "name=${Stack}_api" --format "{{.ID}}" | Select-Object -First 1)
Run "docker rm -f $victim"
Start-Sleep 3
Wait-Replicas "${Stack}_api" 3
Run "docker service ps ${Stack}_api"
Write-Log "PASS - Swarm replaced the killed task (3/3 again)"

# scale back to the default
Run "docker service scale ${Stack}_api=2 --detach"
Wait-Replicas "${Stack}_api" 2

# 4) Persistence: recreate the db container
Write-Log "`n=== 4. PERSISTENCE: recreate the database container ==="
$before = (docker ps --filter "name=${Stack}_db" --format "{{.ID}}")
Run "docker service update --force ${Stack}_db --detach"
Start-Sleep 5
Wait-Replicas "${Stack}_db" 1
Wait-Api
$after = (docker ps --filter "name=${Stack}_db" --format "{{.ID}}")
Write-Log "db container before: $before  after: $after"
$again = (Invoke-RestMethod "$BaseUrl/api/tasks") | Where-Object { $_.id -eq $created.id }
if ($before -eq $after -or $again.title -ne $title) { throw "persistence test FAILED" }
Run "docker volume ls --filter name=${Stack}_db-data"
Write-Log "PASS - task #$($created.id) survived the db container recreation"

Write-Log "`n=== ALL TESTS PASSED ==="
Write-Log "log saved to $log"
