param(
    [string]$SdkDir = "$env:LOCALAPPDATA\Android\Sdk",
    [string]$BuildToolsVersion = "36.1.0"
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$AppRoot = Join-Path $ProjectRoot "app"
$BuildRoot = Join-Path $ProjectRoot "manual-build"
$GeneratedRoot = Join-Path $BuildRoot "generated"
$ClassesRoot = Join-Path $BuildRoot "classes"
$ClassesJar = Join-Path $BuildRoot "classes.jar"
$DexRoot = Join-Path $BuildRoot "dex"
$CompiledRes = Join-Path $BuildRoot "compiled-res.zip"
$UnsignedApk = Join-Path $BuildRoot "app-unsigned.apk"
$AlignedApk = Join-Path $BuildRoot "app-aligned.apk"
$SignedApk = Join-Path $BuildRoot "pachislot-signal-debug.apk"
$SourceList = Join-Path $BuildRoot "sources.txt"
$Keystore = Join-Path $BuildRoot "debug.keystore"

$BuildTools = Join-Path $SdkDir "build-tools\$BuildToolsVersion"
$PlatformJar = Join-Path $SdkDir "platforms\android-36.1\android.jar"
$Aapt2 = Join-Path $BuildTools "aapt2.exe"
$D8 = Join-Path $BuildTools "d8.bat"
$ZipAlign = Join-Path $BuildTools "zipalign.exe"
$ApkSigner = Join-Path $BuildTools "apksigner.bat"
$JdkBin = "C:\Program Files\Android\Android Studio\jbr\bin"
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:Path = "$JdkBin;$env:Path"
$Javac = Join-Path $JdkBin "javac.exe"
$Jar = Join-Path $JdkBin "jar.exe"
$Keytool = Join-Path $JdkBin "keytool.exe"

foreach ($Tool in @($Aapt2, $D8, $ZipAlign, $ApkSigner, $Javac, $Jar, $Keytool, $PlatformJar)) {
    if (-not (Test-Path $Tool)) {
        throw "Required tool not found: $Tool"
    }
}

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$Arguments
    )
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
    }
}

if (Test-Path $BuildRoot) {
    Remove-Item -LiteralPath $BuildRoot -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $GeneratedRoot, $ClassesRoot, $DexRoot | Out-Null

Invoke-Checked $Aapt2 @("compile", "--dir", (Join-Path $AppRoot "src\main\res"), "-o", $CompiledRes)
Invoke-Checked $Aapt2 @(
    "link",
    "-o", $UnsignedApk,
    "-I", $PlatformJar,
    "--manifest", (Join-Path $AppRoot "src\main\AndroidManifest.xml"),
    "-R", $CompiledRes,
    "--auto-add-overlay",
    "-A", (Join-Path $AppRoot "src\main\assets"),
    "--java", $GeneratedRoot,
    "--min-sdk-version", "26",
    "--target-sdk-version", "36"
)

$Sources = @()
$Sources += Get-ChildItem (Join-Path $AppRoot "src\main\java") -Recurse -Filter *.java | ForEach-Object { $_.FullName }
$Sources += Get-ChildItem $GeneratedRoot -Recurse -Filter *.java | ForEach-Object { $_.FullName }
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($SourceList, $Sources, $Utf8NoBom)

Invoke-Checked $Javac @("-encoding", "UTF-8", "-source", "17", "-target", "17", "-classpath", $PlatformJar, "-d", $ClassesRoot, "@$SourceList")
Invoke-Checked $Jar @("cf", $ClassesJar, "-C", $ClassesRoot, ".")
Invoke-Checked $D8 @("--min-api", "26", "--lib", $PlatformJar, "--output", $DexRoot, $ClassesJar)
Invoke-Checked $Jar @("uf", $UnsignedApk, "-C", $DexRoot, "classes.dex")
Invoke-Checked $ZipAlign @("-f", "4", $UnsignedApk, $AlignedApk)

if (-not (Test-Path $Keystore)) {
    Invoke-Checked $Keytool @(
        "-genkeypair",
        "-keystore", $Keystore,
        "-storepass", "android",
        "-keypass", "android",
        "-alias", "androiddebugkey",
        "-keyalg", "RSA",
        "-keysize", "2048",
        "-validity", "10000",
        "-dname", "CN=Android Debug,O=Android,C=US"
    )
}

Invoke-Checked $ApkSigner @(
    "sign",
    "--ks", $Keystore,
    "--ks-pass", "pass:android",
    "--key-pass", "pass:android",
    "--out", $SignedApk,
    $AlignedApk
)

Invoke-Checked $ApkSigner @("verify", $SignedApk)
Write-Host "Built $SignedApk"
