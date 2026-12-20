param([Parameter(Mandatory)][ValidatePattern('^[a-z][a-z0-9_]{0,47}$')][string]$Code)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$path = Join-Path (Get-Location) "assets\terrains\dota_$Code.png"
if ($Code -eq 'carnival') {
    # Valve's Cosmic Chaos terrain poster.
    $url = 'https://cdn.steamstatic.com/apps/dota2/images/dota_react/midwaymadness/dark_carnival_terrain.jpg'
    $stream = (Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 45).RawContentStream
    $image = [Drawing.Image]::FromStream($stream)
} else {
    # No official preview URL yet. Label the card with the actual map code.
    $image = [Drawing.Bitmap]::new(456, 300)
    $graphics = [Drawing.Graphics]::FromImage($image)
    $graphics.Clear([Drawing.Color]::FromArgb(12, 26, 37))
    $font = [Drawing.Font]::new('Segoe UI', 16)
    $graphics.DrawString($Code.Replace('_', ' '), $font, [Drawing.Brushes]::Wheat, [Drawing.RectangleF]::new(20, 88, 416, 206))
    $font.Dispose()
    $graphics.Dispose()
}
try { $image.Save($path, [Drawing.Imaging.ImageFormat]::Png) }
finally {
    $image.Dispose()
    if ($stream) { $stream.Dispose() }
}
