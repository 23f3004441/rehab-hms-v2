param(
    [Parameter(Mandatory=$true)]
    [string]$ImagePath
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'

if (-not (Test-Path $ImagePath)) {
    Write-Error "Image file not found: $ImagePath"
    exit 1
}

Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
}

function AwaitOp($asyncOp, $type) {
    $asTask = $asTaskGeneric.MakeGenericMethod($type)
    $task = $asTask.Invoke($null, @($asyncOp))
    $task.Wait()
    return $task.Result
}

[Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null

$bytes = [System.IO.File]::ReadAllBytes($ImagePath)
$memStream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
$writer = [Windows.Storage.Streams.DataWriter]::new($memStream)
$writer.WriteBytes($bytes)
$null = AwaitOp ($writer.StoreAsync()) ([uint32])
$memStream.Seek(0)

$decoder = AwaitOp ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($memStream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = AwaitOp ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US'))
if (-not $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}

$ocrRes = AwaitOp ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])

# Collect all recognized words with geometry
$allWords = @()
foreach ($line in $ocrRes.Lines) {
    foreach ($w in $line.Words) {
        $allWords += [PSCustomObject]@{
            Text = $w.Text
            X = [double]$w.BoundingRect.X
            Y = [double]$w.BoundingRect.Y
            W = [double]$w.BoundingRect.Width
            H = [double]$w.BoundingRect.Height
        }
    }
}

if ($allWords.Count -eq 0) {
    exit 0
}

# Sort words by vertical Y coordinate, then group words on same horizontal line
$sortedWords = $allWords | Sort-Object Y, X
$lines = @()
$currentLine = @()
$currentY = -100

foreach ($w in $sortedWords) {
    if ($currentLine.Count -eq 0) {
        $currentLine += $w
        $currentY = $w.Y
    } else {
        $midY = $w.Y + ($w.H / 2)
        $curMidY = $currentY + ($currentLine[0].H / 2)
        $tolerance = [Math]::Max(10, [double]$w.H * 0.65)
        if ([Math]::Abs($midY - $curMidY) -le $tolerance) {
            $currentLine += $w
        } else {
            $lineText = ($currentLine | Sort-Object X | ForEach-Object { $_.Text }) -join " "
            $lines += $lineText
            $currentLine = @($w)
            $currentY = $w.Y
        }
    }
}
if ($currentLine.Count -gt 0) {
    $lineText = ($currentLine | Sort-Object X | ForEach-Object { $_.Text }) -join " "
    $lines += $lineText
}

$lines | ForEach-Object { Write-Output $_ }

