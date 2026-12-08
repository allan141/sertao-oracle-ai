#Requires -Version 7.3
param(
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{64}$')][string]$ExpectedHash,
    [string]$GuardDirectory = 'target/climate-upgrade'
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not $env:XDG_CONFIG_HOME) {
    throw 'Set XDG_CONFIG_HOME to the dedicated Windows Stellar configuration.'
}
$check = & ./scripts/Test-ClimateDeployment.ps1 -ExpectedVersion 1 | ConvertFrom-Json
$stellar = (Get-Command stellar -CommandType Application).Source
$node = (Get-Command node -CommandType Application).Source
$ctg = (Resolve-Path './node_modules/.bin/ctg.cmd').Path
$wasm = (Resolve-Path 'contracts/target/wasm32v1-none/release/sertao_climate.wasm').Path
$hash = (Get-FileHash -LiteralPath $wasm -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -cne $ExpectedHash -or $hash -ceq $check.wasmHash) { throw 'Unexpected v2 WASM hash.' }
$admin = (& $stellar keys address sertao-testnet-admin).Trim()
$uploader = (& $stellar keys address sertao-testnet-wasm-uploader).Trim()
if ($admin -cne $check.admin -or $uploader -cnotmatch '^G[A-Z2-7]{55}$' -or
    $uploader -in @($admin, $check.operators.climate, $check.operators.benefits)) {
    throw 'The administrator and unprivileged uploader must be distinct verified accounts.'
}
$guard = (New-Item -ItemType Directory -Path $GuardDirectory -Force).FullName
if ((Test-Path -LiteralPath (Join-Path $guard 'invoke.started')) -or
    (Test-Path -LiteralPath (Join-Path $guard 'upload.started'))) {
    throw 'Existing upgrade attempt. Verify the ledger and artifact before proceeding.'
}
$helper = Join-Path $PSScriptRoot 'stellar-upgrade-guard.mjs'
Set-Content -LiteralPath (Join-Path $guard 'stellar.cmd') -Value @('@echo off', ('"{0}" "{1}" %*' -f $node, $helper))

$values = @{
    Path = "$guard;$env:Path"
    SERTAO_UPGRADE_STELLAR = $stellar
    SERTAO_UPGRADE_WASM = $wasm
    SERTAO_UPGRADE_HASH = $ExpectedHash
    SERTAO_UPGRADE_CONTRACT = $check.contractId
    SERTAO_UPGRADE_GUARD = $guard
    STELLAR_NO_CACHE = 'true'
}
$previous = @{}
try {
    foreach ($name in $values.Keys) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name)
        [Environment]::SetEnvironmentVariable($name, $values[$name])
    }
    & $ctg upgrade climate --network testnet --source sertao-testnet-admin --no-build --if-changed --expected-hash $ExpectedHash
} finally {
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name])
    }
}
