param([string[]]$Only=@())
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$modelRoot=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).ProviderPath
$target=Join-Path $modelRoot '05_材质与纹理/Maya整改'
if (!(Test-Path -LiteralPath $target)) { [void][IO.Directory]::CreateDirectory($target) }
if ((Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Texture output is a reparse point' }
$app=Join-Path (Split-Path -Parent $modelRoot) '01_软件系统/宠物医院漫游虚拟仿真/web/asset_manifest.json'
$roomList=(Get-Content -Raw -Encoding UTF8 -LiteralPath $app | ConvertFrom-Json).rooms
$signs=@{
 reception='宠物医院 · 候诊前台'
 main_entry='宠物医院 · 主入口'
 side_entry='宠物医院 · 次入口'
 hospital_name='宠物医院'
 '候诊前台-医院介绍'='候诊前台 · 医院介绍'
 '犬科诊室-诊疗分区图'='犬科诊室 · 诊疗分区'
 '猫科诊室-观察分区图'='猫科诊室 · 观察分区'
 '异宠物诊室-设施图'='异宠物诊室 · 环境设施'
 '教学分区-pharmacy'='药房 · 分类储存与配药'
 '教学分区-lab'='化验室 · 样品与器材准备'
 '教学分区-tcm'='中兽医诊室 · 教学器械与药材展示'
 '教学分区-surgery'='手术室 · 器械与无菌物品准备'
}
foreach($room in $roomList) { if($room.id -ne 'reception') { $signs[$room.id]=$room.label } }
foreach($id in $signs.Keys){
 if($Only.Count -and $id -notin $Only){continue}
 $bitmap=[Drawing.Bitmap]::new(1024,224)
 $canvas=[Drawing.Graphics]::FromImage($bitmap)
 $font=[Drawing.Font]::new('Microsoft YaHei',92,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
 $format=[Drawing.StringFormat]::new()
 try{
  $canvas.Clear([Drawing.Color]::FromArgb(58,69,72))
  $canvas.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $format.Alignment=[Drawing.StringAlignment]::Center
  $format.LineAlignment=[Drawing.StringAlignment]::Center
  $canvas.DrawString($signs[$id],$font,[Drawing.Brushes]::White,[Drawing.RectangleF]::new(16,0,992,224),$format)
  $file=Join-Path $target ('sign_'+$id+'.png')
  if ((Test-Path -LiteralPath $file) -and ((Get-Item -LiteralPath $file).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Texture file is a reparse point' }
  $bitmap.Save($file,[Drawing.Imaging.ImageFormat]::Png)
 }finally{$format.Dispose();$font.Dispose();$canvas.Dispose();$bitmap.Dispose()}
}
