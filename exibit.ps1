param(
    [ValidateSet('start','stop','status','doctor')]
    [string]$Action = 'status',
    [switch]$Json
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '../.work/team312/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw 'Missing Python environment. Follow integration/checkout/README.md first.'
}
$options = @()
if ($Json) { $options += '--json' }
& $python -B (Join-Path $PSScriptRoot 'integration/checkout/console.py') $Action @options
exit $LASTEXITCODE
