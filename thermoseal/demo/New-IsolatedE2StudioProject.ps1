[CmdletBinding()]
param([Parameter(Mandatory)][string] $ProjectDirectory)

$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath($ProjectDirectory)
if (Test-Path -LiteralPath $project) { throw 'Choose a new project directory.' }
$eclipse = Join-Path $env:LOCALAPPDATA 'Programs/Renesas/RA/e2studio_v2026-07_fsp_v6.6.0/eclipse'
$make = @(Get-ChildItem (Join-Path $eclipse 'plugins/com.renesas.ide.exttools.gnumake.win32.x86_64_*/mk/make.exe') -File)
if ($make.Count -ne 1) { throw 'Expected one GNU Make bundled with the pinned e2 studio installation.' }

$name = 'thermoseal_demo_pair'
$utf8 = [Text.UTF8Encoding]::new($false)
New-Item -ItemType Directory -Path $project | Out-Null

# The standard CDT Makefile project delegates compilation to the pinned Arm
# build script and does not inherit the retired FSP project metadata.
$makePath = [Security.SecurityElement]::Escape($make[0].FullName.Replace('\','/'))
$cdt = @'
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<?fileVersion 4.0.0?>
<cproject storage_type_id="org.eclipse.cdt.core.XmlProjectDescriptionStorage">
  <storageModule moduleId="org.eclipse.cdt.core.settings">
    <cconfiguration id="cdt.managedbuild.config.gnu.exe.debug.thermoseal">
      <storageModule buildSystemId="org.eclipse.cdt.managedbuilder.core.configurationDataProvider" id="cdt.managedbuild.config.gnu.exe.debug.thermoseal" moduleId="org.eclipse.cdt.core.settings" name="Debug"/>
      <storageModule moduleId="cdtBuildSystem" version="4.0.0">
        <configuration artifactName="thermoseal_demo_pair" id="cdt.managedbuild.config.gnu.exe.debug.thermoseal" name="Debug" parent="cdt.managedbuild.config.gnu.exe.debug">
          <folderInfo id="cdt.managedbuild.config.gnu.exe.debug.thermoseal." name="/" resourcePath="">
            <toolChain id="cdt.managedbuild.toolchain.gnu.exe.debug.thermoseal" name="GNU Makefile" superClass="cdt.managedbuild.toolchain.gnu.exe.debug">
              <builder arguments="-r" buildPath="${workspace_loc:/thermoseal_demo_pair}" cleanBuildTarget="clean" command="MAKE_PATH" id="cdt.managedbuild.target.gnu.builder.exe.debug.thermoseal" incrementalBuildTarget="all" managedBuildOn="false" name="GNU Make Builder" parallelBuildOn="false" superClass="cdt.managedbuild.target.gnu.builder.exe.debug"/>
            </toolChain>
          </folderInfo>
        </configuration>
      </storageModule>
    </cconfiguration>
  </storageModule>
</cproject>
'@
[IO.File]::WriteAllText((Join-Path $project '.cproject'), $cdt.Replace('MAKE_PATH', $makePath), $utf8)

$demoPath = [Security.SecurityElement]::Escape($PSScriptRoot.Replace('\','/'))
$firmwarePath = (Resolve-Path (Join-Path $PSScriptRoot '../firmware')).Path
$firmwarePath = [Security.SecurityElement]::Escape($firmwarePath.Replace('\','/'))
$description = @"
<?xml version="1.0" encoding="UTF-8"?>
<projectDescription>
  <name>$name</name>
  <comment>ThermoSeal paired Secure and Non-Secure demo</comment>
  <projects/>
  <buildSpec>
    <buildCommand>
      <name>org.eclipse.cdt.managedbuilder.core.genmakebuilder</name>
      <triggers>clean,full,incremental,</triggers>
      <arguments/>
    </buildCommand>
  </buildSpec>
  <natures>
    <nature>org.eclipse.cdt.core.cnature</nature>
    <nature>org.eclipse.cdt.managedbuilder.core.managedBuildNature</nature>
  </natures>
  <linkedResources>
    <link><name>Demo Sources</name><type>2</type><location>$demoPath</location></link>
    <link><name>Portable Firmware</name><type>2</type><location>$firmwarePath</location></link>
  </linkedResources>
</projectDescription>
"@
[IO.File]::WriteAllText((Join-Path $project '.project'), $description, $utf8)

$makefile = @'
.PHONY: all clean
all:
	powershell.exe -NoProfile -ExecutionPolicy Bypass -File Build-Pair.ps1
clean:
	@echo Previous build outputs are retained. Build writes a fresh pair.
'@
[IO.File]::WriteAllText((Join-Path $project 'Makefile'), $makefile + [Environment]::NewLine, $utf8)

$original = $PSScriptRoot.Replace("'", "''")
$buildScript = @'
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Utility/Microsoft.PowerShell.Utility.psd1')
$output = Join-Path $PSScriptRoot ('build/' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-' + $PID)
& '__DEMO_PATH__/Build-IsolatedDemo.ps1' -OutputDirectory $output
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'latest-build.txt'), $output + [Environment]::NewLine)
Write-Host "Built paired Secure and Non-Secure artifacts in $output"
'@
[IO.File]::WriteAllText((Join-Path $project 'Build-Pair.ps1'), $buildScript.Replace('__DEMO_PATH__', $original), $utf8)
Write-Host "Created CDT project $name in $project"
