# AND5_DRAWIO_to_SVG_Converter - full description

Short version: [README.md](../README.md).

![Python](https://img.shields.io/badge/python-3.8%2B-%233670A0.svg?style=for-the-badge&logo=python&logoColor=ffdd54)
![draw.io](https://img.shields.io/badge/draw.io-%23F08705.svg?style=for-the-badge&logo=diagramsdotnet&logoColor=white)
![SVG](https://img.shields.io/badge/SVG-%23FFB13B.svg?style=for-the-badge&logo=svg&logoColor=black)
![PowerShell](https://img.shields.io/badge/PowerShell-%235391FE.svg?style=for-the-badge&logo=powershell&logoColor=white)
![Markdown](https://img.shields.io/badge/markdown-%23000000.svg?style=for-the-badge&logo=markdown&logoColor=white)
![Mermaid](https://img.shields.io/badge/Mermaid-%23FF3670.svg?style=for-the-badge&logo=mermaid&logoColor=white)

<hr>

A converter from draw.io diagrams (`.drawio`, `.dio`, `.xml`, plain or compressed) to `.drawio.svg`. The result is one SVG picture that Markdown preview, browsers, GitHub and Azure DevOps show. The full draw.io model stays in the SVG, so draw.io can still edit the file. No draw.io, no network, no extra Python package.

---

## Contents

1. [What the program does](#what-the-program-does)
2. [Result example](#result-example)
3. [Tech stack](#tech-stack)
4. [Input format](#input-format)
5. [What is converted](#what-is-converted)
6. [Configuration and log](#configuration-and-log)
7. [Repository layout](#repository-layout)
8. [Diagrams](#diagrams)
9. [Install](#install)
10. [Run](#run)
11. [Known limits](#known-limits)
12. [Status](#status)

---

## What the program does

- Reads a draw.io file: `.drawio`, `.dio`, `.xml`, plain or compressed (`deflate` + `base64` + URL coding), a bare `<mxGraphModel>`, or the model in a `.drawio.svg`.
- Draws one page (`--page`, default `1`) as SVG: shapes, labels, edges, arrows.
- Puts the full source text unchanged into the attribute `content` of the SVG. All pages stay in the model.
- Embeds images given as `data:` URI as `<image>`.
- Prints `WARN` for each feature that it draws approximately (unknown shape, unknown arrow, image from a URL, edge without ends).
- Converts one file, every file of a folder, or a folder tree (`--recursive`). A damaged file does not stop a folder run.
- Never overwrites an existing output without `--force`. Never changes the input file.
- `check`: the model is readable, every edge end exists, the embedded model is equal to the source (`--source`).
- Writes the log `mx2svg.log` (appended).

---

## Result example

`tests\sample_shapes.drawio` (8 vertices, 4 edges) converted to `.drawio.svg` and shown in Microsoft Edge:

![Result example: ellipse, rhombus, note, cloud, swimlane, hexagon and 4 edges](Result_Example.png)

---

## Tech stack

| Layer | Solution |
|---|---|
| Language | Python 3.8 or later, standard library only |
| XML | `xml.etree.ElementTree`: reads the model and checks that the output is well-formed |
| Compressed pages | `base64` → `zlib` (raw deflate) → `urllib.parse.unquote` |
| SVG | Text output: `<rect>`, `<ellipse>`, `<polygon>`, `<path>`, `<text>`/`<tspan>`, `<image>`, `<marker>`, `<clipPath>` |
| Text width | Estimate: 0.56 x font size per character, line height 1.2 x font size |
| Start | `python -I` (isolated mode): no environment variables, no modules from the current folder |

---

## Input format

The page is a `<diagram>`, plain (`<mxGraphModel>` inside) or compressed (text inside).

| Tag | Where | Purpose |
|---|---|---|
| `<mxfile>` | root | One per file. A bare `<mxGraphModel>` is wrapped into `<mxfile><diagram>` |
| `<diagram>` | in `<mxfile>` | One page. `--page N` selects the picture |
| `<mxGraphModel>` | in `<diagram>` | Page model. Attribute `background`: page color |
| `<mxCell>` | in `<root>` | Vertex (`vertex="1"`), edge (`edge="1"`), layer (parent `0`) or root (`id="0"`) |
| `<UserObject>`, `<object>` | in `<root>` | Cell with own attributes. Label: attribute `label`. `placeholders="1"`: `%name%` → attribute `name` of the cell, else of the nearest parent |
| `<mxGeometry>` | in `<mxCell>` | `x`, `y`, `width`, `height`, `relative`. Relative to the parent vertex |
| `<mxPoint>` | in `<mxGeometry>` | `as="sourcePoint"`, `as="targetPoint"`, `as="offset"` |
| `<Array as="points">` | in `<mxGeometry>` | Waypoints of an edge |

```xml
<mxfile>
	<diagram id="p1" name="Page-1">
		<mxGraphModel>
			<root>
				<mxCell id="0"/>
				<mxCell id="1" parent="0"/>
				<mxCell id="a" value="Start" style="ellipse;fillColor=#DCFCE7;" vertex="1" parent="1">
					<mxGeometry x="40" y="40" width="120" height="60" as="geometry"/>
				</mxCell>
				<mxCell id="e1" style="edgeStyle=orthogonalEdgeStyle;" edge="1" parent="1" source="a" target="b">
					<mxGeometry relative="1" as="geometry"/>
				</mxCell>
			</root>
		</mxGraphModel>
	</diagram>
</mxfile>
```

---

## What is converted

| Input | Output |
|---|---|
| Rectangle, `text`, `group` | `<rect>`. `rounded=1`: `arcSize` in percent of the short side, `absoluteArcSize=1`: in px |
| `ellipse`, `rhombus`, `triangle`, `hexagon`, `parallelogram` | `<ellipse>`, `<polygon>`. `size` and `fixedSize` for hexagon and parallelogram |
| `cylinder`, `cylinder3`, `datastore` | `<path>` with arcs. `boundedLbl=1`: the label stays between the arcs |
| `note` | `<path>` with a folded corner |
| `swimlane`, tables | Body fill `swimlaneFillColor`, header of `startSize` px, frame. `horizontal=0`: header on the left, label turned by -90° |
| Other shape | `<rect>` + `WARN shape '...' drawn as a rectangle` |
| `rotation`, `opacity`, `dashed`, `dashPattern`, style `visible=0`, attribute `visible="0"` (hidden layer) | `transform="rotate(...)"`, `opacity`, `stroke-dasharray`. A hidden cell or layer and its children are not drawn |
| Style values in SVG attributes | Colors only with the characters `#`, letters, digits, `( ) , . % -` and space, else the default color. `dashPattern`: only numbers and spaces. A value like `red" onload="...` cannot add an attribute |
| HTML label (`html=1`) | Lines at `br`, `div`, `p`, `li`, `h1`..`h4`, `tr`. Format: `b`, `i`, `u`, `font color`, CSS `font-size`, `font-weight`, `font-style`, `color`, `margin-top`, `white-space:nowrap`. `li` gets a bullet |
| Label position | `align`, `verticalAlign`, `spacing*`, `labelPosition`, `verticalLabelPosition`, `labelBackgroundColor`. `whiteSpace=wrap`: word wrap |
| Edge | Straight, `curved=1`, `rounded=1`. Waypoints, `exitX`/`exitY`, `entryX`/`entryY`, `sourcePoint`, `targetPoint` |
| `orthogonalEdgeStyle`, `elbowEdgeStyle`, `entityRelationEdgeStyle` | Without waypoints: Z route between the shapes. With waypoints: a corner between two points |
| Edge label | Middle of the path, child cell `edgeLabel` at its relative x, `offset`, `rotation`. `edgeLabel` gets a white background |
| Arrows | `classic`, `block`, `open` (also `Thin`), `diamond`, `diamondThin`, `oval`, `dash`, `cross`, `ERmandOne`, `ERone`, `ERmany`, `ERoneToMany`, `ERzeroToMany`, `ERzeroToOne`, `startFill`, `endFill`. Unknown arrow: `classic` + `WARN` |
| Image (`shape=image`, style `image;...`) with `image=data:<type>,<data>` | `<image href="data:...;base64,...">`, aspect ratio kept (`imageAspect=0`: stretched). Types: PNG, JPEG, GIF, SVG, WebP, BMP |
| Image from a URL or a path | Dashed gray frame + `WARN images are not embedded (cell <id>)` |
| `math=1` (LaTeX) | Shown as source text |

---

## Configuration and log

| Parameter (`scripts\mx2svg.cfg`) | Purpose |
|---|---|
| `DEBUG_INFO` | `1`, `true`, `yes` or `on`: write `DEBUG` lines. Default `0` |
| `LOG_PATH` | Log file, or a folder for `mx2svg.log`. Empty: the folder of `mx2svg.py` |

- The cfg is searched in the folder of `mx2svg.py`, then in its parent folder. A missing cfg is not an error.
- Log line: `<date> <time> === mx2svg <level> <text>`, levels `INFO`, `DEBUG`, `ERROR`. Lines are appended.
- If the log is not writable, the line goes to `%TEMP%\mx2svg_error.log` with the reason.

```
2026-12-08 23:26:45 === mx2svg INFO mx2svg v1.1.0 (file time 2026-12-08 23:25:28)
2026-12-08 23:26:45 === mx2svg INFO Command line: convert C:\Docs\flow.drawio
2026-12-08 23:26:45 === mx2svg INFO Written: C:\Docs\flow.drawio -> C:\Docs\flow.drawio.svg, 760 x 300 px, page 1/1, warnings 0
2026-12-08 23:26:45 === mx2svg INFO Command convert finished, return code 0
```

---

## Repository layout

```
AND5_DRAWIO_to_SVG_Converter\
├── README.md                        short description
├── LICENSE                          MIT License
├── docs\
│   ├── README_FULL.md               full description (this file)
│   ├── Result_Example.png           screenshot of a converted diagram
│   └── examples\
│       └── test1.drawio.svg         OUTPUT of tests\test1.drawio, shown in README.md
├── scripts\
│   ├── mx2svg.py                    converter: commands convert, check, help
│   └── mx2svg.cfg                   optional configuration: DEBUG_INFO, LOG_PATH
└── tests\
    ├── run_tests.py                 self-test, 44 checks, writes only into a temporary folder
    ├── DB_example.drawio            15 tables, 21 orthogonal edges
    ├── Network_Architecture_example.drawio   images from a path, placeholders
    ├── mindmap.drawio               mind map, curved edges, images from a URL
    ├── test1.drawio                 19 images as data:image/svg+xml, 18 edges
    ├── sample_shapes.drawio         8 vertices, 4 edges
    ├── features_rich.drawio         2 pages: HTML labels, placeholders, tables, arrows
    └── limits_probe.drawio          hidden layer, unsafe style value, direction, self-loop
```

---

## Diagrams

### 1. Modules

```mermaid
flowchart LR
    IN[(input .drawio)]
    CFG[/mx2svg.cfg/]
    OUT[(output .drawio.svg)]
    LOG[(mx2svg.log)]

    subgraph PY [mx2svg.py]
        direction LR
        PRG[D2S_Program<br>command line, cfg, log]
        CNV[D2S_Converter<br>convert]
        CHK[D2S_Checker<br>check]
        SRC[D2S_Source<br>read, decode]
        MOD[D2S_Model<br>cells, styles]
        REN[D2S_Renderer<br>page, vertices]
        EDG[D2S_Edges<br>routes, arrows]
        LBL[D2S_Labels<br>text]
    end

    CFG --> PRG
    PRG --> CNV
    PRG --> CHK
    PRG --> LOG
    CNV --> SRC
    CHK --> SRC
    IN --> SRC
    SRC --> MOD
    CNV --> REN
    REN --> EDG
    REN --> LBL
    EDG --> LBL
    CNV --> OUT

    classDef core fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef data fill:#FEF3C7,stroke:#D97706,color:#422006
    classDef render fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef ext fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
    class PRG,CNV,CHK core
    class SRC,MOD,IN,CFG data
    class REN,EDG,LBL render
    class OUT,LOG ext
    style PY fill:#F8FAFC,stroke:#64748B
```

### 2. Input model

```mermaid
erDiagram
    MXFILE:::blue ||--|{ DIAGRAM : contains
    DIAGRAM:::blue ||--|| MXGRAPHMODEL : "plain or compressed"
    MXGRAPHMODEL:::green ||--|{ MXCELL : root
    USEROBJECT:::yellow ||--|| MXCELL : wraps
    MXCELL:::green ||--o| MXGEOMETRY : has
    MXGEOMETRY:::yellow ||--o{ MXPOINT : has
    MXCELL {
        string id
        string value
        string style
        string parent
        string source "edge only"
        string target "edge only"
    }
    MXGEOMETRY {
        float x
        float y
        float width
        float height
        bool relative
    }

    classDef blue fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef green fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef yellow fill:#FEF3C7,stroke:#D97706,color:#422006
```

### 3. Conversion of a file

```mermaid
%%{init: {'theme':'base','themeVariables': {'actorBkg':'rgb(219,234,254)','actorBorder':'rgb(37,99,235)','actorTextColor':'rgb(23,37,84)','actorLineColor':'rgb(37,99,235)','signalColor':'rgb(23,37,84)','signalTextColor':'rgb(23,37,84)','noteBkgColor':'rgb(254,243,199)','noteBorderColor':'rgb(217,119,6)','noteTextColor':'rgb(66,32,6)','activationBkgColor':'rgb(220,252,231)','activationBorderColor':'rgb(22,163,74)'}}}%%
sequenceDiagram
    actor User
    box rgb(219, 234, 254) mx2svg.py
        participant Prg as D2S_Program
        participant Cnv as D2S_Converter
        participant Src as D2S_Source
        participant Ren as D2S_Renderer
        participant Edg as D2S_Edges
    end
    box rgb(254, 226, 226) Files
        participant Out as output .drawio.svg
        participant Log as mx2svg.log
    end

    User->>Prg: convert IN.drawio
    Prg->>Log: INFO start, command line
    Prg->>+Cnv: D2S_run
    Cnv->>Src: D2S_readSource, D2S_decodeDiagram
    Src-->>Cnv: mxfile text, page model
    Cnv->>+Ren: D2S_run cells
    Ren->>Edg: D2S_edgePath for all edges
    Ren->>Ren: D2S_renderVertex
    Ren->>Edg: D2S_renderEdge
    Ren-->>-Cnv: SVG elements, bounds, warnings
    Cnv->>Cnv: well-formed XML check
    alt output exists, no --force
        Cnv->>User: SKIP ... exists
    else ok
        Cnv->>Out: SVG + model in content
        Cnv->>User: wrote ..., WARN lines
    end
    Cnv->>Log: INFO Written / WARN
    Cnv-->>-Prg: return code
    Prg->>Log: INFO Command convert finished
```

### 4. Edge route

draw.io computes the real route in the editor. The script uses a simple rule:

```mermaid
flowchart TD
    A[edge] --> B{source and target known}
    B -->|no, no points| S[skip + WARN]
    B -->|yes| C{exitX / entryX}
    C -->|yes| P[port at exitX, exitY]
    C -->|no| D{orthogonal style}
    D -->|no| K[point where the line leaves the box]
    D -->|yes| W{waypoints}
    W -->|no| Z[Z route between the boxes]
    W -->|yes| R[corner between two points]
    P --> M[path + markers + label]
    K --> M
    Z --> M
    R --> M

    style A fill:#DBEAFE,stroke:#2563EB,color:#172554
    style B fill:#FEF3C7,stroke:#D97706,color:#422006
    style C fill:#FEF3C7,stroke:#D97706,color:#422006
    style D fill:#FEF3C7,stroke:#D97706,color:#422006
    style W fill:#FEF3C7,stroke:#D97706,color:#422006
    style S fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
    style P fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style K fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style Z fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style R fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style M fill:#F3E8FF,stroke:#9333EA,color:#3B0764
```

---

## Install

Needed: Python 3.8 or later (`python --version`). No package, no build.

| Way | Command | Result |
|---|---|---|
| PowerShell script | See [Install with PowerShell](../README.md#install-with-powershell) | `%LOCALAPPDATA%\AND5_DRAWIO_to_SVG_Converter`, command `mx2svg` in the user `PATH`, self-test run |
| git | `git clone https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter.git` | Working copy, update with `git pull` |
| ZIP | [`main.zip`](https://github.com/AndreyNaralchuk/AND5_DRAWIO_to_SVG_Converter/archive/refs/heads/main.zip) | Folder `AND5_DRAWIO_to_SVG_Converter-main` |

Self-test in the program folder:

```powershell
python -I .\tests\run_tests.py            # last line: RESULT: OK
```

To remove: delete the folder. After the PowerShell install also remove the folder from the user `PATH` (command in [README.md](../README.md#install-with-powershell)).

---

## Run

```powershell
python -I mx2svg.py convert <INPUT_FILE | INPUT_FOLDER> [--out <OUT_FILE>] [--page N] [--scale S] [--border PX] [--recursive] [--force]
python -I mx2svg.py check <SVG_FILE> [--source <SOURCE_FILE>]
python -I mx2svg.py help
```

| Argument | Purpose | Default |
|---|---|---|
| `convert` | One file, or every `.drawio`, `.dio`, `.xml` of a folder. A `.drawio.svg` input is drawn again from its model | |
| `check` | Model readable, every edge end exists. With `--source`: model equal to the source | |
| `help` | Usage text. Also for no argument, `--help` and an unknown command | |
| `--out` | Output file, one input file only | `<name>.drawio.svg` next to the input |
| `--page` | Page of the picture, 1-based. All pages stay in the model | `1` |
| `--scale` | Size factor of the picture | `1` |
| `--border` | Empty border in px | `10` |
| `--recursive` | Folder input: also the subfolders | off |
| `--force` | Overwrite an existing output | off |
| `--source` | `check` only: source file for the compare | |

| Exit code | Meaning |
|---|---|
| `0` | All files written |
| `1` | Wrong use (arguments) |
| `2` | Input not found, or no input file in the folder |
| `3` | At least one file failed or was skipped, or `check` found a problem |
| `4` | All files written, some with `WARN` |
| `99` | Unexpected error |

Output per file: `wrote <out>  <width>x<height>  page <n>/<pages>  vertices <n>  edges <n>`, then `  WARN <text>` lines. Errors: `ERROR <file>: <type>: <message>`, `SKIP <out> exists (use --force to overwrite)`.

---

## Known limits

| Limit | Effect |
|---|---|
| `ellipse;shape=cloud` | Drawn as an ellipse without `WARN` |
| Edge end at a rhombus, hexagon or ellipse | The edge ends at the bounding box, not at the outline: a gap or an overlap is visible |
| Long label in a rhombus with `whiteSpace=wrap` | The wrap uses the full box width: the text goes out of the rhombus |
| `direction=north`, `south`, `west` | Ignored: a triangle always points to the right |
| Edge with the same source and target | Path of length 0: no visible edge, no `WARN` |
| Folder with other `.xml` files, for example `pom.xml` | Each gives `ERROR ... not a draw.io file` and exit code `3` |
| Text width | Estimated. draw.io fonts (for example Open Sans) fall back to the browser sans-serif font |
| Automatic routing | Straight line or Z route. draw.io can route around shapes. Exact picture: open the `.drawio.svg` in draw.io and save it |
| Orthogonal edge with `exitX`/`entryX` between shapes in a row | One corner between the ports: some lines go through other shapes |
| Image from a URL or a relative path | Not embedded: dashed gray frame, `WARN`, exit code `4`. The tool does not use the network |
| Hidden content in the model | The attribute `content` holds the whole model: hidden layers, hidden cells and all pages can be read by everybody who gets the SVG |
| `gradientColor`, `shadow`, `glass`, `sketch` | Ignored, no `WARN` |

---

## Status

Version `1.1.0`. Self-test `tests\run_tests.py`: 44 of 44 checks passed.

| Test file | Result |
|---|---|
| `DB_example.drawio` | 1060 x 770 px, 15 vertices, 21 edges, 0 warnings, exit code `0` |
| `Network_Architecture_example.drawio` | 510 x 379 px, 6 vertices, 4 edges, 5 warnings (images from a path), exit code `4` |
| `mindmap.drawio` | 679 x 461 px, 45 vertices, 25 edges, 5 warnings (images from a URL), exit code `4` |
| `test1.drawio` | 843 x 537 px, 19 vertices, 18 edges, 0 warnings, 19 images embedded, exit code `0` |

Next steps:

- [ ] `WARN` for `shape=cloud` and other shapes on an `ellipse` base.
- [ ] Edge ends on the shape outline (rhombus, ellipse, hexagon).
- [ ] `direction=` for triangle and other shapes.
