[CmdletBinding(DefaultParameterSetName = 'ReadOnly')]
param(
    [ValidateRange(0, 65535)][int]$Port = 8765,
    [Parameter(Mandatory, ParameterSetName='Memory')][switch]$Memory,
    [Parameter(Mandatory, ParameterSetName='Evidence')][switch]$TestDb,
    [Parameter(Mandatory, ParameterSetName='Platform')][switch]$Platform,
    [Parameter(Mandatory, ParameterSetName='Demo')][switch]$Demo,
    [switch]$OpenBrowser
)
$ErrorActionPreference = 'Stop'
$serverArgs = @('--port', $Port)
if ($Memory) { $serverArgs += '--memory' }
if ($TestDb) { $serverArgs += '--test-db' }
if ($Platform) { $serverArgs += '--platform' }
if ($Demo) { if (-not $PSBoundParameters.ContainsKey('Port')) { $serverArgs = @('--port', 8773) }; $serverArgs += '--demo' }
if ($OpenBrowser) { $serverArgs += '--open-browser' }
& (Join-Path $PSScriptRoot 'Start.cmd') @serverArgs
exit $LASTEXITCODE
