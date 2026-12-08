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

**Status: working.** The script converts files and folders, checks results, writes a log, and the self-test passes (see [Status](#status)). Open items: cloud without warning, edge ends at the bounding box, `direction=` (see [Known limits](#known-limits)).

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

`tests\sample_shapes.drawio` (8 vertices, 4 edges) converted to `.drawio.svg` and shown in Microsoft Edge (headless screenshot):

![Result example: ellipse, rhombus, note, cloud, swimlane, hexagon and 4 edges](Result_Example.png)

---

## Tech stack

| Layer | Solution |
|---|---|
| Language | Python 3.8 or later, standard library only |
| XML | `xml.etree.ElementTree`: reads the model and checks that the output is well-formed |
| Compressed pages | `base64` → `zlib` (raw deflate, `wbits=-15`) → `urllib.parse.unquote` |
| SVG | Text output: `<rect>`, `<ellipse>`, `<polygon>`, `<path>`, `<text>`/`<tspan>`, `<marker>`, `<clipPath>` |
| Text width | Estimate: 0.56 x font size per character, line height 1.2 x font size |
| Start | `python -I` (isolated mode): no environment variables, no modules from the current folder |
| Code style | `CodeStyles\CSharp_code_style_EN.md`, adapted to Python: prefix `D2S_`, fields `gl_`, parameters `p_`, type hints, static module classes |

---

## Input format

File: `<name>.drawio`. The page is a `<diagram>`, plain (`<mxGraphModel>` inside) or compressed (text inside).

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

How the shape is found (`D2S_renderVertex`):

| Condition (in this order) | Drawn as |
|---|---|
| relative child of an edge | edge label (`D2S_edgeChildLabel`) |
| `shape=ellipse`, `doubleEllipse` or first word `ellipse` | `<ellipse>` |
| `rhombus`, `triangle`, `hexagon`, `parallelogram` | `<polygon>` |
| `cylinder`, `cylinder3`, `datastore` | `<path>` with arcs |
| `note` | `<path>` with a folded corner |
| `swimlane` | header, body, frame (`D2S_swimlane`) |
| no shape, `rect`, `rectangle`, `label`, `text`, `group`, `process`, `partialRectangle` | `<rect>` (nothing when fill and stroke are `none`) |
| else | `<rect>` + `WARN shape '...' drawn as a rectangle` |

---

## What is converted

| Input | Output |
|---|---|
| Rectangle, `text`, `group` | `<rect>`. `rounded=1`: `arcSize` in percent of the short side, `absoluteArcSize=1`: in px |
| `ellipse`, `rhombus`, `triangle`, `hexagon`, `parallelogram` | `<ellipse>`, `<polygon>`. `size` and `fixedSize` for hexagon and parallelogram |
| `cylinder`, `cylinder3`, `datastore` | `<path>` with arcs. `boundedLbl=1`: the label stays between the arcs |
| `swimlane`, tables | Body fill `swimlaneFillColor`, header of `startSize` px, frame. `horizontal=0`: header on the left, label turned by -90° |
| `rotation`, `opacity`, `dashed`, `dashPattern`, style `visible=0`, attribute `visible="0"` (hidden layer) | `transform="rotate(...)"`, `opacity`, `stroke-dasharray`. A hidden cell or layer and its children are not drawn |
| Style values in SVG attributes | Colors only with the characters `#`, letters, digits, `( ) , . % -` and space, else the default color. `dashPattern`: only numbers and spaces. A value like `red" onload="...` cannot add an attribute |
| HTML label (`html=1`) | Lines at `br`, `div`, `p`, `li`, `h1`..`h4`, `tr`. Format: `b`, `i`, `u`, `font color`, CSS `font-size`, `font-weight`, `font-style`, `color`, `margin-top`, `white-space:nowrap`. `li` gets a bullet |
| Label position | `align`, `verticalAlign`, `spacing*`, `labelPosition`, `verticalLabelPosition`, `labelBackgroundColor`. `whiteSpace=wrap`: word wrap |
| Edge | Straight, `curved=1`, `rounded=1`. Waypoints, `exitX`/`exitY`, `entryX`/`entryY`, `sourcePoint`, `targetPoint` |
| `orthogonalEdgeStyle`, `elbowEdgeStyle`, `entityRelationEdgeStyle` | Without waypoints: Z route between the shapes. With waypoints: a corner between two points |
| Edge label | Middle of the path, child cell `edgeLabel` at its relative x, `offset`, `rotation`. `edgeLabel` gets a white background |
| Arrows | `classic`, `block`, `open` (also `Thin`), `diamond`, `diamondThin`, `oval`, `dash`, `cross`, `ERmandOne`, `ERone`, `ERmany`, `ERoneToMany`, `ERzeroToMany`, `ERzeroToOne`, `startFill`, `endFill`. Unknown arrow: `classic` + `WARN` |
| Image (`shape=image`, style `image;...`) with `image=data:<type>,<data>` | `<image href="data:...;base64,...">`, aspect ratio kept (`imageAspect=0`: stretched). Types: PNG, JPEG, GIF, SVG, WebP, BMP. No frame unless the style gives `fillColor` or `strokeColor` |
| Image from a URL or a path | Dashed gray frame + `WARN images are not embedded (cell <id>)` |
| `image=` on another shape | Not drawn: `WARN images are not embedded (cell <id>)` |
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
- The tests set the log to their temporary folder. A library call (`D2S_Converter.D2S_convertFile`) writes no log.

| Level | Text | When |
|---|---|---|
| `INFO` | `-----...`, `mx2svg v... (file time ...)`, `Command line: ...` | Start of each run |
| `DEBUG` | `Page <n> of <file>: <n> cells`, `Not an input file: <file>`, `WARN <text>` | Only with `DEBUG_INFO=1` |
| `INFO` | `Written: <in> -> <out>, <w> x <h> px, page <n>/<pages>, warnings <n>`, `WARN <in>: <text>` | Each written file |
| `INFO` | `Skipped, output exists: <out>` | Output exists, no `--force` |
| `ERROR` | `Input not found: ...`, `Failed: <file>: <type>: <message>`, `Unexpected error: ..., line <n>, stack: ...` | Each problem |
| `INFO` | `Files: <n>, failed or skipped <n>, with warnings <n>`, `Command <name> finished, return code <n>` | End of each run |

```
2026-12-08 23:26:45 === mx2svg INFO mx2svg v1.0.0 (file time 2026-12-08 23:25:28)
2026-12-08 23:26:45 === mx2svg INFO Command line: convert F:\...\tests\sample_shapes.drawio --out F:\...\result.drawio.svg --force
2026-12-08 23:26:45 === mx2svg DEBUG Page 1 of F:\...\tests\sample_shapes.drawio: 14 cells
2026-12-08 23:26:45 === mx2svg INFO Written: F:\...\tests\sample_shapes.drawio -> F:\...\result.drawio.svg, 760 x 300 px, page 1/1, warnings 0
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
│   ├── mx2svg.cfg                   optional configuration: DEBUG_INFO, LOG_PATH
│   └── mx2svg.log                   log (made at the first run)
└── tests\
    ├── run_tests.py                 self-test, 44 checks, writes only into a temporary folder
    ├── DB_example.drawio            real file (app.diagrams.net): 15 tables, 21 orthogonal edges
    ├── Network_Architecture_example.drawio   real file: 5 images, placeholders, 4 edges
    ├── mindmap.drawio               real file: mind map, curved edges, 5 external images
    ├── test1.drawio                 real file: 19 images as data:image/svg+xml (embedded), 18 edges
    ├── sample_shapes.drawio         test diagram of the self-test: 8 vertices, 4 edges
    ├── features_rich.drawio         2 pages: HTML labels, placeholders, tables, arrows, 4 warnings
    └── limits_probe.drawio          hidden layer, unsafe style value (fixed); direction, self-loop (limits)
```

Classes in `scripts\mx2svg.py`:

```
D2S_Program        D2S_main, command line, cfg, log
D2S_Converter      command convert: folder walk, one file → .drawio.svg
D2S_Checker        command check
D2S_Source         read the file, decode a compressed page
D2S_Model          cells, styles, colors, geometry
D2S_Labels         HTML label → lines, word wrap, <text>
D2S_Renderer       page and vertices
D2S_Edges          edge routes, arrows (<marker>), edge labels
data classes       D2S_AppConfig, D2S_SourceDoc, D2S_Cell, D2S_CellSet, D2S_Box, D2S_Run, D2S_Line,
                   D2S_LabelState, D2S_RenderState, D2S_ConvertResult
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

### 2. Data structures

```mermaid
classDiagram
    class D2S_CellSet {
        Dict~str,D2S_Cell~ gl_cells
        List~str~ gl_order
    }
    class D2S_Cell {
        str gl_id
        str gl_value
        str gl_parent
        Dict~str,str~ gl_style
        bool gl_isVertex
        bool gl_isEdge
        str gl_source
        str gl_target
        float gl_x
        float gl_y
        float gl_w
        float gl_h
        List~D2S_Point~ gl_points
        List~D2S_Point~ gl_path
    }
    class D2S_RenderState {
        Dict~str,D2S_Cell~ gl_cells
        List~str~ gl_markerDefs
        List~str~ gl_warnings
        List~float~ gl_xs
        List~float~ gl_ys
    }
    class D2S_Line {
        float gl_size
        float gl_marginTop
        bool gl_isNoWrap
        List~D2S_Run~ gl_runs
    }
    class D2S_Run {
        str gl_text
        bool gl_isBold
        bool gl_isItalic
        bool gl_isUnderline
        str gl_color
    }
    class D2S_ConvertResult {
        str gl_out
        int gl_width
        int gl_height
        List~str~ gl_warnings
    }
    D2S_CellSet o-- D2S_Cell : gl_cells
    D2S_RenderState o-- D2S_Cell : gl_cells
    D2S_Line o-- D2S_Run : gl_runs

    style D2S_CellSet fill:#DBEAFE,stroke:#2563EB,stroke-width:2px,color:#172554
    style D2S_Cell fill:#DBEAFE,stroke:#2563EB,stroke-width:2px,color:#172554
    style D2S_RenderState fill:#DCFCE7,stroke:#16A34A,stroke-width:2px,color:#14532D
    style D2S_Line fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#422006
    style D2S_Run fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#422006
    style D2S_ConvertResult fill:#FEE2E2,stroke:#DC2626,stroke-width:2px,color:#7F1D1D
```

- `D2S_Point` is a tuple `(x, y)`: the only tuple in the code.
- A missing parent, source or target is `""`, not `None`. `None` means "no value" only for `gl_path` (edge not routed) and the free end points.
- `gl_order` is the document order: it is the paint order.

### 3. Input model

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

### 4. Life cycle of a run

```mermaid
stateDiagram-v2
    [*] --> Config : D2S_main
    Config --> Command : D2S_loadConfig
    Command --> Usage : no command, help, unknown
    Command --> Jobs : convert
    Command --> Check : check
    Jobs --> Convert : D2S_collectJobs
    Convert --> Convert : next file
    Convert --> Finish : all files done
    Check --> Finish : D2S_checkFile
    Usage --> Finish
    Finish --> [*] : return code 0, 1, 2, 3, 4

    classDef start fill:#DBEAFE,stroke:#2563EB,color:#172554
    classDef work fill:#FEF3C7,stroke:#D97706,color:#422006
    classDef done fill:#DCFCE7,stroke:#16A34A,color:#14532D
    classDef stop fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D

    class Config,Command start
    class Jobs,Convert,Check work
    class Finish done
    class Usage stop
```

An unexpected exception in any state goes to the `except` block of `D2S_main`: message `ERROR: <type>: <message>`, log with line and stack, return code `99`.

### 5. Conversion of a file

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

### 6. Edge route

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

Copy the folder `AND5_DRAWIO_to_SVG_Converter` to any place and run the self-test in that folder:

```powershell
python -I .\tests\run_tests.py            # last line: RESULT: OK
```

Run `scripts\mx2svg.py` from any folder. To remove: delete the folder.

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

Use `python -I` (isolated mode): Python reads no environment variables and loads no module from the current folder.

---

## Known limits

Found 2026-12-08 by a code review and test runs of `tests\limits_probe.drawio` and `tests\sample_shapes.drawio` with a PNG check in Microsoft Edge (headless).

| Limit | Effect |
|---|---|
| `ellipse;shape=cloud` (`sample_shapes.drawio`, cell `g`) | Drawn as an ellipse without `WARN`, exit code `0` |
| Edge end at a rhombus, hexagon or ellipse | The edge ends at the bounding box, not at the outline: a gap or an overlap is visible |
| Long label in a rhombus with `whiteSpace=wrap` (`sample_shapes.drawio`, cell `b`) | The wrap uses the full box width: the text goes out of the rhombus |
| `direction=north`, `south`, `west` (`limits_probe.drawio`, cell `t`) | Ignored: a triangle always points to the right |
| Edge with the same source and target (`limits_probe.drawio`, edge `sl`) | Path of length 0: no visible edge, no `WARN` |
| Folder with other `.xml` files, for example `pom.xml` | Each gives `ERROR ... not a draw.io file` and exit code `3` |
| Text width | Estimated. draw.io fonts (for example Open Sans) fall back to the browser sans-serif font |
| Automatic routing | Straight line or Z route. draw.io can route around shapes. Exact picture: open the `.drawio.svg` in draw.io and save it |
| Orthogonal edge with `exitX`/`entryX` between shapes in a row (`DB_example.drawio`) | One corner between the ports: some lines go through other tables. draw.io adds short straight ends and goes around |
| Image from a URL or a relative path (`mindmap.drawio`: `icons.diagrams.net`, `Network_Architecture_example.drawio`: `img/lib/...`, 5 cells each) | Not embedded: dashed gray frame, `WARN`, exit code `4`. The tool does not use the network |
| Hidden content in the model | The attribute `content` holds the whole model: hidden layers, hidden cells and all pages can be read by everybody who gets the SVG |
| `gradientColor`, `shadow`, `glass`, `sketch` | Ignored, no `WARN` |

---

## Status

| Module | State |
|---|---|
| `D2S_Program` | Done: commands, options, cfg, log, return codes, `except` → `99` |
| `D2S_Converter` | Done: file, folder, `--recursive`, `--force`, per-file errors |
| `D2S_Checker` | Done |
| `D2S_Source` | Done: plain, compressed, bare model, `.drawio.svg` (also base64 content of old draw.io versions) |
| `D2S_Model` | Done: hidden layers (attribute and style), placeholders from the parents, safe colors, `data:` images |
| `D2S_Labels` | Done: HTML subset, word wrap |
| `D2S_Renderer` | Done: shapes of [Input format](#input-format), images, unknown → rectangle + `WARN` |
| `D2S_Edges` | Done: 4 route types, 17 arrows. Bounding box ends only |

Tested 2026-12-08 (`mx2svg.py` v1.1.0, Python 3.15.0rc2, Windows Server 2022):

| Test | Result |
|---|---|
| `tests\run_tests.py`: convert, compressed, re-render, `check`, 10 command line cases, 4 real files, 7 checks of the fixes, log format | 44 of 44 PASS |
| `DB_example.drawio` (26.6 KB) | 1060 x 770 px, 15 vertices, 21 edges, 0 warnings, `check` 0 problems, exit code `0` |
| `Network_Architecture_example.drawio` (5.9 KB) | 510 x 379 px, 6 vertices, 4 edges, 5 warnings (images), labels `192.168.0.1`..`192.168.0.3`, `check` 0 problems, exit code `4` |
| `mindmap.drawio` (32.5 KB) | 679 x 461 px, 45 vertices, 25 edges, 5 warnings (external images), `check` 0 problems, exit code `4`. Edge labels turned |
| `test1.drawio` (35.1 KB) | 843 x 537 px, 19 vertices, 18 edges, 0 warnings, 19 images embedded, `check` 0 problems, exit code `0` |
| 5 conversions (`sample_shapes`, `limits_probe`, `features_rich` page 1 and page 2 with `--scale 2 --border 5`, re-render) against the version before the code style change | All 5 SVG files byte-equal |
| `sample_shapes.drawio` → `.drawio.svg` | 760 x 300 px, 8 vertices, 4 edges, 0 warnings, 119 ms |
| Folder with `pom.xml`, `--recursive` | Other files written, `pom.xml` gives `ERROR`, exit code `3` |
| Wrong `--page`, `--scale 0`, `--out` with a folder, unknown option, missing file | Exit codes `1`, `1`, `1`, `1`, `2` |
| `DEBUG_INFO=1` | `DEBUG` line in the log |

Not tested by the script: the look of the picture (checked by a screenshot), draw.io opening the result.

### Changes 2026-12-08

- Code in the style `CSharp_code_style_EN.md`, adapted to Python. The SVG output did not change.
- Command line with commands: `convert`, `check`, `help`. `--out` replaces `-o`. New exit codes `0`, `1`, `2`, `3`, `4`, `99`.
- New: log `mx2svg.log`, configuration `mx2svg.cfg`, test files `features_rich.drawio`, `limits_probe.drawio`.
- Documentation in the form of `AND5_Toolbar_Runner`: `README.md` (short) and `docs\README_FULL.md` (full).
- License: MIT (`LICENSE`).
- Fixed: hidden layers (attribute `visible="0"`), unsafe style values in SVG attributes, `%name%` from the parent cells, images as `data:` URI embedded, `rotation` of edge labels. `shape=image` gives no extra `WARN`. An image cell has no default frame.
- Output of `sample_shapes`, `features_rich` and `DB_example` did not change (byte-equal).

Next steps:

- [x] Code style, log, configuration, exit codes.
- [x] Self-test with command line and log checks.
- [x] Self-test with 2 real draw.io files.
- [x] Placeholders from the parent cells.
- [x] Embed images given as `data:` URI (`test1.drawio`).
- [x] `rotation` of edge labels.
- [x] Hide layers with the attribute `visible="0"`.
- [x] Only safe style values in SVG attributes.
- [ ] `WARN` for `shape=cloud` and other shapes on an `ellipse` base.
- [ ] Edge ends on the shape outline (rhombus, ellipse, hexagon).
- [ ] `direction=` for triangle and other shapes.
