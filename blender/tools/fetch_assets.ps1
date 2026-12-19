# Downloads every external asset the Blender build needs (all CC0 from Poly Haven, font OFL from Google Fonts).
# Safe to re-run: files that already exist are skipped.
$ErrorActionPreference = "Stop"
$root = Join-Path $PSScriptRoot "..\assets"
$models = @(
  "namaqualand_cliff_01", "namaqualand_cliff_02", "rock_face_01", "rock_face_02",
  "rock_moss_set_01", "rock_moss_set_02", "namaqualand_boulder_02",
  "fern_02", "shrub_04", "shrub_sorrel_01",
  # canyon walls and forest (trees are rendered to impostor cards, never shipped as meshes)
  "mountainside", "coastal_cliff_01", "coastal_cliff_02",
  "island_tree_02", "searsia_lucida", "fir_sapling", "shrub_01", "shrub_02", "moss_01"
)
$textures = @("dark_rock", "mossy_rock", "rock_face", "cliff_side", "rock_face_03", "lichen_rock", "rock_wall_02", "aerial_grass_rock", "forest_ground_04")
$hdri = "forest_slope"

function Get-File($url, $dest) {
  if (Test-Path $dest) { return }
  New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
  Invoke-WebRequest -UseBasicParsing $url -OutFile $dest -TimeoutSec 120
}

foreach ($id in $models) {
  $info = (Invoke-WebRequest -UseBasicParsing "https://api.polyhaven.com/files/$id" -TimeoutSec 60).Content | ConvertFrom-Json
  $g = $info.gltf.'1k'.gltf
  $dir = Join-Path $root "models\$id"
  Get-File $g.url (Join-Path $dir "$id.gltf")
  foreach ($p in $g.include.PSObject.Properties) { Get-File $p.Value.url (Join-Path $dir $p.Name) }
  Write-Output "model  $id"
}

foreach ($id in $textures) {
  $info = (Invoke-WebRequest -UseBasicParsing "https://api.polyhaven.com/files/$id" -TimeoutSec 60).Content | ConvertFrom-Json
  $dir = Join-Path $root "textures\$id"
  Get-File $info.Diffuse.'1k'.jpg.url (Join-Path $dir "${id}_diff_1k.jpg")
  Get-File $info.nor_gl.'1k'.jpg.url (Join-Path $dir "${id}_nor_gl_1k.jpg")
  Get-File $info.arm.'1k'.jpg.url (Join-Path $dir "${id}_arm_1k.jpg")
  Write-Output "texture $id"
}

# 2k sets for everything the camera sees up close (the build prefers them when present)
$hiModels = @("namaqualand_boulder_02", "rock_moss_set_01", "rock_moss_set_02", "fern_02", "shrub_sorrel_01",
  "island_tree_02", "searsia_lucida", "fir_sapling", "shrub_02")
$hiTextures = @("cliff_side", "aerial_grass_rock", "mossy_rock", "dark_rock")
foreach ($id in $hiModels) {
  $info = (Invoke-WebRequest -UseBasicParsing "https://api.polyhaven.com/files/$id" -TimeoutSec 60).Content | ConvertFrom-Json
  $g = $info.gltf.'2k'.gltf
  $dir = Join-Path $root "models\${id}_2k"
  Get-File $g.url (Join-Path $dir "$id.gltf")
  foreach ($p in $g.include.PSObject.Properties) { Get-File $p.Value.url (Join-Path $dir $p.Name) }
  Write-Output "model  $id (2k)"
}
foreach ($id in $hiTextures) {
  $info = (Invoke-WebRequest -UseBasicParsing "https://api.polyhaven.com/files/$id" -TimeoutSec 60).Content | ConvertFrom-Json
  $dir = Join-Path $root "textures\$id"
  Get-File $info.Diffuse.'2k'.jpg.url (Join-Path $dir "${id}_diff_2k.jpg")
  Get-File $info.nor_gl.'2k'.jpg.url (Join-Path $dir "${id}_nor_gl_2k.jpg")
  Get-File $info.arm.'2k'.jpg.url (Join-Path $dir "${id}_arm_2k.jpg")
  Write-Output "texture $id (2k)"
}

$info = (Invoke-WebRequest -UseBasicParsing "https://api.polyhaven.com/files/$hdri" -TimeoutSec 60).Content | ConvertFrom-Json
Get-File $info.hdri.'1k'.hdr.url (Join-Path $root "hdri\${hdri}_1k.hdr")
Get-File $info.hdri.'2k'.hdr.url (Join-Path $root "hdri\${hdri}_2k.hdr")
Write-Output "hdri   $hdri"

Get-File "https://github.com/google/fonts/raw/main/ofl/playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf" (Join-Path $root "fonts\PlayfairDisplay.ttf")
Get-File "https://github.com/google/fonts/raw/main/ofl/playfairdisplay/OFL.txt" (Join-Path $root "fonts\OFL.txt")
Write-Output "font   Playfair Display"
