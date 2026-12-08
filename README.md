# AND5_DRAWIO_to_SVG_Converter

Full description: [docs/README_FULL.md](docs/README_FULL.md).

![Python](https://img.shields.io/badge/python-3.8%2B-%233670A0.svg?style=for-the-badge&logo=python&logoColor=ffdd54)
![draw.io](https://img.shields.io/badge/draw.io-%23F08705.svg?style=for-the-badge&logo=diagramsdotnet&logoColor=white)
![SVG](https://img.shields.io/badge/SVG-%23FFB13B.svg?style=for-the-badge&logo=svg&logoColor=black)
![PowerShell](https://img.shields.io/badge/PowerShell-%235391FE.svg?style=for-the-badge&logo=powershell&logoColor=white)
![Markdown](https://img.shields.io/badge/markdown-%23000000.svg?style=for-the-badge&logo=markdown&logoColor=white)
![Mermaid](https://img.shields.io/badge/Mermaid-%23FF3670.svg?style=for-the-badge&logo=mermaid&logoColor=white)

<hr>

A converter from draw.io diagrams (`.drawio`, `.dio`, `.xml`, plain or compressed) to `.drawio.svg`. The result is one SVG picture that Markdown preview, browsers, GitHub and Azure DevOps show. The full draw.io model stays in the SVG, so draw.io can still edit the file. No draw.io, no network, no extra Python package.

**Status: working.** Version `1.1.0`, self-test 44 of 44 checks passed, also on 4 real draw.io files. Open items: cloud without warning, edge ends at the bounding box, `direction=`, see [Status](docs/README_FULL.md#status).

## 📥 Download

Repository: [github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter](https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter), branch `main`. There is no release yet: download the branch.

[![Download main](https://img.shields.io/badge/Download-main.zip-%23181717.svg?style=for-the-badge&logo=github)](https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter/archive/refs/heads/main.zip)

| Platform | File | Size | Note |
| :--- | :--- | ---: | :--- |
| **Windows**, Linux, macOS | [`main.zip`](https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter/archive/refs/heads/main.zip) | 80 KB | Python 3.8 or later. Script, tests and documentation, no installer |

## Install with PowerShell

Run in a normal PowerShell window. The script downloads the branch `main` to `%LOCALAPPDATA%\AND5_DRAWIO_to_SVG_Converter`, adds the command `mx2svg` to the user `PATH` and runs the self-test.

```powershell
$dir = Join-Path $env:LOCALAPPDATA 'AND5_DRAWIO_to_SVG_Converter'
$zip = Join-Path $env:TEMP 'AND5_DRAWIO_to_SVG_Converter-main.zip'
$tmp = Join-Path $env:TEMP 'AND5_DRAWIO_to_SVG_Converter-main'
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python 3.8 or later is needed: https://www.python.org/downloads/' }

# Download the branch main
Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter/archive/refs/heads/main.zip' -OutFile $zip
Remove-Item -Recurse -Force $tmp, $dir -ErrorAction SilentlyContinue
Expand-Archive -Path $zip -DestinationPath $env:TEMP -Force
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Copy-Item -Recurse -Force (Join-Path $tmp '*') $dir
Remove-Item -Recurse -Force $zip, $tmp

# Command mx2svg
Set-Content -Path (Join-Path $dir 'mx2svg.cmd') -Value '@python -I "%~dp0scripts\mx2svg.py" %*' -Encoding Ascii
$path = [string][Environment]::GetEnvironmentVariable('Path', 'User')
if (($path -split ';') -notcontains $dir) { [Environment]::SetEnvironmentVariable('Path', ($path.TrimEnd(';') + ';' + $dir).TrimStart(';'), 'User') }

# Self-test: the last line must be RESULT: OK
python -I (Join-Path $dir 'tests\run_tests.py')
```

After the install, open a new console window: `mx2svg convert C:\Docs\flow.drawio`.

To update: run the script again. It replaces the folder: a changed `scripts\mx2svg.cfg` is lost.

To remove the program:

```powershell
$dir = Join-Path $env:LOCALAPPDATA 'AND5_DRAWIO_to_SVG_Converter'
Remove-Item -Recurse -Force $dir
$path = ([Environment]::GetEnvironmentVariable('Path', 'User') -split ';' | Where-Object { $_ -and $_ -ne $dir }) -join ';'
[Environment]::SetEnvironmentVariable('Path', $path, 'User')
```

## Install with git

Linux, macOS, or Windows with git:

```powershell
git clone https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter.git
cd AND5_DRAWIO_to_SVG_Converter
python -I tests/run_tests.py                    # last line: RESULT: OK
python -I scripts/mx2svg.py help
```

To update: `git pull`. To remove: delete the folder.

## Result example

```powershell
python -I .\scripts\mx2svg.py convert .\tests\test1.drawio --out .\docs\examples\test1.drawio.svg
# wrote .\docs\examples\test1.drawio.svg  843x537  page 1/1  vertices 19  edges 18
```

| | File | Content |
|---|---|---|
| **INPUT** | [`tests/test1.drawio`](tests/test1.drawio) | draw.io XML, 35.1 KB: 19 icons as `image=data:image/svg+xml,...`, 18 edges |
| **OUTPUT** | [`docs/examples/test1.drawio.svg`](docs/examples/test1.drawio.svg) | SVG picture 843 x 537 px, 19 icons embedded, 0 warnings, exit code `0`. The full input model is in the attribute `content`: draw.io opens and edits the file |

**INPUT**: one icon and one edge of `tests/test1.drawio` (image data and edge style shortened):

```xml
<mxCell id="8--HhbSZYtI3ddgJnD71-1" parent="1" style="shape=image;verticalLabelPosition=bottom;verticalAlign=top;imageAspect=0;aspect=fixed;image=data:image/svg+xml,PHN2ZyB4bWxucz0iaHR0...;labelBackgroundColor=#ffffff;" value="Tape&#xa;Storage" vertex="1">
  <mxGeometry height="48" width="48" x="710" y="508" as="geometry" />
</mxCell>
<mxCell id="8--HhbSZYtI3ddgJnD71-25" edge="1" parent="1" source="8--HhbSZYtI3ddgJnD71-2" target="8--HhbSZYtI3ddgJnD71-12" style="edgeStyle=none;rounded=0;html=1;endArrow=none;endFill=0;">
  <mxGeometry relative="1" as="geometry" />
</mxCell>
```

**OUTPUT**: `docs/examples/test1.drawio.svg`:

![OUTPUT: test1.drawio.svg, network of 19 icons with labels and 18 edges](docs/examples/test1.drawio.svg)

> [!WARNING]
> The full draw.io model is in the attribute `content` of each `.drawio.svg`: **all pages, hidden layers and hidden cells included**. The picture does not show them, but everybody who gets the file can read them. Delete secret content from the diagram before you give the SVG to others.
> Images from a URL or a relative path are not embedded: the picture shows a dashed gray frame. Only images given as `data:` URI are in the SVG.

## Features

- Reads `.drawio`, `.dio`, `.xml` (plain or compressed `<diagram>`), a bare `<mxGraphModel>` and the model in a `.drawio.svg`.
- Keeps the source text unchanged in the attribute `content` of the SVG: draw.io and the VS Code extension "Draw.io Integration" open and edit the result.
- Draws rectangles, ellipses, rhombi, triangles, hexagons, parallelograms, cylinders, notes, swimlanes and tables, with HTML labels and word wrap.
- Draws edges: straight, curved, rounded, orthogonal (Z route), with waypoints, ports, labels and 17 arrow types.
- Embeds images given as `data:` URI. An image from a URL gets a placeholder frame and `WARN`.
- Draws an unknown shape or arrow approximately and prints `WARN`.
- Converts one file, a folder or a folder tree. Never overwrites a file without `--force`. Never changes the input.
- Checks a result: model equal to the source, no edge to a missing cell.
- Writes a log `mx2svg.log`. Optional configuration `mx2svg.cfg`.

## Usage

```powershell
python -I .\scripts\mx2svg.py convert C:\Docs\flow.drawio                            # -> C:\Docs\flow.drawio.svg
python -I .\scripts\mx2svg.py convert C:\Docs\flow.drawio --page 2 --out C:\Docs\p2.drawio.svg
python -I .\scripts\mx2svg.py convert C:\Docs\diagrams --recursive                   # every file of a folder tree
python -I .\scripts\mx2svg.py check C:\Docs\flow.drawio.svg --source C:\Docs\flow.drawio
```

| Exit code | Meaning |
|---|---|
| `0` | All files written. |
| `1` | Wrong use (arguments). |
| `2` | Input file or folder not found, or no input file in the folder. |
| `3` | At least one file failed or was skipped, or `check` found a problem. |
| `4` | All files written, some with `WARN`. |
| `99` | Unexpected error. |

| Parameter (`scripts\mx2svg.cfg`) | Purpose |
|---|---|
| `DEBUG_INFO` | `1`: write `DEBUG` lines to the log. Default `0`. |
| `LOG_PATH` | Log file, or a folder for `mx2svg.log`. Empty: the folder of `mx2svg.py`. |

After [Install with PowerShell](#install-with-powershell) the command is shorter: `mx2svg convert C:\Docs\flow.drawio`.

All options: [docs/README_FULL.md](docs/README_FULL.md#run).

## Tech stack

- Python 3.8 or later, standard library only (`xml.etree.ElementTree`, `zlib`, `base64`, `urllib.parse`, `html`).
- One script: `python -I` does not load a second module from the script folder.
- Code style: `CodeStyles\CSharp_code_style_EN.md`, adapted to Python (prefix `D2S_`, `gl_`, `p_`, type hints).

## Program structure

Diagrams of the modules, data model, input model, life cycle, conversion of a file and shape choice: [docs/README_FULL.md](docs/README_FULL.md#diagrams).

## License

MIT License. Copyright (c) 2026 Andrey Naralchuk. See [LICENSE](LICENSE).

The MIT License covers the source code, the test diagrams and the documentation of this project. The tool uses only the Python standard library (PSF License). It does not contain or start draw.io.
