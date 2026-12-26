# Prueba de instalación real (GitHub Actions, windows-latest).
param([Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = "Stop"
$App = "$env:ProgramFiles\Printable"
$Datos = "$env:ProgramData\Printable"
$Py = "$App\python\python.exe"
$env:PRINTABLE_DATOS = $Datos

function Paso($Texto) { Write-Host "`n=== $Texto" }
function Instalar([string]$Extra = "/ACTUALIZAR=0") {
    # Sin -Wait: esperaría también a Printable, que queda abierto después de actualizar.
    $p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", $Extra, "/LOG=$PWD\instalacion.log" -PassThru
    $null = $p.Handle
    if (-not $p.WaitForExit(900000)) { throw "El instalador no terminó en 15 minutos" }
    Get-Content instalacion.log | Select-String "Paso:|Resultado:|Pasos con error" | ForEach-Object { Write-Host $_ }
    if ($p.ExitCode -ne 0) {
        Write-Host "--- Últimas líneas del registro del instalador ---"
        Get-Content instalacion.log -Tail 40 | ForEach-Object { Write-Host $_ }
        throw "El instalador terminó con código $($p.ExitCode)"
    }
    if (Select-String -Path instalacion.log -Pattern "Pasos con error" -Quiet) { throw "Algún paso del instalador falló (ver arriba)" }
}
function Esperar([scriptblock]$Condicion, [int]$Segundos, [string]$Que) {
    for ($i = 0; $i -lt $Segundos; $i++) { if ((& $Condicion) -eq $true) { return }; Start-Sleep 1 }
    throw "Tiempo agotado esperando: $Que"
}
function Responde {
    try { (Invoke-WebRequest "http://127.0.0.1:8000/entrar/" -MaximumRedirection 0 -UseBasicParsing -ErrorAction Stop).StatusCode -in 200, 302 }
    catch { $_.Exception.Response -and [int]$_.Exception.Response.StatusCode -in 200, 302 }
}

Paso "Instalar"
Instalar
& $Py "$App\app\instalador\configurar.py" verificar
if ($LASTEXITCODE -ne 0) { throw "La verificación de la instalación falló" }

Paso "Printable en papel Carta"
$papel = (Get-PrintConfiguration -PrinterName "Printable").PaperSize
Write-Host "Papel de Printable: $papel"
if ("$papel" -ne "Letter") { throw "Printable no quedó en papel Carta ($papel)" }

Paso "Vigilante como SYSTEM"
function VigilanteSystem {
    $p = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like "*vigilante_servicio.py*" }
    foreach ($x in $p) { if ((Invoke-CimMethod -InputObject $x -MethodName GetOwner).User -eq "SYSTEM") { return $true } }
    return $false
}
Esperar { VigilanteSystem } 60 "que el vigilante corra como SYSTEM"
Esperar { & $Py "$App\app\instalador\prueba_humo.py" latido | Out-Host; $LASTEXITCODE -eq 0 } 60 "el primer latido del vigilante"
Write-Host "El vigilante corre como SYSTEM y late"

Paso "Arrancar el lanzador"
$Lanzador = Start-Process "$App\python\python.exe" -ArgumentList "`"$App\app\lanzador.py`"" -WorkingDirectory "$App\app" -PassThru
Esperar { Responde } 90 "que el servidor responda"
Write-Host "El servidor responde"

Paso "Ctrl+P hacia Printable"
& $Py "$App\app\instalador\prueba_humo.py" usuario
"Prueba de Printable desde el Bloc de notas" | Out-Printer -Name "Printable"
try {
    Esperar { & $Py "$App\app\instalador\prueba_humo.py" capturados | Out-Host; $LASTEXITCODE -eq 0 } 120 "que el PDF llegue como trabajo recibido"
} catch {
    Write-Host "Contenido de la carpeta de entrada:"; Get-ChildItem "$Datos\entrada" -Recurse | Out-String | Write-Host
    Write-Host "Cola de Printable:"; Get-PrintJob -PrinterName "Printable" -ErrorAction SilentlyContinue | Out-String | Write-Host
    Write-Host "Impresora:"; Get-Printer -Name "Printable" | Format-List Name, DriverName, PortName, PrinterStatus | Out-String | Write-Host
    Write-Host "Sesión:"; whoami; query session 2>&1 | Write-Host
    Write-Host "Procesos clawPDF:"; Get-Process clawPDF* -ErrorAction SilentlyContinue | Format-Table Id, SessionId, Path | Out-String | Write-Host
    Write-Host "Registro clawPDF:"; reg query "HKCU\Software\clawSoft\clawPDF\Settings" /s 2>&1 | Select-Object -First 80 | Write-Host
    foreach ($b in @("$env:LOCALAPPDATA\clawSoft", "$env:APPDATA\clawSoft", "$env:TEMP\clawPDF", "C:\Windows\Temp\clawPDF", "C:\Program Files\clawPDF")) {
        Get-ChildItem $b -Recurse -Depth 3 -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in ".log", ".txt", ".inf", ".ps", ".pdf" } |
            Select-Object -First 30 | ForEach-Object { Write-Host "-- $($_.FullName)"; if ($_.Extension -in ".log", ".txt") { Get-Content $_.FullName -Tail 30 | Write-Host } }
    }
    Write-Host "Archivos PDF recientes:"; Get-ChildItem "$env:USERPROFILE" -Recurse -Filter *.pdf -ErrorAction SilentlyContinue | Where-Object LastWriteTime -gt (Get-Date).AddMinutes(-10) | Select-Object FullName | Out-String | Write-Host
    Get-ChildItem "$env:ProgramData\Printable\logs" -ErrorAction SilentlyContinue | ForEach-Object { Get-Content $_.FullName -Tail 40 } | Write-Host
    # En el runner de GitHub clawPDF nunca genera el PDF (sin sesión interactiva); en la PC sí.
    # No detiene la prueba para que se comprueben la reinstalación y la desinstalación.
    Write-Warning "Captura de Ctrl+P no confirmada en CI (limitación conocida del runner)"
}
Write-Host "Paso de Ctrl+P terminado"
Get-ChildItem "$Datos\entrada" -Recurse | Format-Table FullName, Length | Out-String | Write-Host

function ClavesCerradas {
    foreach ($r in "$Datos\protegido", "$Datos\protegido\correo.clave") {
        $sids = (Get-Acl $r).GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]).IdentityReference.Value | Sort-Object -Unique
        Write-Host "$r -> $($sids -join ', ')"
        if ($sids | Where-Object { $_ -notin "S-1-5-18", "S-1-5-32-544" }) { return $false }
    }
    return $true
}
Paso "Los estilos y programas de las pantallas llegan"
$Entrada = (Invoke-WebRequest "http://127.0.0.1:8000/primer-uso/" -UseBasicParsing).Content
if ($Entrada -notmatch '/static/css/printable\.css\?v=([\d.]+[\w.-]*)"') { throw "La página no pide los estilos con su versión" }
foreach ($a in @(@("css/printable.css", "text/css"), @("css/editor-cv.css", "text/css"), @("js/editor-cv.js", "text/javascript"))) {
    $r = Invoke-WebRequest "http://127.0.0.1:8000/static/$($a[0])?v=$($Matches[1])" -UseBasicParsing
    if ("$($r.Headers['Content-Type'])" -notlike "$($a[1])*") { throw "$($a[0]) llega como $($r.Headers['Content-Type'])" }
    Write-Host "$($a[0]): $($r.RawContentLength) bytes, $($r.Headers['Content-Type'])"
}

Paso "Solo el sistema y los administradores abren las claves"
Set-Content "$Datos\correo_pendiente.txt" "clave-falsa" -NoNewline
Esperar { Test-Path "$Datos\protegido\correo.clave" } 40 "que el vigilante guarde la clave"
if (-not (ClavesCerradas)) { throw "Cualquier usuario puede abrir las claves" }
# Como quedaba con los instaladores anteriores: la actualización tiene que repararlo.
icacls "$Datos\protegido" /grant "*S-1-5-32-545:(OI)(CI)M" /T /Q | Out-Null
if (ClavesCerradas) { throw "La prueba no reprodujo la carpeta abierta" }

Paso "Actualizar (reinstalar) conserva los datos"
& $Py "$App\app\instalador\prueba_humo.py" datos
Get-ChildItem $Datos -Force | Format-Table Name, Length, LastWriteTime | Out-String | Write-Host
# Como «Actualizar ahora»: con Printable abierto. El instalador lo cierra y lo vuelve a abrir.
Instalar "/ACTUALIZAR=1"
if (-not $Lanzador.HasExited) { throw "La actualización no cerró el Printable viejo" }
Esperar { Responde } 90 "que Printable vuelva solo después de actualizar"
$Estado = Invoke-RestMethod "http://127.0.0.1:8000/actualizar/estado/"
Write-Host "Printable volvió solo con la versión $($Estado.version)"
if ($Setup -notlike "*$($Estado.version).exe") { throw "La versión instalada no coincide con el instalador" }
Get-ChildItem $Datos -Force | Format-Table Name, Length, LastWriteTime | Out-String | Write-Host
& $Py "$App\app\instalador\prueba_humo.py" datos
if ($LASTEXITCODE -ne 0) { throw "Se perdieron los datos al reinstalar" }

if (-not (ClavesCerradas)) { throw "La actualización dejó las claves abiertas" }
if ((Get-Content "$Datos\protegido\correo.clave" -Raw) -ne "clave-falsa") { throw "La actualización perdió la clave" }
$u = (icacls "$Datos\db.sqlite3") -join " "
if ($u -notmatch "Users:.*\(M\)") { throw "Los usuarios ya no pueden escribir en la base: $u" }

Paso "Desinstalar conserva los datos"
$p = Start-Process "$App\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
Start-Sleep 5
if (-not (Test-Path "$Datos\db.sqlite3")) { throw "La desinstalación borró los datos" }
if (Test-Path "$App\app\lanzador.py") { throw "La desinstalación dejó el programa" }
if (Get-Printer -Name "Printable" -ErrorAction SilentlyContinue) { throw "La desinstalación dejó la impresora Printable" }
$pred = (Get-CimInstance Win32_Printer -Filter "Default=True").Name
Write-Host "Predeterminada después de desinstalar: $pred"
if ($pred -eq "Printable") { throw "La desinstalación dejó Printable como predeterminada" }
if (schtasks /Query /TN "Printable\Vigilante" 2>$null) { throw "La desinstalación dejó la tarea del vigilante" }
Write-Host "`nPrueba de instalación: OK"
exit 0  # schtasks /Query devuelve 1 cuando la tarea ya no existe, que es lo esperado
