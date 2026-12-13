param([Parameter(Mandatory=$true)][string]$Base,[Parameter(Mandatory=$true)][string]$Work)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'MediaHub_VoiceBootstrap.ps1')
$passed=0
function Assert-True($Condition,[string]$Message) { if (-not $Condition) { throw $Message } }
function Expect-Fail([scriptblock]$Body) { $failed=$false; try { & $Body | Out-Null } catch { $failed=$true }; if (-not $failed) { throw 'Expected rejection.' } }
foreach ($mode in @('cpu','all')) {
    $plan=Get-MHBootstrapPlan $Base $mode
    $n=if($mode -eq 'cpu'){2}else{3}
    Assert-True (@($plan.runtime.packages).Count -eq $n) 'Runtime count mismatch'
    Assert-True (@($plan.blocked).Count -eq ($n+5)) 'Policy count mismatch'
    Assert-True ($plan.sources.models.Count -eq 7) 'Model count mismatch'
    Assert-True ($plan.python_required_for_plan -eq $false) 'Plan depends on Python'
    Expect-Fail { Assert-MHBootstrapReady $plan }
    $passed++
}
# Test ZIP extraction only with tiny synthetic archives, never execute a fixture executable.
Assert-MHBootstrapPlain $Work
$scratch=Join-Path $Work ('VA007k4_BootstrapRegression_'+[Guid]::NewGuid().ToString('N'))
if(Test-Path -LiteralPath $scratch){throw 'Regression scratch already exists.'}
New-Item -ItemType Directory -Path $scratch -ErrorAction Stop | Out-Null
try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Add-Type -AssemblyName System.IO.Compression
    function New-Fixture([string]$Path,[string[]]$Extra=@()) {
        $z=[IO.Compression.ZipFile]::Open($Path,[IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach($name in (@('portable/python.exe','portable/python312.dll','portable/Lib/venv/__init__.py')+$Extra)){
                $e=$z.CreateEntry($name);$s=$e.Open();try{$b=[Text.Encoding]::ASCII.GetBytes('fixture');$s.Write($b,0,$b.Length)}finally{$s.Dispose()}
            }
        }finally{$z.Dispose()}
    }
    $good=Join-Path $scratch 'good.zip'; New-Fixture $good
    $hash=(Get-FileHash -LiteralPath $good -Algorithm SHA256).Hash.ToLowerInvariant()
    $target=Join-Path $scratch 'good'; $exe=Expand-MHBootstrapZip $good $target $hash
    Assert-True ((Get-Content -LiteralPath $exe -Raw) -eq 'fixture') 'Fixture extraction mismatch'; $passed++
    Expect-Fail { Expand-MHBootstrapZip $good $target $hash }; $passed++
    $badtarget=Join-Path $scratch 'wrong_hash'; Expect-Fail { Expand-MHBootstrapZip $good $badtarget ('0'*64) }; Assert-True (-not (Test-Path -LiteralPath $badtarget)) 'Hash failure wrote target'; $passed++
    foreach($case in @(@{name='traversal';entry='../escape'},@{name='duplicate';entry='portable/PYTHON.EXE'},@{name='device';entry='portable/CON.txt'})){
        $z=Join-Path $scratch ($case.name+'.zip');New-Fixture $z @($case.entry)
        $h=(Get-FileHash -LiteralPath $z -Algorithm SHA256).Hash.ToLowerInvariant();$t=Join-Path $scratch $case.name
        Expect-Fail { Expand-MHBootstrapZip $z $t $h };Assert-True (-not(Test-Path -LiteralPath $t)) 'Unsafe ZIP wrote target';$passed++
    }
    Assert-True ($passed -eq 8) 'Incomplete test count'
}finally{Assert-MHBootstrapPlain $scratch;Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction Stop}
Write-Output "BOOTSTRAP_REGRESSION_PASS $passed"
