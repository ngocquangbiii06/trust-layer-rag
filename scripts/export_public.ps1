# Build the public copy of the project: an allowlist of files, no internal notes or holdouts, its own git history.
# Run from the project root:  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_public.ps1
# The script copies and scans; it never pushes. Committing and publishing stay manual steps.
param(
    [string]$Dest = "",
    [string]$Source = ""
)

$ErrorActionPreference = "Stop"

function Resolve-NormalizedPath {
    param([Parameter(Mandatory = $true)][string]$PathValue)
    $full = if ([IO.Path]::IsPathRooted($PathValue)) {
        [IO.Path]::GetFullPath($PathValue)
    } else {
        [IO.Path]::GetFullPath((Join-Path $PWD.ProviderPath $PathValue))
    }
    $pathRoot = [IO.Path]::GetPathRoot($full)
    if ($full.Length -gt $pathRoot.Length) {
        return $full.TrimEnd('\', '/')
    }
    return $full
}

function Test-IsReparsePoint {
    param([Parameter(Mandatory = $true)][string]$PathValue)
    try {
        $attrs = [IO.File]::GetAttributes($PathValue)
        return (($attrs -band [IO.FileAttributes]::ReparsePoint) -ne 0)
    } catch [IO.FileNotFoundException], [IO.DirectoryNotFoundException] {
        return $false
    }
}

function Assert-NoReparseInAncestors {
    param([Parameter(Mandatory = $true)][string]$PathValue)
    $full = Resolve-NormalizedPath $PathValue
    $pathRoot = [IO.Path]::GetPathRoot($full)
    if ($pathRoot -and (Test-IsReparsePoint $pathRoot)) {
        throw "Refusing to export: reparse point detected at '$pathRoot'."
    }
    $remainder = $full.Substring($pathRoot.Length).TrimStart('\', '/')
    if (-not $remainder) {
        return
    }
    $current = $pathRoot
    foreach ($segment in ($remainder -split '[\\/]+')) {
        if (-not $segment) { continue }
        $current = Join-Path $current $segment
        if (Test-IsReparsePoint $current) {
            throw "Refusing to export: reparse point detected at '$current'."
        }
    }
}

function Assert-NoReparseInRelativePath {
    param(
        [Parameter(Mandatory = $true)][string]$BaseDir,
        [Parameter(Mandatory = $true)][string]$RelativePath
    )
    $current = $BaseDir
    foreach ($segment in ($RelativePath -split '[\\/]+')) {
        if (-not $segment) { continue }
        $current = Join-Path $current $segment
        if (Test-IsReparsePoint $current) {
            throw "Refusing to export: reparse point detected at '$current'."
        }
    }
}

function Assert-NoReparseInTree {
    param(
        [Parameter(Mandatory = $true)][string]$StartDir,
        [string[]]$ExcludedDirNames = @()
    )
    if (Test-IsReparsePoint $StartDir) {
        throw "Refusing to export: reparse point detected at '$StartDir'."
    }
    $queue = New-Object 'System.Collections.Generic.Queue[string]'
    $queue.Enqueue($StartDir)
    while ($queue.Count -gt 0) {
        $current = $queue.Dequeue()
        foreach ($entry in (Get-ChildItem -LiteralPath $current -Force)) {
            $isDir = (($entry.Attributes -band [IO.FileAttributes]::Directory) -ne 0)
            if ($isDir -and ($ExcludedDirNames -contains $entry.Name)) {
                continue
            }
            if (($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Refusing to export: reparse point detected at '$($entry.FullName)'."
            }
            if ($isDir) {
                $queue.Enqueue($entry.FullName)
            }
        }
    }
}

$root = if ($Source) {
    Resolve-NormalizedPath $Source
} else {
    Resolve-NormalizedPath (Split-Path $PSScriptRoot -Parent)
}
Assert-NoReparseInAncestors -PathValue $root
if (-not (Test-Path -LiteralPath $root -PathType Container)) {
    throw "Source directory does not exist: '$root'."
}

if (-not $Dest) {
    $Dest = Join-Path (Split-Path $root -Parent) "trust-layer-rag-public-staging"
}
$Dest = Resolve-NormalizedPath $Dest

# Path-safety checks BEFORE staging, deleting, or copying anything.
$destLeaf = Split-Path -Path $Dest -Leaf
if (-not ($destLeaf -cmatch '-public-staging$')) {
    throw "Refusing to export to '$Dest': leaf folder name must end with -public-staging."
}

$sep = [IO.Path]::DirectorySeparatorChar
$rootLower = $root.ToLowerInvariant()
$destLower = $Dest.ToLowerInvariant()
$rootPrefix = if ($rootLower.EndsWith($sep)) { $rootLower } else { $rootLower + $sep }
$destPrefix = if ($destLower.EndsWith($sep)) { $destLower } else { $destLower + $sep }
if (($destLower -eq $rootLower) -or $destLower.StartsWith($rootPrefix) -or $rootLower.StartsWith($destPrefix)) {
    throw "Refusing to export to '$Dest': destination must not equal, be inside, or contain source '$root'."
}

Assert-NoReparseInAncestors -PathValue $Dest
if (Test-Path -LiteralPath $Dest -PathType Leaf) {
    throw "Refusing to export to '$Dest': destination exists as a file."
}
if (Test-Path -LiteralPath $Dest -PathType Container) {
    Assert-NoReparseInTree -StartDir $Dest -ExcludedDirNames @()
}

# Allowlist specification.
$commonSkipDirs = @(".git", "__pycache__", ".pytest_cache", ".ruff_cache")
$commonSkipFiles = @("*.pyc", ".env", ".env.*")
$evalSkipDirs = @(".git", "__pycache__", ".pytest_cache", ".ruff_cache", "llm_cache_L3", "grading", "judge_cache")
$evalSkipFiles = @("*.pyc", ".env", ".env.*", "ci_*.md", "legal_test.jsonl", "TEST_RUNS.log", "*_L3*.md", "live_errors_*.md")

$allowDirs = @("app", "tests", "data\docs", "data\legal", "pipeline", "scripts", "eval", "docs\assets\app")
$allowFiles = @(
    "README.md",
    "Dockerfile",
    ".dockerignore",
    ".gitignore",
    ".gitattributes",
    "pyproject.toml",
    "requirements.txt",
    ".github\workflows\ci.yml",
    "compose.yaml",
    ".env.example"
)

# Validate allowlisted sources and reject any reparse points before staging.
foreach ($dir in $allowDirs) {
    Assert-NoReparseInRelativePath -BaseDir $root -RelativePath $dir
    $srcDir = Join-Path $root $dir
    if (-not (Test-Path -LiteralPath $srcDir -PathType Container)) {
        throw "Required source directory missing: '$srcDir'."
    }
    $dirExcludes = if ($dir -eq "eval") { $evalSkipDirs } else { $commonSkipDirs }
    Assert-NoReparseInTree -StartDir $srcDir -ExcludedDirNames $dirExcludes
}
foreach ($file in $allowFiles) {
    Assert-NoReparseInRelativePath -BaseDir $root -RelativePath $file
    $srcFile = Join-Path $root $file
    if (-not (Test-Path -LiteralPath $srcFile -PathType Leaf)) {
        throw "Required source file missing: '$srcFile'."
    }
}

$tempStage = Join-Path ([IO.Path]::GetTempPath()) ("rag-export-" + [guid]::NewGuid().ToString("N"))
try {
    $tempStage = (New-Item -ItemType Directory -Force -Path $tempStage).FullName.TrimEnd('\', '/')

    # Copy allowlisted directories into private staging.
    foreach ($dir in $allowDirs) {
        $srcDir = Join-Path $root $dir
        $stageDir = Join-Path $tempStage $dir
        $dirExcludes = if ($dir -eq "eval") { $evalSkipDirs } else { $commonSkipDirs }
        $fileExcludes = if ($dir -eq "eval") { $evalSkipFiles } else { $commonSkipFiles }
        $roboArgs = @($srcDir, $stageDir, "/E", "/XJ", "/XD") + $dirExcludes + @("/XF") + $fileExcludes + @("/NFL", "/NDL", "/NJH", "/NJS", "/NP")
        & robocopy @roboArgs | Out-Null
        if ($LASTEXITCODE -ge 8) {
            throw "robocopy failed for $dir (exit $LASTEXITCODE)"
        }
    }

    # Copy allowlisted single files into private staging (includes root .env.example).
    foreach ($file in $allowFiles) {
        $srcFile = Join-Path $root $file
        $target = Join-Path $tempStage $file
        New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
        Copy-Item -LiteralPath $srcFile -Destination $target -Force
    }

    # Structural assertions on staged export before touching destination.
    if (-not (Test-Path -LiteralPath (Join-Path $tempStage "eval\frozen_config.json") -PathType Leaf)) {
        throw "Export verification failed: eval\frozen_config.json is missing from staged export."
    }

    $internalNames = @(
        ("A" + "GENTS.md"),
        ("C" + "LAUDE.md"),
        ("P" + "LAN.md"),
        ("D" + "ECISIONS.md"),
        ("W" + "ALKTHROUGH.md")
    )
    $forbiddenRelPaths = @(
        "eval\legal_test.jsonl",
        "eval\llm_cache_L3",
        "eval\results\TEST_RUNS.log",
        "reviews",
        "tmp",
        "output",
        ".git",
        ".env"
    ) + $internalNames

    foreach ($rel in $forbiddenRelPaths) {
        $candidate = Join-Path $tempStage $rel
        if (Test-Path -LiteralPath $candidate) {
            throw "Export verification failed: forbidden path present at '$rel'."
        }
    }

    # docs\ stays internal except the README screenshots in docs\assets\app.
    $stagedDocs = Join-Path $tempStage "docs"
    $allowedDocsPrefix = (Join-Path $stagedDocs "assets\app") + [IO.Path]::DirectorySeparatorChar
    $docsLeaks = @(
        Get-ChildItem -LiteralPath $stagedDocs -Recurse -File -Force |
            Where-Object { -not $_.FullName.StartsWith($allowedDocsPrefix, [StringComparison]::OrdinalIgnoreCase) }
    )
    if ($docsLeaks.Count -gt 0) {
        $firstDocsLeak = $docsLeaks[0].FullName.Substring($tempStage.Length).TrimStart('\', '/')
        throw "Export verification failed: forbidden path present at '$firstDocsLeak'."
    }

    $forbiddenAnywhere = @(".git", "legal_test.jsonl", "llm_cache_L3", "TEST_RUNS.log", ".env") + $internalNames
    $leakedPaths = @(
        Get-ChildItem -LiteralPath $tempStage -Recurse -Force |
            Where-Object {
                $relPath = $_.FullName.Substring($tempStage.Length).TrimStart('\', '/')
                ($forbiddenAnywhere -contains $_.Name) -or
                ($_.Name -like ".env.*" -and ($_.PSIsContainer -or $relPath -cne ".env.example"))
            }
    )
    if ($leakedPaths.Count -gt 0) {
        $firstLeak = $leakedPaths[0].FullName.Substring($tempStage.Length).TrimStart('\', '/')
        throw "Export verification failed: forbidden artifact present at '$firstLeak'."
    }

    # Scan every staged file without silencing errors. Patterns use character classes to avoid self-matching.
    $patterns = @(
        'gsk_[A-Za-z0-9_-]{10,}',
        'sk-[A-Za-z0-9_-]{20,}',
        'Bearer [A-Za-z0-9._-]{20,}',
        'api[_-]?key\s*[:=]\s*["''][A-Za-z0-9_-]{16,}',
        'C:\\[U]sers',
        '[A]dmin\\',
        '@[g]mail',
        '[n]gocquang',
        '[o]riicy',
        '[T]OEIC',
        '\b[G]PA\b',
        '[H]ANDOFF',
        '[D]ECISIONS\.md',
        '[P]LAN\.md',
        '[W]ALKTHROUGH',
        '[A]GENTS\.md',
        '[C]LAUDE\.md'
    )
    $stageFiles = @(Get-ChildItem -LiteralPath $tempStage -Recurse -File -Force)
    $hits = New-Object 'System.Collections.Generic.List[object]'
    foreach ($file in $stageFiles) {
        foreach ($hit in (Select-String -LiteralPath $file.FullName -Pattern $patterns -CaseSensitive -ErrorAction Stop)) {
            if ($null -ne $hit) {
                $hits.Add($hit)
            }
        }
    }
    if ($hits.Count -gt 0) {
        Write-Output ("Scan found {0} suspicious line(s):" -f $hits.Count)
        $hits | Select-Object -First 30 | ForEach-Object {
            $relPath = $_.Path.Substring($tempStage.Length).TrimStart('\', '/')
            "{0}:{1}" -f $relPath, $_.LineNumber
        } | Write-Output
        throw ("Scan found {0} suspicious line(s). Fix them in the project and export again." -f $hits.Count)
    }

    # Publish verified staging tree to destination only after all assertions and scans pass.
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    # Empty the destination but keep its .git, so the public history survives re-exports.
    Get-ChildItem -LiteralPath $Dest -Force | Where-Object { $_.Name -ne ".git" } | ForEach-Object {
        if (($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Refusing to remove reparse point inside destination: '$($_.FullName)'."
        }
        Remove-Item -LiteralPath $_.FullName -Recurse -Force -Confirm:$false
    }

    $publishArgs = @($tempStage, $Dest, "/E", "/XJ", "/NFL", "/NDL", "/NJH", "/NJS", "/NP")
    & robocopy @publishArgs | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed publishing staged export to '$Dest' (exit $LASTEXITCODE)"
    }

    $count = $stageFiles.Count
    $bytes = ($stageFiles | Measure-Object Length -Sum).Sum
    if ($null -eq $bytes) { $bytes = 0 }
    "Exported $count files, $([math]::Round($bytes / 1MB, 2)) MB, to $Dest. Scan clean."
} finally {
    if (Test-Path -LiteralPath $tempStage) {
        Remove-Item -LiteralPath $tempStage -Recurse -Force -Confirm:$false
    }
}
