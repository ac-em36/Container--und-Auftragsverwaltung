$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

try {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw 'Git ist nicht installiert. Bitte Git fuer Windows installieren.'
    }
    $repoUrl = (Read-Host 'Link zum leeren GitHub-Repository eingeben, z. B. https://github.com/NAME/REPOSITORY').Trim()
    $repoMatch = [regex]::Match($repoUrl, '^https://github\.com/([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$')
    if (-not $repoMatch.Success) {
        throw 'Bitte einen HTTPS-Link zu einem GitHub-Repository eingeben.'
    }
    $repoOwner = $repoMatch.Groups[1].Value
    $repoName = $repoMatch.Groups[2].Value -replace '\.git$', ''
    $remoteUrl = "https://github.com/$repoOwner/$repoName.git"
    $projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $projectPython)) {
        $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if (-not $pythonCommand) { throw 'Python wurde nicht gefunden.' }
        $projectPython = $pythonCommand.Source
    }
    & $projectPython (Join-Path $PSScriptRoot 'build_pages.py')
    if ($LASTEXITCODE -ne 0) { throw 'Die Browser-Demos konnten nicht gebaut werden.' }

    if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.git'))) {
        & git init -b main
        if ($LASTEXITCODE -ne 0) { throw 'Das lokale Repository konnte nicht angelegt werden.' }
    }
    $branchName = (& git branch --show-current).Trim()
    if ($branchName -ne 'main') { throw 'Bitte zuerst auf den Branch main wechseln.' }
    $authorName = & git config user.name
    if (-not $authorName) {
        $authorName = Read-Host 'Name fuer deine Git-Commits'
        if (-not $authorName) { throw 'Ein Name ist erforderlich.' }
        & git config user.name $authorName
    }
    $authorEmail = & git config user.email
    if (-not $authorEmail) {
        $authorEmail = Read-Host 'E-Mail fuer deine Git-Commits (auch GitHub-noreply-Adresse moeglich)'
        if (-not $authorEmail) { throw 'Eine E-Mail ist erforderlich.' }
        & git config user.email $authorEmail
    }
    $remotes = @(& git remote)
    if ($remotes -contains 'origin') {
        $currentRemote = (& git remote get-url origin).Trim().TrimEnd('/') -replace '\.git$', ''
        if ($currentRemote -ne "https://github.com/$repoOwner/$repoName") {
            throw 'Das Repository ist bereits mit einem anderen Ziel verbunden. Es wurde nicht veraendert.'
        }
    } else {
        & git remote add origin $remoteUrl
        if ($LASTEXITCODE -ne 0) { throw 'Das GitHub-Ziel konnte nicht gespeichert werden.' }
    }
    & git add -- .
    if ($LASTEXITCODE -ne 0) { throw 'Die Projektdateien konnten nicht vorbereitet werden.' }
    & git diff --cached --quiet
    $diffCode = $LASTEXITCODE
    if ($diffCode -eq 1) {
        & git commit -m 'Prepare container management and automation demos for GitHub Pages'
        if ($LASTEXITCODE -ne 0) { throw 'Der Commit konnte nicht erstellt werden.' }
    } elseif ($diffCode -ne 0) {
        throw 'Die vorgemerkten Dateien konnten nicht geprueft werden.'
    }
    Write-Host 'Jetzt wird zu GitHub hochgeladen. Falls noetig, im Browser bei GitHub anmelden.'
    & git push -u origin main
    if ($LASTEXITCODE -ne 0) { throw 'GitHub hat den Upload nicht angenommen. Bitte die Meldung oben pruefen. Das Ziel sollte ein leeres Repository sein.' }
    Write-Host ''
    Write-Host 'Upload erfolgreich. Als Naechstes auf GitHub:'
    Write-Host 'Settings > Pages > Source: Deploy from a branch'
    Write-Host 'Branch: main, Folder: /docs, danach Save.'
    Write-Host "Nach der Aktivierung lautet die Demo-Adresse: https://$repoOwner.github.io/$repoName/"
    Write-Host 'Die Freischaltung kann einige Minuten dauern.'
} catch {
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
