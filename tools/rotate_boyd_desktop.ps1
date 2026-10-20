$ErrorActionPreference = "Stop"

$desktop = [IO.Path]::GetFullPath((Join-Path $env:USERPROFILE "Desktop"))
$today = [IO.Path]::GetFullPath((Join-Path $desktop "BOYD TODAY"))
$archive = [IO.Path]::GetFullPath((Join-Path $desktop "Boyd Clips\Older than 24h"))
$desktopPrefix = $desktop.TrimEnd('\') + '\'

if (-not $today.StartsWith($desktopPrefix, [StringComparison]::OrdinalIgnoreCase) -or
    -not $archive.StartsWith($desktopPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to rotate outside the Desktop folder."
}

New-Item -ItemType Directory -Force -Path $today, $archive | Out-Null
$cutoff = (Get-Date).AddHours(-24)

Get-ChildItem -LiteralPath $today -Directory | Where-Object {
    $_.LastWriteTime -lt $cutoff
} | ForEach-Object {
    $destination = Join-Path $archive $_.Name
    if (Test-Path -LiteralPath $destination) {
        $suffix = Get-Date -Format "yyyyMMdd-HHmmss"
        $destination = Join-Path $archive ($_.Name + "_" + $suffix)
    }
    Move-Item -LiteralPath $_.FullName -Destination $destination
    Write-Output ("Moved: {0} -> {1}" -f $_.FullName, $destination)
}
