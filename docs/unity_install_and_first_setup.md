# Unity Install And First Setup

## Current Recommendation

Use:

- Unity Hub
- Unity 6.3 LTS
- a new Unity project for the presentation viewer

Why:

- Unity's official release overview recommends the latest LTS for stable production work
- the current latest LTS is Unity 6.3 LTS

This recommendation is based on the official Unity release overview and LTS guidance.

## What I Tried Here

I attempted to install Unity Hub with Chocolatey from this environment.
That failed because this shell does not have the required administrator access to write into the default Chocolatey locations.

So you need to run the install step from an elevated PowerShell window.

## Install Unity Hub

Open PowerShell as Administrator and run:

```powershell
choco install unity-hub --yes
```

If Chocolatey reports a stale lock file like:

```text
C:\ProgramData\chocolatey\lib\<hash>
```

remove that lock file and retry:

```powershell
Remove-Item 'C:\ProgramData\chocolatey\lib\<hash>' -Force
choco install unity-hub --yes
```

## Launch Unity Hub

After install, either open Unity Hub from the Start menu or run:

```powershell
Start-Process "$env:ProgramFiles\Unity Hub\Unity Hub.exe"
```

When Hub opens for the first time:

1. sign in with your Unity ID
2. accept any firewall/file access prompts

Unity's official docs indicate that Hub requires sign-in for normal editor installation and management.

## Install The Editor

Inside Unity Hub:

1. go to `Installs`
2. choose `Install Editor`
3. select `Unity 6.3 LTS`
4. install the Windows editor

Recommended initial modules:

- Windows Build Support (IL2CPP)

Inference:

- I recommend `3D (URP)` as the starting template for the viewer project because it gives a better modern baseline than the built-in renderer while staying lighter than HDRP.

## Create The Project

In Unity Hub:

1. go to `Projects`
2. choose `New Project`
3. choose template `3D (URP)`
4. set the project path to:

```text
C:\Users\Dell\IdeaProjects\untitled\src\flood_evac\visualization\unity_project
```

5. create the project

After Unity opens the new project once, close the editor.

## Copy The Repo Scaffold Into The New Project

From the repo root, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\src\flood_evac\visualization\unity_viewer\setup_unity_project.ps1 -ProjectRoot .\src\flood_evac\visualization\unity_project
```

This copies the version-controlled Unity bootstrap scripts into the new Unity project.
If Unity Hub creates the actual project one level deeper, pass that real project root instead.

## Open The Project And Wire The Bootstrap

Reopen the Unity project from Hub.

Then:

1. create an empty GameObject in the scene
2. name it `PresentationBootstrap`
3. add the `PresentationBootstrap` MonoBehaviour
4. make sure this file exists:

```text
Assets\StreamingAssets\presentation_manifest_path.txt
```

5. press Play

Expected first result:

- Unity logs that it loaded:
  - the presentation manifest
  - the scene manifest
  - road bindings
  - node bindings
  - the replay manifest

At this stage, the bootstrap is only validating the data handoff.
It is not yet rendering the final scene.

## Current Commands In This Repo

If you need to recreate the pipeline inputs first:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli demo-viewer --headless --quit-after 1

$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli init-scene-bundle --bundle outputs/replay/run_20260411_115106

$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli init-presentation-bundle --replay-bundle outputs/replay/run_20260411_115106 --scene-bundle outputs/scenes/visualization_demo_scene
```

## Sources

- Unity Hub install docs: https://docs.unity3d.com/hub/manual/InstallHub.html
- Unity project management docs: https://docs.unity3d.com/hub/manual/Projects.html
- Unity release overview: https://unity.com/releases/release-overview
- Unity LTS guidance: https://support.unity.com/hc/en-us/articles/4403332003348-What-is-a-Unity-LTS-Long-Term-Support-version-and-what-can-I-expect-from-it
