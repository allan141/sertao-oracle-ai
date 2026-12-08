#Requires -Version 7.3
param(
    [ValidateSet(1, 2)][int]$ExpectedVersion = 2
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$projectRoot = Split-Path -Parent $PSScriptRoot
$registry = Get-Content -Raw -LiteralPath (Join-Path $projectRoot 'caatinga.artifacts.json') | ConvertFrom-Json
$deployment = $registry.networks.testnet.contracts.climate
if ($registry.version -notin 1, 2 -or $deployment.contractId -cnotmatch '^C[A-Z2-7]{55}$' -or
    $deployment.wasmHash -cnotmatch '^[0-9a-f]{64}$') {
    throw 'The Caatinga artifact has no valid Testnet climate deployment.'
}

$expectedAdmin = $deployment.resolvedDeployArgs.admin
$expectedOperators = $deployment.resolvedDeployArgs.operators | ConvertFrom-Json
$roles = @($expectedAdmin, $expectedOperators.climate, $expectedOperators.benefits)
foreach ($role in $roles) {
    if ($role -cnotmatch '^G[A-Z2-7]{55}$') { throw 'Expected public Stellar addresses for all roles.' }
}
if (@($roles | Sort-Object -Unique).Count -ne 3) { throw 'Expected three distinct role addresses.' }

$rpcUrl = 'https://soroban-testnet.stellar.org'
$passphrase = 'Test SDF Network ; September 2015'
$network = Invoke-RestMethod -Method Post -Uri $rpcUrl -ContentType 'application/json' -TimeoutSec 25 `
    -Body '{"jsonrpc":"2.0","id":1,"method":"getNetwork","params":{}}'
if ($network.result.passphrase -cne $passphrase) { throw 'Unexpected network passphrase from Stellar RPC.' }

$networkArgs = @('--rpc-url', $rpcUrl, '--network-passphrase', $passphrase)
function Read-ClimateContract([string]$Method) {
    stellar --quiet --no-cache contract invoke --id $deployment.contractId --source $expectedAdmin `
        --send=no @networkArgs -- $Method | ConvertFrom-Json
}

$version = Read-ClimateContract 'version'
$admin = Read-ClimateContract 'get_admin'
$operators = Read-ClimateContract 'get_operators'
if ($version -ne $ExpectedVersion -or $admin -cne $expectedAdmin -or
    $operators.climate -cne $expectedOperators.climate -or $operators.benefits -cne $expectedOperators.benefits) {
    throw 'The contract version or roles differ from the deployment artifact.'
}

$info = $null
if ($version -eq 2) {
    $info = Read-ClimateContract 'get_contract_info'
    if ($info.version -ne 2 -or $info.admin -cne $admin -or
        $info.operators.climate -cne $operators.climate -or $info.operators.benefits -cne $operators.benefits) {
        throw 'The v2 aggregate does not match the original read methods.'
    }
}

$download = New-TemporaryFile
try {
    stellar --quiet --no-cache contract fetch --id $deployment.contractId --out-file $download.FullName @networkArgs
    $wasmHash = (Get-FileHash -LiteralPath $download.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($wasmHash -cne $deployment.wasmHash) { throw 'The deployed WASM hash differs from the artifact.' }
} finally {
    Remove-Item -LiteralPath $download.FullName
}

[pscustomobject]@{
    network = 'testnet'
    protocol = $network.result.protocolVersion
    contractId = $deployment.contractId
    wasmHash = $wasmHash
    version = $version
    admin = $admin
    operators = $operators
    contractInfo = $info
} | ConvertTo-Json -Depth 4
