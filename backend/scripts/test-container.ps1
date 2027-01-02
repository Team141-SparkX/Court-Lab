# Run from the repo root with an authorised local development clip.
param(
    [Parameter(Mandatory)][string]$Clip,
    [switch]$Constrained,
    [ValidateSet('right','left')][string]$Hand = 'right'
)
$ErrorActionPreference = 'Stop'
$recording = (Resolve-Path -LiteralPath $Clip).Path
$name = "courtlab-check-$([guid]::NewGuid().ToString('N'))"
$options = @('run','--detach','--name',$name,'-p','127.0.0.1:8080:8000','-e','RETENTION_SECONDS=20')
if ($Constrained) { $options += @('--memory=512m','--memory-swap=512m','--cpus=0.5') }
function Wait-CourtLabHealth {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt 120) {
        try {
            $status = Invoke-RestMethod 'http://127.0.0.1:8080/health' -TimeoutSec 3
            if ($status.status -eq 'healthy') {
                Write-Output "Health ready in $($timer.Elapsed.TotalSeconds) s after Docker returned"
                return
            }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    throw 'Health check timed out'
}

docker image inspect courtlab --format 'Image bytes {{.Size}}'
if ($LASTEXITCODE) { throw 'Build courtlab locally first' }
docker @options courtlab
if ($LASTEXITCODE) { throw 'Container failed to start' }
try {
    Wait-CourtLabHealth
    docker stats --no-stream $name
    & .\backend\.venv\Scripts\python.exe .\backend\scripts\check_deployment.py $recording --container $name --repeat 3 --hand $Hand --expiry-timeout 55
    if ($LASTEXITCODE) { throw 'Video or expiry check failed' }
    docker stats --no-stream $name
    docker exec $name find /srv/backend/runtime -type f -print
    docker inspect --format '{{json .State}}' $name
    docker restart $name
    if ($LASTEXITCODE) { throw 'Restart failed' }
    Wait-CourtLabHealth
    $model = Invoke-RestMethod 'http://127.0.0.1:8080/api/v1/ml/status'
    if ($model.model_id -ne 'thetis-forehand-c3837a880299') { throw 'Model unavailable after restart' }
    Write-Output 'Restart and model check passed'
} finally {
    docker inspect --format '{{json .State}}' $name
    docker logs --tail 15 $name
    docker rm --force $name
}
