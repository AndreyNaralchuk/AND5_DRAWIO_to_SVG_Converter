#!/usr/bin/env python3
# mx2svg: converts draw.io diagrams to .drawio.svg without draw.io and without network.
# A .drawio.svg file is a normal SVG picture: Markdown preview, browsers, GitHub and Azure DevOps show it.
# The "content" attribute holds the full draw.io model: draw.io and the VS Code extension "Draw.io Integration" can still edit it.
#
# One file, Python standard library only (Python 3.8+). Reason: "python -I" does not put the script folder on sys.path,
# so a second module of the tool cannot be imported.
#
# Code style: CodeStyles\CSharp_code_style_EN.md, adapted to Python:
#   - Type hints are the explicit types. None is allowed for a class type, as in C# with Nullable disabled.
#   - A module class has only @staticmethod methods. There are no instances of the module classes.
#   - A data class sets its fields with the default values in __init__ and has no other code.
#   - A point is a tuple (x, y) (type D2S_Point). This is the only tuple in the code.
import base64
import datetime
import html
import math
import os
import re
import sys
import tempfile
import threading
import traceback
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from typing import Dict, List, Set, Tuple

D2S_Point = Tuple[float, float]


# ================================================================ data classes
# Values of mx2svg.cfg. A missing cfg file is not an error: these defaults are used.
class D2S_AppConfig:
    def __init__(self) -> None:
        self.gl_debugInfo: bool = False
        # Log file, or a folder for mx2svg.log. "": the folder of mx2svg.py.
        self.gl_logPath: str = ""


# Source file text and its parsed <mxfile> element.
class D2S_SourceDoc:
    def __init__(self) -> None:
        self.gl_xml: str = ""
        self.gl_mxfile: ET.Element = None


# One element of the model root: a vertex, an edge, a layer or the root cell.
class D2S_Cell:
    def __init__(self) -> None:
        self.gl_id: str = ""
        # Element name: mxCell, UserObject or object.
        self.gl_tag: str = ""
        self.gl_value: str = ""
        self.gl_parent: str = ""
        self.gl_style: Dict[str, str] = {}
        # Attributes of a UserObject / object (label, placeholders, own values). Empty for a plain mxCell.
        self.gl_attributes: Dict[str, str] = {}
        self.gl_hasPlaceholders: bool = False
        # Attribute visible="0" of the mxCell (a hidden layer). The style visible=0 is in gl_style.
        self.gl_isHiddenAttr: bool = False
        self.gl_isVertex: bool = False
        self.gl_isEdge: bool = False
        self.gl_source: str = ""
        self.gl_target: str = ""
        self.gl_x: float = 0.0
        self.gl_y: float = 0.0
        self.gl_w: float = 0.0
        self.gl_h: float = 0.0
        self.gl_isRelative: bool = False
        # Waypoints of an edge, relative to the origin of the parent.
        self.gl_points: List[D2S_Point] = []
        self.gl_offset: D2S_Point = (0.0, 0.0)
        # None: no free end point.
        self.gl_sourcePoint: D2S_Point = None
        self.gl_targetPoint: D2S_Point = None
        # Absolute path of an edge after the routing. None: not routed (no ends).
        self.gl_path: List[D2S_Point] = None


# Cells of one page: by id, and the ids in document order (the paint order).
class D2S_CellSet:
    def __init__(self) -> None:
        self.gl_cells: Dict[str, D2S_Cell] = {}
        self.gl_order: List[str] = []


# Rectangle in absolute page coordinates.
class D2S_Box:
    def __init__(self) -> None:
        self.gl_x: float = 0.0
        self.gl_y: float = 0.0
        self.gl_w: float = 0.0
        self.gl_h: float = 0.0


# Text part of a label line with one format.
class D2S_Run:
    def __init__(self) -> None:
        self.gl_text: str = ""
        self.gl_isBold: bool = False
        self.gl_isItalic: bool = False
        self.gl_isUnderline: bool = False
        # None: the font color of the cell.
        self.gl_color: str = None


# One line of a label.
class D2S_Line:
    def __init__(self) -> None:
        self.gl_size: float = 12.0
        self.gl_marginTop: float = 0.0
        self.gl_isNoWrap: bool = False
        self.gl_runs: List[D2S_Run] = []


# Format state while an HTML label is read.
class D2S_LabelState:
    def __init__(self) -> None:
        self.gl_size: float = 12.0
        self.gl_isBold: bool = False
        self.gl_isItalic: bool = False
        self.gl_isUnderline: bool = False
        self.gl_color: str = None
        self.gl_isNoWrap: bool = False


# State of the render of one page.
class D2S_RenderState:
    def __init__(self) -> None:
        self.gl_cells: Dict[str, D2S_Cell] = {}
        self.gl_order: List[str] = []
        self.gl_background: str = "#FFFFFF"
        # Marker key "<arrow>|<filled>|<color>" -> marker id.
        self.gl_markerIds: Dict[str, str] = {}
        self.gl_markerDefs: List[str] = []
        self.gl_warnings: List[str] = []
        # All painted x and y values: the picture bounds.
        self.gl_xs: List[float] = []
        self.gl_ys: List[float] = []


# Result of the conversion of one file.
class D2S_ConvertResult:
    def __init__(self) -> None:
        self.gl_out: str = ""
        self.gl_width: int = 0
        self.gl_height: int = 0
        self.gl_pages: int = 0
        self.gl_page: int = 0
        self.gl_vertices: int = 0
        self.gl_edges: int = 0
        self.gl_warnings: List[str] = []


# ================================================================ program
# Program class: command line, cfg, log. Commands:
#   convert   convert draw.io files (or a folder) to .drawio.svg
#   check     validate a .drawio.svg, optional compare with the source file
#   help      show the usage text
class D2S_Program:
    gl_APP_NAME: str = "mx2svg"
    gl_APP_VERSION: str = "1.1.0"
    gl_OPTIONS_WITH_VALUE: List[str] = ["--out", "--page", "--scale", "--border", "--source"]
    gl_FLAG_OPTIONS: List[str] = ["--recursive", "--force", "--help"]

    # Return codes. Also in README.md, chapter Execution.
    gl_RC_OK: int = 0
    gl_RC_WRONG_USE: int = 1
    gl_RC_NOT_FOUND: int = 2
    gl_RC_FAILED: int = 3
    gl_RC_WARNINGS: int = 4
    gl_RC_UNEXPECTED: int = 99

    gl_debugInfo: bool = False
    # Log file. "": no log (the module is used as a library, for example by the tests).
    gl_logFile: str = ""
    gl_logLock: threading.Lock = threading.Lock()

    #--------------------------------------------------------------------
    #  D2S_main / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Return codes: 0 ok, 1 wrong use (arguments), 2 input not found, 3 at least one file failed or was skipped,
    # or check found a problem, 4 all files written, some features drawn approximately (WARN), 99 unexpected error.
    @staticmethod
    def D2S_main(p_args: List[str]) -> int:
        command: str = ""
        rc: int = D2S_Program.gl_RC_UNEXPECTED

        try:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            cfg: D2S_AppConfig = D2S_Program.D2S_loadConfig()
            D2S_Program.gl_debugInfo = cfg.gl_debugInfo
            if D2S_Program.gl_logFile == "":
                D2S_Program.gl_logFile = D2S_Program.D2S_getLogFile(cfg)

            D2S_Program.D2S_writeInfo("-" * 70)
            D2S_Program.D2S_writeInfo(D2S_Program.D2S_getTitle())
            D2S_Program.D2S_writeInfo("Command line: " + " ".join(p_args))

            if len(p_args) > 0:
                command = p_args[0].lower()
            if command == "convert":
                rc = D2S_Converter.D2S_run(p_args[1:])
            elif command == "check":
                rc = D2S_Checker.D2S_run(p_args[1:])
            elif command in ("", "help", "--help"):
                D2S_Program.D2S_printUsage()
                rc = D2S_Program.gl_RC_WRONG_USE
            else:
                print("Unknown command: " + p_args[0])
                D2S_Program.D2S_printUsage()
                rc = D2S_Program.gl_RC_WRONG_USE
        except Exception as ex:
            print("ERROR: " + type(ex).__name__ + ": " + str(ex))
            D2S_Program.D2S_writeError("Unexpected error: " + type(ex).__name__ + ": " + str(ex) + ", line "
                                       + str(D2S_Program.D2S_getErrorLine(ex)) + ", stack: "
                                       + traceback.format_exc().replace("\r\n", " | ").replace("\n", " | "))
            rc = D2S_Program.gl_RC_UNEXPECTED

        D2S_Program.D2S_writeInfo("Command " + (command or "<none>") + " finished, return code " + str(rc))
        return rc

    @staticmethod
    def D2S_printUsage() -> None:
        print(D2S_Program.D2S_getTitle())
        print("Usage:")
        print("  mx2svg.py convert <INPUT_FILE | INPUT_FOLDER> [--out <OUT.drawio.svg>] [--page N] [--scale S] [--border PX] [--recursive] [--force]")
        print("  mx2svg.py check <FILE.drawio.svg> [--source <IN.drawio>]")
        print("  mx2svg.py help")
        print("Input: .drawio, .dio, .xml (plain or compressed) or .drawio.svg. Defaults: --out <name>.drawio.svg next to the input, --page 1, --scale 1, --border 10.")
        print("Return codes: 0 ok, 1 wrong use, 2 input not found, 3 a file failed or was skipped, 4 written with warnings, 99 unexpected error.")

    @staticmethod
    def D2S_getTitle() -> str:
        buildTime: str = ""

        try:
            buildTime = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.abspath(__file__))).strftime("%Y-%m-%d %H:%M:%S")
        except OSError:
            buildTime = "unknown"
        return D2S_Program.gl_APP_NAME + " v" + D2S_Program.gl_APP_VERSION + " (file time " + buildTime + ")"

    #--------------------------------------------------------------------
    #  D2S_checkOptions / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Returns "" when every option is known and every option with a value has one. Else the error text for the user.
    @staticmethod
    def D2S_checkOptions(p_args: List[str]) -> str:
        i: int = 0

        while i < len(p_args):
            arg: str = p_args[i]
            if arg.startswith("--"):
                if arg in D2S_Program.gl_OPTIONS_WITH_VALUE:
                    if i + 1 >= len(p_args):
                        return "Option " + arg + " needs a value."
                    i += 1
                elif arg not in D2S_Program.gl_FLAG_OPTIONS:
                    return "Unknown option: " + arg
            i += 1
        return ""

    # Arguments that are no option and no option value.
    @staticmethod
    def D2S_getPositionals(p_args: List[str]) -> List[str]:
        words: List[str] = []
        i: int = 0

        while i < len(p_args):
            if p_args[i] in D2S_Program.gl_OPTIONS_WITH_VALUE:
                i += 2
                continue
            if not p_args[i].startswith("--"):
                words.append(p_args[i])
            i += 1
        return words

    # Value of an option with a value, or p_default when the option is not there.
    @staticmethod
    def D2S_getOption(p_args: List[str], p_name: str, p_default: str) -> str:
        for i in range(len(p_args) - 1):
            if p_args[i] == p_name:
                return p_args[i + 1]
        return p_default

    @staticmethod
    def D2S_hasFlag(p_args: List[str], p_name: str) -> bool:
        return p_name in p_args

    #--------------------------------------------------------------------
    #  D2S_loadConfig / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Reads mx2svg.cfg from the folder of mx2svg.py, then from its parent folder. A missing file gives the defaults.
    @staticmethod
    def D2S_loadConfig() -> D2S_AppConfig:
        cfg: D2S_AppConfig = D2S_AppConfig()
        here: str = os.path.dirname(os.path.abspath(__file__))
        cfgFile: str = ""

        for folder in (here, os.path.dirname(here)):
            candidate: str = os.path.join(folder, D2S_Program.gl_APP_NAME + ".cfg")
            if os.path.isfile(candidate):
                cfgFile = candidate
                break
        if cfgFile == "":
            return cfg

        with open(cfgFile, encoding="utf-8-sig") as f:
            lines: List[str] = f.read().splitlines()
        for line in lines:
            text: str = line.strip()
            if text == "" or text.startswith("#") or "=" not in text:
                continue
            name: str = text.split("=", 1)[0].strip().upper()
            value: str = text.split("=", 1)[1].strip()
            if name == "DEBUG_INFO": cfg.gl_debugInfo = D2S_Program.D2S_isOn(value)
            if name == "LOG_PATH": cfg.gl_logPath = value
        return cfg

    # 1, true, yes, on -> True.
    @staticmethod
    def D2S_isOn(p_value: str) -> bool:
        return p_value.strip().lower() in ("1", "true", "yes", "on")

    @staticmethod
    def D2S_getLogFile(p_cfg: D2S_AppConfig) -> str:
        fileName: str = D2S_Program.gl_APP_NAME + ".log"

        if p_cfg.gl_logPath == "":
            return os.path.join(os.path.dirname(os.path.abspath(__file__)), fileName)
        if os.path.isdir(p_cfg.gl_logPath):
            return os.path.join(p_cfg.gl_logPath, fileName)
        return p_cfg.gl_logPath

    # Line number in this file where the exception was raised. 0: unknown.
    @staticmethod
    def D2S_getErrorLine(p_ex: Exception) -> int:
        frames: List[traceback.FrameSummary] = traceback.extract_tb(p_ex.__traceback__)

        if len(frames) == 0:
            return 0
        return frames[-1].lineno

    @staticmethod
    def D2S_writeInfo(p_text: str) -> None:
        D2S_Program.D2S_writeLine("INFO", p_text)

    # Debug detail. Written only when DEBUG_INFO is on in mx2svg.cfg.
    @staticmethod
    def D2S_writeLog(p_text: str) -> None:
        if D2S_Program.gl_debugInfo:
            D2S_Program.D2S_writeLine("DEBUG", p_text)

    @staticmethod
    def D2S_writeError(p_text: str) -> None:
        D2S_Program.D2S_writeLine("ERROR", p_text)

    #--------------------------------------------------------------------
    #  D2S_writeLine / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Never raises an error. When the log file is not writable, the line goes to %TEMP%\mx2svg_error.log with the reason.
    @staticmethod
    def D2S_writeLine(p_level: str, p_text: str) -> None:
        line: str = ""

        if D2S_Program.gl_logFile == "":
            return
        line = (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " === " + D2S_Program.gl_APP_NAME + " "
                + p_level + " " + p_text + "\n")
        with D2S_Program.gl_logLock:
            try:
                with open(D2S_Program.gl_logFile, "a", encoding="utf-8") as f:
                    f.write(line)
            except Exception as ex:
                try:
                    with open(os.path.join(tempfile.gettempdir(), D2S_Program.gl_APP_NAME + "_error.log"), "a", encoding="utf-8") as f:
                        f.write(line.rstrip("\n") + " (log " + D2S_Program.gl_logFile + " not writable: "
                                + type(ex).__name__ + ": " + str(ex) + ")\n")
                except Exception: pass


# ================================================================ command convert
# Command "convert": one file or every draw.io file of a folder to .drawio.svg.
class D2S_Converter:
    gl_INPUT_EXTENSIONS: Tuple[str, ...] = (".drawio", ".dio", ".xml")
    gl_OUTPUT_EXTENSION: str = ".drawio.svg"

    #--------------------------------------------------------------------
    #  D2S_run / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # p_args: the arguments after "convert". One damaged file does not stop a folder run: the loop goes to the next file.
    # An existing output is never overwritten without --force. The input file is never changed.
    @staticmethod
    def D2S_run(p_args: List[str]) -> int:
        positionals: List[str] = D2S_Program.D2S_getPositionals(p_args)
        optionError: str = D2S_Program.D2S_checkOptions(p_args)
        inputPath: str = ""
        outPath: str = D2S_Program.D2S_getOption(p_args, "--out", "")
        pageText: str = D2S_Program.D2S_getOption(p_args, "--page", "1")
        scaleText: str = D2S_Program.D2S_getOption(p_args, "--scale", "1")
        borderText: str = D2S_Program.D2S_getOption(p_args, "--border", "10")
        page: int = int(D2S_Model.D2S_toNumber(pageText, 0))
        scale: float = D2S_Model.D2S_toNumber(scaleText, 0)
        border: float = D2S_Model.D2S_toNumber(borderText, -1)
        jobs: List[str] = []
        failed: int = 0
        warned: int = 0

        if optionError != "":
            print(optionError)
            return D2S_Program.gl_RC_WRONG_USE
        if len(positionals) != 1:
            print("Usage: convert <INPUT_FILE | INPUT_FOLDER> [--out <OUT.drawio.svg>] [--page N] [--scale S] [--border PX] [--recursive] [--force]")
            return D2S_Program.gl_RC_WRONG_USE
        if page < 1 or page != D2S_Model.D2S_toNumber(pageText, 0):
            print("Wrong value of --page: " + pageText + ". Use a whole number from 1.")
            return D2S_Program.gl_RC_WRONG_USE
        if scale <= 0:
            print("Wrong value of --scale: " + scaleText + ". Use a number greater than 0.")
            return D2S_Program.gl_RC_WRONG_USE
        if border < 0:
            print("Wrong value of --border: " + borderText + ". Use a number from 0.")
            return D2S_Program.gl_RC_WRONG_USE

        inputPath = positionals[0]
        if not os.path.exists(inputPath):
            print("Input not found: " + inputPath)
            D2S_Program.D2S_writeError("Input not found: " + inputPath)
            return D2S_Program.gl_RC_NOT_FOUND
        if os.path.isdir(inputPath):
            if outPath != "":
                print("--out is not allowed with a folder: " + inputPath)
                return D2S_Program.gl_RC_WRONG_USE
            jobs = D2S_Converter.D2S_collectJobs(inputPath, D2S_Program.D2S_hasFlag(p_args, "--recursive"))
            if len(jobs) == 0:
                print("No .drawio / .dio / .xml files in " + inputPath)
                D2S_Program.D2S_writeError("No input files in " + inputPath)
                return D2S_Program.gl_RC_NOT_FOUND
        else:
            jobs = [inputPath]

        for job in jobs:
            out: str = outPath or D2S_Converter.D2S_defaultOut(job)
            if os.path.abspath(out).lower() == os.path.abspath(job).lower():
                print("ERROR " + job + ": output would overwrite the input; use --out")
                D2S_Program.D2S_writeError("Output would overwrite the input: " + job)
                failed += 1
                continue
            if os.path.exists(out) and not D2S_Program.D2S_hasFlag(p_args, "--force"):
                print("SKIP " + out + " exists (use --force to overwrite)")
                D2S_Program.D2S_writeInfo("Skipped, output exists: " + out)
                failed += 1
                continue
            try:
                res: D2S_ConvertResult = D2S_Converter.D2S_convertFile(job, out, page, scale, border)
            except Exception as ex:
                print("ERROR " + job + ": " + type(ex).__name__ + ": " + str(ex))
                D2S_Program.D2S_writeError("Failed: " + job + ": " + type(ex).__name__ + ": " + str(ex))
                failed += 1
                continue
            print("wrote %s  %dx%d  page %d/%d  vertices %d  edges %d"
                  % (res.gl_out, res.gl_width, res.gl_height, res.gl_page, res.gl_pages, res.gl_vertices, res.gl_edges))
            D2S_Program.D2S_writeInfo("Written: " + job + " -> " + res.gl_out + ", " + str(res.gl_width) + " x " + str(res.gl_height)
                                      + " px, page " + str(res.gl_page) + "/" + str(res.gl_pages) + ", warnings " + str(len(res.gl_warnings)))
            for warning in res.gl_warnings:
                print("  WARN " + warning)
                D2S_Program.D2S_writeInfo("WARN " + job + ": " + warning)
            if len(res.gl_warnings) > 0:
                warned += 1

        D2S_Program.D2S_writeInfo("Files: " + str(len(jobs)) + ", failed or skipped " + str(failed) + ", with warnings " + str(warned))
        if failed > 0:
            return D2S_Program.gl_RC_FAILED
        if warned > 0:
            return D2S_Program.gl_RC_WARNINGS
        return D2S_Program.gl_RC_OK

    # Input files of a folder, sorted by name in each folder. Existing .drawio.svg files are not input.
    @staticmethod
    def D2S_collectJobs(p_folder: str, p_recursive: bool) -> List[str]:
        jobs: List[str] = []

        for dirPath, _dirs, files in os.walk(p_folder):
            for name in sorted(files):
                if name.lower().endswith(D2S_Converter.gl_INPUT_EXTENSIONS) and not name.lower().endswith(D2S_Converter.gl_OUTPUT_EXTENSION):
                    jobs.append(os.path.join(dirPath, name))
                else:
                    D2S_Program.D2S_writeLog("Not an input file: " + os.path.join(dirPath, name))
            if not p_recursive:
                break
        return jobs

    # IN.drawio -> IN.drawio.svg, IN.drawio.svg -> IN.drawio.svg (same name: refused by D2S_run).
    @staticmethod
    def D2S_defaultOut(p_input: str) -> str:
        base: str = p_input

        for ext in (D2S_Converter.gl_OUTPUT_EXTENSION,) + D2S_Converter.gl_INPUT_EXTENSIONS:
            if base.lower().endswith(ext):
                base = base[: -len(ext)]
                break
        return base + D2S_Converter.gl_OUTPUT_EXTENSION

    #--------------------------------------------------------------------
    #  D2S_convertFile / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Renders page p_page (1-based) and writes p_out. All pages stay in the embedded model.
    # Throws ValueError for a file that is not draw.io, a missing page or an empty page; ET.ParseError for bad XML.
    @staticmethod
    def D2S_convertFile(p_input: str, p_out: str, p_page: int, p_scale: float, p_border: float) -> D2S_ConvertResult:
        doc: D2S_SourceDoc = D2S_Source.D2S_readSource(p_input)
        diagrams: List[ET.Element] = doc.gl_mxfile.findall("diagram")
        res: D2S_ConvertResult = D2S_ConvertResult()

        if len(diagrams) == 0:
            raise ValueError("no <diagram> in %s" % p_input)
        if not 1 <= p_page <= len(diagrams):
            raise ValueError("page %d not found: the file has %d page(s)" % (p_page, len(diagrams)))

        model: ET.Element = D2S_Source.D2S_decodeDiagram(diagrams[p_page - 1])
        cellSet: D2S_CellSet = D2S_Model.D2S_loadCells(model)
        background: str = model.get("background")
        state: D2S_RenderState = D2S_RenderState()
        state.gl_cells = cellSet.gl_cells
        state.gl_order = cellSet.gl_order
        state.gl_background = "#FFFFFF" if not background or background == "none" else D2S_Model.D2S_toColor(background, "#FFFFFF")
        D2S_Program.D2S_writeLog("Page %d of %s: %d cells" % (p_page, p_input, len(cellSet.gl_order)))

        body: List[str] = D2S_Renderer.D2S_run(state)
        if len(state.gl_xs) == 0:
            raise ValueError("page %d is empty" % p_page)

        x0: float = min(state.gl_xs) - p_border
        y0: float = min(state.gl_ys) - p_border
        x1: float = max(state.gl_xs) + p_border
        y1: float = max(state.gl_ys) + p_border
        w: float = x1 - x0
        h: float = y1 - y0
        svg: str = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<!-- Generated by mx2svg. Open in draw.io to edit; saving there replaces this picture. -->\n'
                    '<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="%dpx" height="%dpx" viewBox="%.1f %.1f %.1f %.1f" '
                    'content="%s">\n<defs>%s</defs>\n<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>\n%s\n</svg>\n'
                    % (math.ceil(w * p_scale), math.ceil(h * p_scale), x0, y0, w, h, D2S_Converter.D2S_encodeContent(doc.gl_xml),
                       "".join(state.gl_markerDefs), x0, y0, w, h, state.gl_background, "\n".join(body)))
        # Self-check: the output must be well-formed XML (the XML declaration and the comment are cut off first).
        ET.fromstring(svg.split("\n", 2)[2])
        with open(p_out, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)

        res.gl_out = p_out
        res.gl_width = math.ceil(w * p_scale)
        res.gl_height = math.ceil(h * p_scale)
        res.gl_pages = len(diagrams)
        res.gl_page = p_page
        res.gl_vertices = sum(1 for c in cellSet.gl_cells.values() if c.gl_isVertex)
        res.gl_edges = sum(1 for c in cellSet.gl_cells.values() if c.gl_isEdge)
        res.gl_warnings = state.gl_warnings
        return res

    # Model text for the "content" attribute. Line ends and tabs are kept as character references.
    @staticmethod
    def D2S_encodeContent(p_xml: str) -> str:
        return html.escape(p_xml, quote=True).replace("\n", "&#10;").replace("\t", "&#9;")


# ================================================================ command check
# Command "check": validates a .drawio.svg.
class D2S_Checker:

    #--------------------------------------------------------------------
    #  D2S_run / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # p_args: the arguments after "check". Return code 3 when the file cannot be read or has a problem.
    @staticmethod
    def D2S_run(p_args: List[str]) -> int:
        positionals: List[str] = D2S_Program.D2S_getPositionals(p_args)
        optionError: str = D2S_Program.D2S_checkOptions(p_args)
        source: str = D2S_Program.D2S_getOption(p_args, "--source", "")
        problems: List[str] = []

        if optionError != "":
            print(optionError)
            return D2S_Program.gl_RC_WRONG_USE
        if len(positionals) != 1:
            print("Usage: check <FILE.drawio.svg> [--source <IN.drawio>]")
            return D2S_Program.gl_RC_WRONG_USE
        for path in (positionals[0], source):
            if path != "" and not os.path.isfile(path):
                print("File not found: " + path)
                D2S_Program.D2S_writeError("File not found: " + path)
                return D2S_Program.gl_RC_NOT_FOUND

        try:
            problems = D2S_Checker.D2S_checkFile(positionals[0], source)
        except Exception as ex:
            print("ERROR " + positionals[0] + ": " + type(ex).__name__ + ": " + str(ex))
            D2S_Program.D2S_writeError("Check failed: " + positionals[0] + ": " + type(ex).__name__ + ": " + str(ex))
            return D2S_Program.gl_RC_FAILED

        D2S_Program.D2S_writeInfo("Checked: " + positionals[0] + ", problems " + str(len(problems)))
        if len(problems) > 0:
            return D2S_Program.gl_RC_FAILED
        return D2S_Program.gl_RC_OK

    #--------------------------------------------------------------------
    #  D2S_checkFile / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Checks: the model is readable, every edge end exists, and (p_source <> "") the embedded model equals the source.
    # Prints the summary and each problem. Returns the problems. Throws ValueError or ET.ParseError for a file that cannot be read.
    @staticmethod
    def D2S_checkFile(p_path: str, p_source: str) -> List[str]:
        problems: List[str] = []
        doc: D2S_SourceDoc = D2S_Source.D2S_readSource(p_path)
        diagrams: List[ET.Element] = doc.gl_mxfile.findall("diagram")
        totalVertices: int = 0
        totalEdges: int = 0

        for i in range(len(diagrams)):
            cells: Dict[str, D2S_Cell] = D2S_Model.D2S_loadCells(D2S_Source.D2S_decodeDiagram(diagrams[i])).gl_cells
            for cell in cells.values():
                totalVertices += 1 if cell.gl_isVertex else 0
                totalEdges += 1 if cell.gl_isEdge else 0
                if not cell.gl_isEdge:
                    continue
                for end in (cell.gl_source, cell.gl_target):
                    if end and end not in cells:
                        problems.append("page %d: edge %s points to missing cell %s" % (i + 1, cell.gl_id, end))
        if p_source != "":
            if D2S_Source.D2S_readSource(p_source).gl_xml != doc.gl_xml:
                problems.append("embedded model differs from %s" % p_source)

        print("%s: pages %d, vertices %d, edges %d, problems %d" % (p_path, len(diagrams), totalVertices, totalEdges, len(problems)))
        for problem in problems:
            print("  PROBLEM " + problem)
        return problems


# ================================================================ input
# Reads draw.io files: .drawio, .dio, .xml (plain or compressed) and the model in a .drawio.svg.
class D2S_Source:

    #--------------------------------------------------------------------
    #  D2S_readSource / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # A bare <mxGraphModel> is wrapped into <mxfile><diagram>. Throws ValueError for a file that is not draw.io.
    @staticmethod
    def D2S_readSource(p_path: str) -> D2S_SourceDoc:
        doc: D2S_SourceDoc = D2S_SourceDoc()
        raw: str = ""

        with open(p_path, encoding="utf-8-sig") as f:
            raw = f.read()
        if p_path.lower().endswith(".svg"):
            svg: ET.Element = ET.fromstring(raw)
            content: str = svg.get("content")
            if not content:
                raise ValueError("%s has no draw.io model (no 'content' attribute)" % p_path)
            # Old draw.io versions write the model base64 coded.
            if not content.lstrip().startswith("<"):
                content = urllib.parse.unquote(base64.b64decode(content).decode("utf-8"))
            raw = content
        raw = raw.replace("\r\n", "\n").strip()

        root: ET.Element = ET.fromstring(raw)
        if root.tag == "mxGraphModel":
            doc.gl_xml = '<mxfile host="mx2svg"><diagram id="page-1" name="Page-1">%s</diagram></mxfile>' % raw
            doc.gl_mxfile = ET.fromstring(doc.gl_xml)
            return doc
        if root.tag != "mxfile":
            raise ValueError("not a draw.io file: root element <%s>" % root.tag)
        doc.gl_xml = raw
        doc.gl_mxfile = root
        return doc

    # Returns the <mxGraphModel> of a <diagram>. Compressed form: base64, then raw deflate, then URL coding.
    @staticmethod
    def D2S_decodeDiagram(p_diagram: ET.Element) -> ET.Element:
        model: ET.Element = p_diagram.find("mxGraphModel")
        text: str = (p_diagram.text or "").strip()
        xml: str = ""

        if model is not None:
            return model
        if not text:
            raise ValueError("empty <diagram> '%s'" % p_diagram.get("name", ""))
        data: bytes = base64.b64decode(text)
        try:
            xml = zlib.decompress(data, -15).decode("utf-8")
        except zlib.error:
            xml = data.decode("utf-8")
        xml = urllib.parse.unquote(xml)
        return ET.fromstring(xml)


# ================================================================ model
# Cells, styles, colors and geometry of the draw.io model.
class D2S_Model:
    # Characters allowed in a color that goes into an SVG attribute: #RRGGBB, names, rgb(...), hsl(...).
    gl_SAFE_COLOR: re.Pattern = re.compile(r"^[#A-Za-z0-9(),.%\s-]+$")

    #--------------------------------------------------------------------
    #  D2S_loadCells / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # UserObject / object: the label is an attribute, the cell is the inner mxCell.
    # placeholders=1: %name% in the label is replaced by D2S_resolvePlaceholders. A cell without id is skipped.
    @staticmethod
    def D2S_loadCells(p_model: ET.Element) -> D2S_CellSet:
        cellSet: D2S_CellSet = D2S_CellSet()
        root: ET.Element = p_model.find("root")

        if root is None:
            return cellSet
        for el in root:
            mx: ET.Element = el
            value: str = el.get("value", "")
            attributes: Dict[str, str] = {}
            if el.tag != "mxCell":
                mx = el.find("mxCell")
                if mx is None:
                    continue
                value = el.get("label", "")
                attributes = dict(el.attrib)

            cell: D2S_Cell = D2S_Cell()
            cell.gl_tag = el.tag
            cell.gl_value = value or ""
            cell.gl_attributes = attributes
            cell.gl_hasPlaceholders = el.get("placeholders") == "1"
            cell.gl_isHiddenAttr = mx.get("visible") == "0"
            cell.gl_parent = mx.get("parent", "")
            cell.gl_style = D2S_Model.D2S_parseStyle(mx.get("style"))
            cell.gl_isVertex = mx.get("vertex") == "1"
            cell.gl_isEdge = mx.get("edge") == "1"
            cell.gl_source = mx.get("source", "")
            cell.gl_target = mx.get("target", "")
            D2S_Model.D2S_readGeometry(cell, mx.find("mxGeometry"))
            if el.get("id") is None:
                continue
            cell.gl_id = el.get("id")
            cellSet.gl_cells[cell.gl_id] = cell
            cellSet.gl_order.append(cell.gl_id)

        for cid in cellSet.gl_order:
            if cellSet.gl_cells[cid].gl_hasPlaceholders:
                D2S_Model.D2S_resolvePlaceholders(cellSet.gl_cells, cellSet.gl_cells[cid])
        return cellSet

    #--------------------------------------------------------------------
    #  D2S_resolvePlaceholders / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # %name% -> the attribute "name" of the cell, else of the nearest parent that has it (as draw.io does).
    # An unknown name stays as it is: %subnet%.2 -> 192.168.0.2 when the parent has subnet="192.168.0".
    @staticmethod
    def D2S_resolvePlaceholders(p_cells: Dict[str, D2S_Cell], p_cell: D2S_Cell) -> None:
        p_cell.gl_value = re.sub(r"%(\w+)%", lambda m: D2S_Model.D2S_findAttribute(p_cells, p_cell, m.group(1), m.group(0)), p_cell.gl_value)

    # Attribute p_name of p_cell or of its parents. p_default when no cell has it.
    @staticmethod
    def D2S_findAttribute(p_cells: Dict[str, D2S_Cell], p_cell: D2S_Cell, p_name: str, p_default: str) -> str:
        cell: D2S_Cell = p_cell
        seen: Set[str] = set()

        while cell is not None and cell.gl_id not in seen:
            seen.add(cell.gl_id)
            if p_name in cell.gl_attributes and p_name not in ("label", "placeholders", "id"):
                return cell.gl_attributes[p_name]
            cell = p_cells.get(cell.gl_parent)
        return p_default

    # Fills position, size, waypoints and end points of p_cell from <mxGeometry>. None: no geometry.
    @staticmethod
    def D2S_readGeometry(p_cell: D2S_Cell, p_geometry: ET.Element) -> None:
        if p_geometry is None:
            return
        p_cell.gl_x = D2S_Model.D2S_toNumber(p_geometry.get("x"), 0.0)
        p_cell.gl_y = D2S_Model.D2S_toNumber(p_geometry.get("y"), 0.0)
        p_cell.gl_w = D2S_Model.D2S_toNumber(p_geometry.get("width"), 0.0)
        p_cell.gl_h = D2S_Model.D2S_toNumber(p_geometry.get("height"), 0.0)
        p_cell.gl_isRelative = p_geometry.get("relative") == "1"
        for p in p_geometry.findall("mxPoint"):
            point: D2S_Point = (D2S_Model.D2S_toNumber(p.get("x"), 0.0), D2S_Model.D2S_toNumber(p.get("y"), 0.0))
            if p.get("as") == "offset":
                p_cell.gl_offset = point
            elif p.get("as") == "sourcePoint":
                p_cell.gl_sourcePoint = point
            elif p.get("as") == "targetPoint":
                p_cell.gl_targetPoint = point
        points: ET.Element = p_geometry.find("Array")
        if points is not None:
            p_cell.gl_points = [(D2S_Model.D2S_toNumber(p.get("x"), 0.0), D2S_Model.D2S_toNumber(p.get("y"), 0.0)) for p in points.findall("mxPoint")]

    # "rounded=1;ellipse" -> {"rounded": "1", "ellipse": "1", "_base": "ellipse"}. "_base" is the first word without "=".
    @staticmethod
    def D2S_parseStyle(p_style: str) -> Dict[str, str]:
        style: Dict[str, str] = {}

        for part in (p_style or "").split(";"):
            part = part.strip()
            if not part:
                continue
            if "=" in part:
                style[part.split("=", 1)[0].strip()] = part.split("=", 1)[1].strip()
            else:
                style[part] = "1"
                style.setdefault("_base", part)
        return style

    # Number of a text. A missing or wrong text gives p_default.
    @staticmethod
    def D2S_toNumber(p_value: str, p_default: float) -> float:
        try:
            return float(p_value)
        except (TypeError, ValueError):
            return p_default

    # Style color -> SVG color. "" -> p_default, "none" -> none, "default" -> p_default, light-dark(a,b) -> a.
    # 2026-12-08: a value with other characters than gl_SAFE_COLOR (a quote, "=", "<", ...) gives p_default:
    # the value goes into an SVG attribute, and fillColor=red" onload="... must not add an attribute.
    @staticmethod
    def D2S_toColor(p_value: str, p_default: str) -> str:
        color: str = ""

        if p_value is None or p_value == "":
            return p_default
        if p_value in ("none", "default"):
            return "none" if p_value == "none" else p_default
        m: re.Match = re.match(r"light-dark\(\s*([^,]+),", p_value)
        color = m.group(1).strip() if m else p_value
        if not D2S_Model.gl_SAFE_COLOR.match(color):
            return p_default
        return color

    #--------------------------------------------------------------------
    #  D2S_toImageHref / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # image=data:<mime>,<data> -> data URI for <image href>. "" for every other value (URL, path, unknown type).
    # draw.io writes base64 data without ";base64" (";" separates the style): data:image/svg+xml,PHN2Zy... -> ...;base64,PHN2Zy...
    @staticmethod
    def D2S_toImageHref(p_value: str) -> str:
        m: re.Match = re.match(r"data:(image/(?:png|jpeg|jpg|gif|svg\+xml|webp|bmp))(;base64)?,(.*)$", p_value or "", re.S)
        payload: str = ""

        if not m:
            return ""
        payload = m.group(3)
        if m.group(2) or re.fullmatch(r"[A-Za-z0-9+/=\s]+", payload):
            return "data:" + m.group(1) + ";base64," + re.sub(r"\s", "", payload)
        return "data:" + m.group(1) + "," + urllib.parse.quote(urllib.parse.unquote(payload), safe="")

    # dashPattern -> stroke-dasharray. Only numbers and spaces are kept. "" after the clean-up: p_default.
    @staticmethod
    def D2S_toDash(p_value: str, p_default: str) -> str:
        dash: str = re.sub(r"[^0-9. ]", "", p_value or "").strip()

        return dash if dash else p_default

    # Absolute position of the coordinate system of cell p_id: the sum of the positions of the parent vertices.
    @staticmethod
    def D2S_origin(p_cells: Dict[str, D2S_Cell], p_id: str) -> D2S_Point:
        ox: float = 0.0
        oy: float = 0.0
        cell: D2S_Cell = p_cells.get(p_id)
        seen: Set[str] = set()

        while cell is not None and cell.gl_id not in seen:
            seen.add(cell.gl_id)
            if cell.gl_isVertex and not cell.gl_isRelative:
                ox += cell.gl_x
                oy += cell.gl_y
            cell = p_cells.get(cell.gl_parent)
        return (ox, oy)

    @staticmethod
    def D2S_absBox(p_cells: Dict[str, D2S_Cell], p_cell: D2S_Cell) -> D2S_Box:
        origin: D2S_Point = D2S_Model.D2S_origin(p_cells, p_cell.gl_parent)
        box: D2S_Box = D2S_Box()

        box.gl_x = origin[0] + p_cell.gl_x
        box.gl_y = origin[1] + p_cell.gl_y
        box.gl_w = p_cell.gl_w
        box.gl_h = p_cell.gl_h
        return box

    # True when the cell or one of its parents has the style visible=0 or the attribute visible="0" (hidden layer).
    @staticmethod
    def D2S_isHidden(p_cells: Dict[str, D2S_Cell], p_cell: D2S_Cell) -> bool:
        cell: D2S_Cell = p_cell
        seen: Set[str] = set()

        while cell is not None and cell.gl_id not in seen:
            seen.add(cell.gl_id)
            if cell.gl_isHiddenAttr or cell.gl_style.get("visible") == "0":
                return True
            cell = p_cells.get(cell.gl_parent)
        return False

    # Point at the part p_t (0..1) of the length of the path.
    @staticmethod
    def D2S_pointAt(p_path: List[D2S_Point], p_t: float) -> D2S_Point:
        lengths: List[float] = [math.dist(p_path[i], p_path[i + 1]) for i in range(len(p_path) - 1)]
        total: float = sum(lengths)
        d: float = 0.0

        if total == 0:
            return p_path[0]
        d = total * min(max(p_t, 0.0), 1.0)
        for i in range(len(lengths)):
            if d <= lengths[i] and lengths[i] > 0:
                f: float = d / lengths[i]
                return (p_path[i][0] + (p_path[i + 1][0] - p_path[i][0]) * f, p_path[i][1] + (p_path[i + 1][1] - p_path[i][1]) * f)
            d -= lengths[i]
        return p_path[-1]


# ================================================================ labels
# Label text: HTML subset to lines, word wrap, SVG <text>.
class D2S_Labels:
    gl_DEFAULT_FONT: str = "Helvetica, Arial, sans-serif"
    # Line height / font size.
    gl_LINE_HEIGHT: float = 1.2
    # Average glyph width / font size: text widths are estimates.
    gl_CHAR_WIDTH: float = 0.56
    gl_BLOCK_TAGS: Tuple[str, ...] = ("div", "p", "li", "h1", "h2", "h3", "h4", "tr")
    gl_HEADING_SIZES: Dict[str, float] = {"h1": 2.0, "h2": 1.5, "h3": 1.17, "h4": 1.0}
    gl_TAG_REGEX: re.Pattern = re.compile(r"<\s*(/?)\s*([a-zA-Z0-9]+)([^>]*?)/?>")

    #--------------------------------------------------------------------
    #  D2S_parseLabel / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # html<>1: one line per "\n". html=1: tags br, div, p, li, h1..h4, tr make lines; b, i, u, font, span and the CSS
    # font-size, font-weight, font-style, color, white-space:nowrap, margin-top give the format. Empty lines are removed.
    @staticmethod
    def D2S_parseLabel(p_value: str, p_style: Dict[str, str], p_baseSize: float) -> List[D2S_Line]:
        fontStyle: int = int(D2S_Model.D2S_toNumber(p_style.get("fontStyle"), 0))
        lines: List[D2S_Line] = []
        cur: D2S_Line = None
        tagStack: List[str] = []
        stateStack: List[D2S_LabelState] = []
        state: D2S_LabelState = D2S_LabelState()
        out: List[D2S_Line] = []

        state.gl_size = p_baseSize
        state.gl_isBold = bool(fontStyle & 1)
        state.gl_isItalic = bool(fontStyle & 2)
        state.gl_isUnderline = bool(fontStyle & 4)
        if not p_value:
            return []
        if p_style.get("html") != "1":
            for text in p_value.split("\n"):
                cur = D2S_Labels.D2S_newLine(lines, state, 0.0)
                cur.gl_isNoWrap = False
                cur.gl_runs.append(D2S_Labels.D2S_newRun(text, state.gl_isBold, state.gl_isItalic, state.gl_isUnderline, None))
            return lines

        for tok in re.split(r"(<[^>]+>)", p_value.replace("\r", "")):
            if not tok:
                continue
            if tok.startswith("<"):
                m: re.Match = D2S_Labels.gl_TAG_REGEX.match(tok)
                if not m:
                    continue
                isClosing: bool = m.group(1) != ""
                tag: str = m.group(2).lower()
                if tag == "br":
                    cur = D2S_Labels.D2S_newLine(lines, state, 0.0)
                    continue
                if isClosing:
                    for i in range(len(tagStack) - 1, -1, -1):
                        if tagStack[i] == tag:
                            state = D2S_Labels.D2S_copyState(stateStack[i])
                            del tagStack[i:]
                            del stateStack[i:]
                            break
                    if tag in D2S_Labels.gl_BLOCK_TAGS:
                        cur = None
                    continue
                tagStack.append(tag)
                stateStack.append(D2S_Labels.D2S_copyState(state))
                D2S_Labels.D2S_applyTag(state, tag, m.group(3), p_baseSize)
                if tag in D2S_Labels.gl_BLOCK_TAGS:
                    marginMatch: re.Match = re.search(r"margin-top:\s*([\d.]+)px", D2S_Labels.D2S_getCss(m.group(3)))
                    cur = D2S_Labels.D2S_newLine(lines, state, float(marginMatch.group(1)) if marginMatch else 0.0)
                    if tag == "li":
                        cur.gl_runs.append(D2S_Labels.D2S_newRun("\u2022 ", state.gl_isBold, state.gl_isItalic, False, state.gl_color))
                continue

            text: str = html.unescape(tok).replace("\n", " ").replace("\xa0", " ")
            if cur is None:
                if not text.strip():
                    continue
                cur = D2S_Labels.D2S_newLine(lines, state, 0.0)
            if len(cur.gl_runs) == 0:
                cur.gl_size = state.gl_size
            else:
                cur.gl_size = max(cur.gl_size, state.gl_size)
            cur.gl_runs.append(D2S_Labels.D2S_newRun(text, state.gl_isBold, state.gl_isItalic, state.gl_isUnderline, state.gl_color))

        for line in lines:
            if any(run.gl_text.strip() for run in line.gl_runs):
                line.gl_runs[0].gl_text = line.gl_runs[0].gl_text.lstrip()
                line.gl_runs[-1].gl_text = line.gl_runs[-1].gl_text.rstrip()
                out.append(line)
        return out

    # Changes p_state for the opening tag p_tag with the attributes p_attrs.
    @staticmethod
    def D2S_applyTag(p_state: D2S_LabelState, p_tag: str, p_attrs: str, p_baseSize: float) -> None:
        css: str = D2S_Labels.D2S_getCss(p_attrs)
        fontColor: re.Match = re.search(r'color\s*=\s*["\']([^"\']+)["\']', p_attrs)
        v: re.Match = None

        v = re.search(r"font-size:\s*([\d.]+)px", css)
        if v:
            p_state.gl_size = float(v.group(1))
        v = re.search(r"font-weight:\s*(\w+)", css)
        if v:
            p_state.gl_isBold = v.group(1) in ("bold", "bolder", "600", "700", "800", "900")
        v = re.search(r"font-style:\s*(\w+)", css)
        if v:
            p_state.gl_isItalic = v.group(1) == "italic"
        v = re.search(r"(?:^|;)\s*color:\s*([^;]+)", css)
        if v:
            p_state.gl_color = D2S_Model.D2S_toColor(v.group(1).strip(), None)
        if p_tag == "font" and fontColor:
            p_state.gl_color = D2S_Model.D2S_toColor(fontColor.group(1), None)
        if "white-space:nowrap" in css.replace(" ", ""):
            p_state.gl_isNoWrap = True
        if p_tag in ("b", "strong", "h1", "h2", "h3", "h4", "th"):
            p_state.gl_isBold = True
        if p_tag in ("i", "em"):
            p_state.gl_isItalic = True
        if p_tag == "u":
            p_state.gl_isUnderline = True
        if p_tag in D2S_Labels.gl_HEADING_SIZES:
            p_state.gl_size = D2S_Labels.gl_HEADING_SIZES[p_tag] * p_baseSize

    # Text of the style attribute of a tag. "": no style attribute.
    @staticmethod
    def D2S_getCss(p_attrs: str) -> str:
        m: re.Match = re.search(r'style\s*=\s*["\']([^"\']*)["\']', p_attrs)
        return m.group(1) if m else ""

    # New empty line with the size and nowrap of p_state, appended to p_lines.
    @staticmethod
    def D2S_newLine(p_lines: List[D2S_Line], p_state: D2S_LabelState, p_marginTop: float) -> D2S_Line:
        line: D2S_Line = D2S_Line()

        line.gl_size = p_state.gl_size
        line.gl_marginTop = p_marginTop
        line.gl_isNoWrap = p_state.gl_isNoWrap
        p_lines.append(line)
        return line

    @staticmethod
    def D2S_newRun(p_text: str, p_isBold: bool, p_isItalic: bool, p_isUnderline: bool, p_color: str) -> D2S_Run:
        run: D2S_Run = D2S_Run()

        run.gl_text = p_text
        run.gl_isBold = p_isBold
        run.gl_isItalic = p_isItalic
        run.gl_isUnderline = p_isUnderline
        run.gl_color = p_color
        return run

    @staticmethod
    def D2S_copyState(p_state: D2S_LabelState) -> D2S_LabelState:
        copy: D2S_LabelState = D2S_LabelState()

        copy.gl_size = p_state.gl_size
        copy.gl_isBold = p_state.gl_isBold
        copy.gl_isItalic = p_state.gl_isItalic
        copy.gl_isUnderline = p_state.gl_isUnderline
        copy.gl_color = p_state.gl_color
        copy.gl_isNoWrap = p_state.gl_isNoWrap
        return copy

    #--------------------------------------------------------------------
    #  D2S_wrapLines / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Greedy word wrap to p_maxWidth (estimated widths). A nowrap line and a line that fits stay as they are.
    # p_maxWidth <= 10: no wrap. The margin-top of a line goes to its first part only.
    @staticmethod
    def D2S_wrapLines(p_lines: List[D2S_Line], p_maxWidth: float) -> List[D2S_Line]:
        out: List[D2S_Line] = []

        if p_maxWidth <= 10:
            return p_lines
        for line in p_lines:
            words: List[D2S_Run] = []
            for run in line.gl_runs:
                for part in re.split(r"(\s+)", run.gl_text):
                    if part:
                        words.append(D2S_Labels.D2S_newRun(part, run.gl_isBold, run.gl_isItalic, run.gl_isUnderline, run.gl_color))
            if line.gl_isNoWrap or sum(D2S_Labels.D2S_textWidth(w.gl_text, line.gl_size) for w in words) <= p_maxWidth:
                out.append(line)
                continue

            cur: List[D2S_Run] = []
            curWidth: float = 0.0
            isFirst: bool = True
            for word in words:
                width: float = D2S_Labels.D2S_textWidth(word.gl_text, line.gl_size)
                if cur and not word.gl_text.isspace() and curWidth + width > p_maxWidth:
                    while cur and cur[-1].gl_text.isspace():
                        cur.pop()
                    out.append(D2S_Labels.D2S_partLine(line, isFirst, cur))
                    isFirst = False
                    cur = []
                    curWidth = 0.0
                if not cur and word.gl_text.isspace():
                    continue
                cur.append(word)
                curWidth += width
            if cur:
                out.append(D2S_Labels.D2S_partLine(line, isFirst, cur))
        return out

    # Part of a wrapped line: same size and nowrap, margin-top only for the first part.
    @staticmethod
    def D2S_partLine(p_line: D2S_Line, p_isFirst: bool, p_runs: List[D2S_Run]) -> D2S_Line:
        line: D2S_Line = D2S_Line()

        line.gl_size = p_line.gl_size
        line.gl_marginTop = p_line.gl_marginTop if p_isFirst else 0.0
        line.gl_isNoWrap = p_line.gl_isNoWrap
        line.gl_runs = p_runs
        return line

    @staticmethod
    def D2S_textWidth(p_text: str, p_size: float) -> float:
        return len(p_text) * p_size * D2S_Labels.gl_CHAR_WIDTH

    @staticmethod
    def D2S_linesHeight(p_lines: List[D2S_Line]) -> float:
        return sum(line.gl_size * D2S_Labels.gl_LINE_HEIGHT + line.gl_marginTop for line in p_lines)

    @staticmethod
    def D2S_linesWidth(p_lines: List[D2S_Line]) -> float:
        return max((sum(D2S_Labels.D2S_textWidth(run.gl_text, line.gl_size) for run in line.gl_runs) for line in p_lines), default=0)

    #--------------------------------------------------------------------
    #  D2S_svgText / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # One <text> per line, one <tspan> per run. p_yTop: top of the first line. p_rotate "": no rotation, else "deg cx cy".
    @staticmethod
    def D2S_svgText(p_lines: List[D2S_Line], p_x: float, p_yTop: float, p_anchor: str, p_fill: str, p_family: str, p_rotate: str) -> List[str]:
        out: List[str] = []
        y: float = p_yTop
        rotate: str = ' transform="rotate(%s)"' % p_rotate if p_rotate else ""

        for line in p_lines:
            y += line.gl_marginTop + line.gl_size * D2S_Labels.gl_LINE_HEIGHT
            spans: List[str] = []
            for run in line.gl_runs:
                attrs: str = ""
                if run.gl_isBold:
                    attrs += ' font-weight="bold"'
                if run.gl_isItalic:
                    attrs += ' font-style="italic"'
                if run.gl_isUnderline:
                    attrs += ' text-decoration="underline"'
                if run.gl_color:
                    attrs += ' fill="%s"' % html.escape(run.gl_color)
                spans.append("<tspan%s>%s</tspan>" % (attrs, html.escape(run.gl_text)))
            out.append('<text x="%.1f" y="%.1f" font-size="%.2f" text-anchor="%s" fill="%s" font-family="%s" '
                       'xml:space="preserve"%s>%s</text>'
                       % (p_x, y - line.gl_size * 0.3, line.gl_size, p_anchor, html.escape(p_fill), html.escape(p_family), rotate, "".join(spans)))
        return out


# ================================================================ renderer
# Renders the vertices of one page to SVG elements. Edges: D2S_Edges.
class D2S_Renderer:

    #--------------------------------------------------------------------
    #  D2S_run / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Returns the SVG elements of the page in document order. Layers (cells under the root) and hidden cells are not drawn.
    # All edge paths are made first: the label of an edge (a child cell) can come before the edge in the document.
    @staticmethod
    def D2S_run(p_state: D2S_RenderState) -> List[str]:
        body: List[str] = []
        cells: Dict[str, D2S_Cell] = p_state.gl_cells
        layerIds: Set[str] = {cid for cid in p_state.gl_order if cells[cid].gl_parent in ("", "0") or cells[cid].gl_parent not in cells}

        for cid in p_state.gl_order:
            if cells[cid].gl_isEdge:
                cells[cid].gl_path = D2S_Edges.D2S_edgePath(p_state, cells[cid])
        for cid in p_state.gl_order:
            cell: D2S_Cell = cells[cid]
            if cid in layerIds or D2S_Model.D2S_isHidden(cells, cell):
                continue
            if cell.gl_isVertex:
                body += D2S_Renderer.D2S_renderVertex(p_state, cell)
            elif cell.gl_isEdge:
                body += D2S_Edges.D2S_renderEdge(p_state, cell)
        return body

    #--------------------------------------------------------------------
    #  D2S_renderVertex / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Shape from "shape=" or the first style word. An unknown shape is drawn as a rectangle, with a warning.
    # A relative child of an edge is the edge label.
    @staticmethod
    def D2S_renderVertex(p_state: D2S_RenderState, p_cell: D2S_Cell) -> List[str]:
        style: Dict[str, str] = p_cell.gl_style
        parent: D2S_Cell = p_state.gl_cells.get(p_cell.gl_parent)
        out: List[str] = []

        if p_cell.gl_isRelative and parent is not None and parent.gl_isEdge:
            return D2S_Edges.D2S_edgeChildLabel(p_state, p_cell)
        box: D2S_Box = D2S_Model.D2S_absBox(p_state.gl_cells, p_cell)
        x: float = box.gl_x
        y: float = box.gl_y
        w: float = box.gl_w
        h: float = box.gl_h
        if w <= 0 and h <= 0:
            return []

        base: str = style.get("_base", "")
        shape: str = style.get("shape", base if base not in ("text", "label", "edgeLabel", "verticalLabel", "image") else "")
        isText: bool = base == "text" or shape == "text"
        isImage: bool = base == "image" or shape == "image"
        fill: str = D2S_Model.D2S_toColor(style.get("fillColor"), "none" if isText or isImage else "#FFFFFF")
        stroke: str = D2S_Model.D2S_toColor(style.get("strokeColor"), "none" if isText or isImage else "#000000")
        if base == "group" or shape == "group":
            fill = D2S_Model.D2S_toColor(style.get("fillColor"), "none")
            stroke = D2S_Model.D2S_toColor(style.get("strokeColor"), "none")
        sw: float = D2S_Model.D2S_toNumber(style.get("strokeWidth"), 1)
        common: str = 'fill="%s" stroke="%s" stroke-width="%.1f"' % (fill, stroke, sw)
        if style.get("dashed") == "1":
            common += ' stroke-dasharray="%s"' % D2S_Model.D2S_toDash(style.get("dashPattern"), "3 3")
        if style.get("opacity"):
            common += ' opacity="%.2f"' % (D2S_Model.D2S_toNumber(style["opacity"], 100) / 100)
        labelBox: D2S_Box = D2S_Model.D2S_absBox(p_state.gl_cells, p_cell)
        rotation: float = D2S_Model.D2S_toNumber(style.get("rotation"), 0)
        D2S_Renderer.D2S_extend(p_state, x, y, x + w, y + h)

        if isImage:
            out += D2S_Renderer.D2S_image(p_state, p_cell, box, fill, stroke, common)
        elif shape in ("ellipse", "doubleEllipse") or base == "ellipse":
            out.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" %s/>' % (x + w / 2, y + h / 2, w / 2, h / 2, common))
        elif shape == "rhombus" or base == "rhombus":
            out.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" %s/>'
                       % (x + w / 2, y, x + w, y + h / 2, x + w / 2, y + h, x, y + h / 2, common))
        elif shape == "triangle" or base == "triangle":
            out.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" %s/>' % (x, y, x + w, y + h / 2, x, y + h, common))
        elif shape == "hexagon":
            s: float = w * D2S_Model.D2S_toNumber(style.get("size"), 0.25) if style.get("fixedSize") != "1" else D2S_Model.D2S_toNumber(style.get("size"), 20)
            out.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" %s/>'
                       % (x + s, y, x + w - s, y, x + w, y + h / 2, x + w - s, y + h, x + s, y + h, x, y + h / 2, common))
        elif shape == "parallelogram":
            s: float = w * D2S_Model.D2S_toNumber(style.get("size"), 0.2) if style.get("fixedSize") != "1" else D2S_Model.D2S_toNumber(style.get("size"), 20)
            out.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" %s/>'
                       % (x + s, y, x + w, y, x + w - s, y + h, x, y + h, common))
        elif shape in ("cylinder3", "cylinder", "datastore"):
            s: float = D2S_Model.D2S_toNumber(style.get("size"), 15) if shape == "cylinder3" else min(h * 0.15, 20)
            rx: float = w / 2
            out.append('<path d="M%.1f,%.1f A%.1f,%.1f 0 0 1 %.1f,%.1f L%.1f,%.1f A%.1f,%.1f 0 0 1 %.1f,%.1f Z" %s/>'
                       % (x, y + s, rx, s, x + w, y + s, x + w, y + h - s, rx, s, x, y + h - s, common))
            out.append('<path d="M%.1f,%.1f A%.1f,%.1f 0 0 0 %.1f,%.1f" fill="none" stroke="%s" stroke-width="%.1f"/>'
                       % (x, y + s, rx, s, x + w, y + s, stroke, sw))
            if style.get("boundedLbl") == "1":
                labelBox.gl_y = y + 2 * s
                labelBox.gl_h = h - 2 * s
        elif shape == "note":
            s: float = D2S_Model.D2S_toNumber(style.get("size"), 30)
            out.append('<path d="M%.1f,%.1f L%.1f,%.1f L%.1f,%.1f L%.1f,%.1f L%.1f,%.1f Z" %s/>'
                       % (x, y, x + w - s, y, x + w, y + s, x + w, y + h, x, y + h, common))
            out.append('<path d="M%.1f,%.1f L%.1f,%.1f L%.1f,%.1f" fill="none" stroke="%s" stroke-width="%.1f"/>'
                       % (x + w - s, y, x + w - s, y + s, x + w, y + s, stroke, sw))
        elif shape == "swimlane" or base == "swimlane":
            out += D2S_Renderer.D2S_swimlane(p_state, p_cell, box, fill, stroke, sw)
            return D2S_Renderer.D2S_rotated(out, rotation, box)
        elif shape in ("", "rect", "rectangle", "label", "text", "group", "process", "partialRectangle"):
            if fill != "none" or stroke != "none":
                out.append(D2S_Renderer.D2S_rect(box, style, common))
        else:
            D2S_Renderer.D2S_warn(p_state, "shape '%s' drawn as a rectangle" % shape)
            out.append(D2S_Renderer.D2S_rect(box, style, common))

        if not isImage and style.get("image"):
            D2S_Renderer.D2S_warn(p_state, "images are not embedded (cell %s)" % p_cell.gl_id)
        out += D2S_Renderer.D2S_vertexLabel(p_state, p_cell, labelBox, style)
        return D2S_Renderer.D2S_rotated(out, rotation, box)

    #--------------------------------------------------------------------
    #  D2S_image / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Image cell (style "image" or shape=image). Fill and frame only when the style gives them.
    # image=data:... is embedded as <image>: no network needed. imageAspect=0: stretched, else the aspect ratio is kept.
    # Other image addresses (URL, relative path): a dashed gray placeholder frame and a warning.
    @staticmethod
    def D2S_image(p_state: D2S_RenderState, p_cell: D2S_Cell, p_box: D2S_Box, p_fill: str, p_stroke: str, p_common: str) -> List[str]:
        style: Dict[str, str] = p_cell.gl_style
        href: str = D2S_Model.D2S_toImageHref(style.get("image"))
        aspect: str = "none" if style.get("imageAspect") == "0" else "xMidYMid meet"
        out: List[str] = []

        if p_fill != "none" or p_stroke != "none":
            out.append(D2S_Renderer.D2S_rect(p_box, style, p_common))
        if href == "":
            D2S_Renderer.D2S_warn(p_state, "images are not embedded (cell %s)" % p_cell.gl_id)
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="#999999" stroke-width="1.0" stroke-dasharray="4 3"/>'
                       % (p_box.gl_x, p_box.gl_y, p_box.gl_w, p_box.gl_h))
            return out
        out.append('<image x="%.1f" y="%.1f" width="%.1f" height="%.1f" preserveAspectRatio="%s" href="%s"/>'
                   % (p_box.gl_x, p_box.gl_y, p_box.gl_w, p_box.gl_h, aspect, html.escape(href, quote=True)))
        return out

    # Puts p_out into a group rotated around the center of p_box. p_rotation 0: p_out as it is.
    @staticmethod
    def D2S_rotated(p_out: List[str], p_rotation: float, p_box: D2S_Box) -> List[str]:
        if not p_rotation:
            return p_out
        return (['<g transform="rotate(%.1f %.1f %.1f)">' % (p_rotation, p_box.gl_x + p_box.gl_w / 2, p_box.gl_y + p_box.gl_h / 2)]
                + p_out + ["</g>"])

    # Rectangle. rounded=1: arcSize is a percent of the short side, or with absoluteArcSize=1 the diameter in px.
    @staticmethod
    def D2S_rect(p_box: D2S_Box, p_style: Dict[str, str], p_common: str) -> str:
        r: float = 0.0

        if p_style.get("rounded") == "1":
            if p_style.get("absoluteArcSize") == "1":
                r = D2S_Model.D2S_toNumber(p_style.get("arcSize"), 20) / 2
            else:
                r = min(p_box.gl_w, p_box.gl_h) * D2S_Model.D2S_toNumber(p_style.get("arcSize"), 15) / 100
        return '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" %s/>' % (p_box.gl_x, p_box.gl_y, p_box.gl_w, p_box.gl_h, r, p_common)

    #--------------------------------------------------------------------
    #  D2S_swimlane / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Body fill, header (startSize) clipped to the frame, separator line, frame. horizontal=0: header on the left, label turned -90 deg.
    @staticmethod
    def D2S_swimlane(p_state: D2S_RenderState, p_cell: D2S_Cell, p_box: D2S_Box, p_fill: str, p_stroke: str, p_sw: float) -> List[str]:
        style: Dict[str, str] = p_cell.gl_style
        x: float = p_box.gl_x
        y: float = p_box.gl_y
        w: float = p_box.gl_w
        h: float = p_box.gl_h
        start: float = D2S_Model.D2S_toNumber(style.get("startSize"), 23)
        isHorizontal: bool = style.get("horizontal", "1") != "0"
        bodyFill: str = D2S_Model.D2S_toColor(style.get("swimlaneFillColor"), "none")
        r: float = 0.0
        dash: str = ' stroke-dasharray="%s"' % D2S_Model.D2S_toDash(style.get("dashPattern"), "3 3") if style.get("dashed") == "1" else ""
        clip: str = "clip_%s" % re.sub(r"\W", "_", p_cell.gl_id)
        out: List[str] = []

        if style.get("rounded") == "1":
            if style.get("absoluteArcSize") == "1":
                r = D2S_Model.D2S_toNumber(style.get("arcSize"), 15) / 2
            else:
                r = min(w, h, start * 2) * D2S_Model.D2S_toNumber(style.get("arcSize"), 15) / 100

        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" stroke="none"/>' % (x, y, w, h, r, bodyFill))
        out.append('<clipPath id="%s"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f"/></clipPath>' % (clip, x, y, w, h, r))
        if isHorizontal:
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" clip-path="url(#%s)"/>' % (x, y, w, start, p_fill, clip))
            if h > start + 0.5:
                out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%.1f"/>' % (x, y + start, x + w, y + start, p_stroke, p_sw))
        else:
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" clip-path="url(#%s)"/>' % (x, y, start, h, p_fill, clip))
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%.1f"/>' % (x + start, y, x + start, y + h, p_stroke, p_sw))
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="none" stroke="%s" stroke-width="%.1f"%s/>' % (x, y, w, h, r, p_stroke, p_sw, dash))

        if isHorizontal:
            headerBox: D2S_Box = D2S_Box()
            headerBox.gl_x = x
            headerBox.gl_y = y
            headerBox.gl_w = w
            headerBox.gl_h = start
            headerStyle: Dict[str, str] = dict(style)
            headerStyle.setdefault("verticalAlign", "middle")
            out += D2S_Renderer.D2S_vertexLabel(p_state, p_cell, headerBox, headerStyle)
        else:
            lines: List[D2S_Line] = D2S_Labels.D2S_parseLabel(p_cell.gl_value, style, D2S_Model.D2S_toNumber(style.get("fontSize"), 12))
            cx: float = x + start / 2
            cy: float = y + h / 2
            out += D2S_Labels.D2S_svgText(lines, cx, cy - D2S_Labels.D2S_linesHeight(lines) / 2, "middle", D2S_Model.D2S_toColor(style.get("fontColor"), "#000000"),
                                          style.get("fontFamily", D2S_Labels.gl_DEFAULT_FONT), "-90 %.1f %.1f" % (cx, cy))
        return out

    #--------------------------------------------------------------------
    #  D2S_vertexLabel / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Label in p_box with align, verticalAlign, spacing*, labelPosition, verticalLabelPosition, labelBackgroundColor.
    # whiteSpace=wrap wraps only a label in the center position.
    @staticmethod
    def D2S_vertexLabel(p_state: D2S_RenderState, p_cell: D2S_Cell, p_box: D2S_Box, p_style: Dict[str, str]) -> List[str]:
        x: float = p_box.gl_x
        y: float = p_box.gl_y
        w: float = p_box.gl_w
        h: float = p_box.gl_h
        out: List[str] = []

        if p_style.get("noLabel") == "1":
            return []
        lines: List[D2S_Line] = D2S_Labels.D2S_parseLabel(p_cell.gl_value, p_style, D2S_Model.D2S_toNumber(p_style.get("fontSize"), 12))
        if len(lines) == 0:
            return []

        spacing: float = D2S_Model.D2S_toNumber(p_style.get("spacing"), 2)
        spacingLeft: float = D2S_Model.D2S_toNumber(p_style.get("spacingLeft"), 0) + spacing
        spacingRight: float = D2S_Model.D2S_toNumber(p_style.get("spacingRight"), 0) + spacing
        spacingTop: float = D2S_Model.D2S_toNumber(p_style.get("spacingTop"), 0) + spacing
        spacingBottom: float = D2S_Model.D2S_toNumber(p_style.get("spacingBottom"), 0) + spacing
        labelPosition: str = p_style.get("labelPosition", "center")
        verticalLabelPosition: str = p_style.get("verticalLabelPosition", "middle")
        if labelPosition == "left":
            x -= w
        elif labelPosition == "right":
            x += w
        if verticalLabelPosition == "top":
            y -= h
        elif verticalLabelPosition == "bottom":
            y += h
        if p_style.get("whiteSpace") == "wrap" and labelPosition == "center":
            lines = D2S_Labels.D2S_wrapLines(lines, w - spacingLeft - spacingRight)

        align: str = p_style.get("align", "center")
        verticalAlign: str = p_style.get("verticalAlign", "middle")
        textHeight: float = D2S_Labels.D2S_linesHeight(lines)
        textWidth: float = D2S_Labels.D2S_linesWidth(lines)
        ty: float = 0.0
        tx: float = 0.0
        anchor: str = ""
        if verticalAlign == "top":
            ty = y + spacingTop
        elif verticalAlign == "bottom":
            ty = y + h - spacingBottom - textHeight
        else:
            ty = y + spacingTop + (h - spacingTop - spacingBottom - textHeight) / 2
        if align == "left":
            tx, anchor = x + spacingLeft, "start"
        elif align == "right":
            tx, anchor = x + w - spacingRight, "end"
        else:
            tx, anchor = x + spacingLeft + (w - spacingLeft - spacingRight) / 2, "middle"

        background: str = D2S_Model.D2S_toColor(p_style.get("labelBackgroundColor"), "none")
        if background != "none":
            bx: float = tx - (textWidth / 2 if anchor == "middle" else (textWidth if anchor == "end" else 0))
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (bx - 2, ty, textWidth + 4, textHeight, background))
        D2S_Renderer.D2S_extend(p_state, tx - (textWidth if anchor != "start" else 0), ty, tx + textWidth, ty + textHeight)
        return out + D2S_Labels.D2S_svgText(lines, tx, ty, anchor, D2S_Model.D2S_toColor(p_style.get("fontColor"), "#000000"),
                                            p_style.get("fontFamily", D2S_Labels.gl_DEFAULT_FONT), "")

    # Adds a painted area to the picture bounds.
    @staticmethod
    def D2S_extend(p_state: D2S_RenderState, p_x0: float, p_y0: float, p_x1: float, p_y1: float) -> None:
        p_state.gl_xs += [p_x0, p_x1]
        p_state.gl_ys += [p_y0, p_y1]

    # Adds a warning once.
    @staticmethod
    def D2S_warn(p_state: D2S_RenderState, p_text: str) -> None:
        if p_text not in p_state.gl_warnings:
            p_state.gl_warnings.append(p_text)
            D2S_Program.D2S_writeLog("WARN " + p_text)


# ================================================================ edges
# Routes and renders the edges, their labels and the arrow markers.
class D2S_Edges:
    gl_ORTHOGONAL_STYLES: Tuple[str, ...] = ("orthogonalEdgeStyle", "elbowEdgeStyle", "entityRelationEdgeStyle")

    #--------------------------------------------------------------------
    #  D2S_renderEdge / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Path with curved=1 (quadratic curves through the waypoints), rounded=1 (round corners) or straight lines.
    # An edge without source, target and points is skipped with a warning. strokeColor=none: only the label.
    @staticmethod
    def D2S_renderEdge(p_state: D2S_RenderState, p_cell: D2S_Cell) -> List[str]:
        style: Dict[str, str] = p_cell.gl_style
        path: List[D2S_Point] = D2S_Edges.D2S_edgePath(p_state, p_cell)
        d: str = ""

        if path is None:
            D2S_Renderer.D2S_warn(p_state, "edge %s has no source/target and no points: skipped" % p_cell.gl_id)
            return []
        p_cell.gl_path = path
        for p in path:
            D2S_Renderer.D2S_extend(p_state, p[0], p[1], p[0], p[1])
        strokeColor: str = D2S_Model.D2S_toColor(style.get("strokeColor"), "#000000")
        if strokeColor == "none":
            return D2S_Edges.D2S_edgeLabel(p_state, p_cell, path)

        sw: float = D2S_Model.D2S_toNumber(style.get("strokeWidth"), 1)
        attrs: str = 'fill="none" stroke="%s" stroke-width="%.1f"' % (strokeColor, sw)
        if style.get("dashed") == "1":
            attrs += ' stroke-dasharray="%s"' % D2S_Model.D2S_toDash(style.get("dashPattern"), "6 4")
        if style.get("opacity"):
            attrs += ' opacity="%.2f"' % (D2S_Model.D2S_toNumber(style["opacity"], 100) / 100)
        endArrow: str = style.get("endArrow", "classic")
        startArrow: str = style.get("startArrow", "none")
        if endArrow and endArrow != "none":
            attrs += ' marker-end="url(#%s)"' % D2S_Edges.D2S_marker(p_state, endArrow, style.get("endFill", "1") != "0", strokeColor, sw)
        if startArrow and startArrow != "none":
            attrs += ' marker-start="url(#%s)"' % D2S_Edges.D2S_marker(p_state, startArrow, style.get("startFill", "1") != "0", strokeColor, sw)

        if style.get("curved") == "1" and len(path) > 2:
            d = "M%.1f,%.1f" % path[0]
            for i in range(1, len(path) - 2):
                d += " Q%.1f,%.1f %.1f,%.1f" % (path[i][0], path[i][1], (path[i][0] + path[i + 1][0]) / 2, (path[i][1] + path[i + 1][1]) / 2)
            d += " Q%.1f,%.1f %.1f,%.1f" % (path[-2][0], path[-2][1], path[-1][0], path[-1][1])
        elif style.get("rounded") == "1" and len(path) > 2:
            d = D2S_Edges.D2S_roundedPath(path, D2S_Model.D2S_toNumber(style.get("arcSize"), 20) / 2)
        else:
            d = "M" + " L".join("%.1f,%.1f" % p for p in path)
        return ['<path d="%s" %s/>' % (d, attrs)] + D2S_Edges.D2S_edgeLabel(p_state, p_cell, path)

    #--------------------------------------------------------------------
    #  D2S_edgePath / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Absolute path: start port, waypoints, end port. A port is exitX/Y or entryX/Y, else the point where the line
    # to the next point leaves the bounding box of the shape. Returns None when one end has no shape and no point.
    @staticmethod
    def D2S_edgePath(p_state: D2S_RenderState, p_cell: D2S_Cell) -> List[D2S_Point]:
        style: Dict[str, str] = p_cell.gl_style
        origin: D2S_Point = D2S_Model.D2S_origin(p_state.gl_cells, p_cell.gl_parent)
        points: List[D2S_Point] = [(origin[0] + px, origin[1] + py) for px, py in p_cell.gl_points]
        sourceBox: D2S_Box = D2S_Edges.D2S_terminalBox(p_state, p_cell.gl_source)
        targetBox: D2S_Box = D2S_Edges.D2S_terminalBox(p_state, p_cell.gl_target)
        sourcePoint: D2S_Point = None
        targetPoint: D2S_Point = None
        isOrtho: bool = style.get("edgeStyle") in D2S_Edges.gl_ORTHOGONAL_STYLES

        if p_cell.gl_sourcePoint:
            sourcePoint = (origin[0] + p_cell.gl_sourcePoint[0], origin[1] + p_cell.gl_sourcePoint[1])
        if p_cell.gl_targetPoint:
            targetPoint = (origin[0] + p_cell.gl_targetPoint[0], origin[1] + p_cell.gl_targetPoint[1])
        if sourceBox is None and sourcePoint is None or targetBox is None and targetPoint is None:
            return None

        first: D2S_Point = points[0] if points else D2S_Edges.D2S_center(targetBox, targetPoint)
        last: D2S_Point = points[-1] if points else D2S_Edges.D2S_center(sourceBox, sourcePoint)
        start: D2S_Point = D2S_Edges.D2S_port(sourceBox, style, "exit", first, sourcePoint, isOrtho)
        end: D2S_Point = D2S_Edges.D2S_port(targetBox, style, "entry", last, targetPoint, isOrtho)
        path: List[D2S_Point] = [start] + points + [end]
        if isOrtho:
            path = D2S_Edges.D2S_orthogonal(path, sourceBox, targetBox, not points, style)
        return path

    # Box of the vertex p_id. None: no such vertex (missing cell or an edge).
    @staticmethod
    def D2S_terminalBox(p_state: D2S_RenderState, p_id: str) -> D2S_Box:
        cell: D2S_Cell = p_state.gl_cells.get(p_id)

        if cell is None or not cell.gl_isVertex:
            return None
        return D2S_Model.D2S_absBox(p_state.gl_cells, cell)

    # Connection point on p_box toward p_toward. p_prefix "exit" or "entry". No box: p_fallback.
    @staticmethod
    def D2S_port(p_box: D2S_Box, p_style: Dict[str, str], p_prefix: str, p_toward: D2S_Point, p_fallback: D2S_Point, p_isOrtho: bool) -> D2S_Point:
        if p_box is None:
            return p_fallback
        if p_prefix + "X" in p_style:
            return (p_box.gl_x + p_box.gl_w * D2S_Model.D2S_toNumber(p_style[p_prefix + "X"], 0.0) + D2S_Model.D2S_toNumber(p_style.get(p_prefix + "Dx"), 0.0),
                    p_box.gl_y + p_box.gl_h * D2S_Model.D2S_toNumber(p_style[p_prefix + "Y"], 0.0) + D2S_Model.D2S_toNumber(p_style.get(p_prefix + "Dy"), 0.0))
        if p_isOrtho:
            if p_box.gl_x <= p_toward[0] <= p_box.gl_x + p_box.gl_w:
                return (p_toward[0], p_box.gl_y if p_toward[1] < p_box.gl_y else p_box.gl_y + p_box.gl_h)
            if p_box.gl_y <= p_toward[1] <= p_box.gl_y + p_box.gl_h:
                return (p_box.gl_x if p_toward[0] < p_box.gl_x else p_box.gl_x + p_box.gl_w, p_toward[1])
        return D2S_Edges.D2S_clipBox(p_box, p_toward)

    # Center of p_box. No box: p_fallback.
    @staticmethod
    def D2S_center(p_box: D2S_Box, p_fallback: D2S_Point) -> D2S_Point:
        if p_box is None:
            return p_fallback
        return (p_box.gl_x + p_box.gl_w / 2, p_box.gl_y + p_box.gl_h / 2)

    # Point where the line from the center of p_box to p_toward leaves p_box.
    @staticmethod
    def D2S_clipBox(p_box: D2S_Box, p_toward: D2S_Point) -> D2S_Point:
        cx: float = p_box.gl_x + p_box.gl_w / 2
        cy: float = p_box.gl_y + p_box.gl_h / 2
        dx: float = p_toward[0] - cx
        dy: float = p_toward[1] - cy

        if dx == 0 and dy == 0:
            return (cx, cy)
        t: float = min((p_box.gl_w / 2) / abs(dx) if dx else 1e18, (p_box.gl_h / 2) / abs(dy) if dy else 1e18)
        return (cx + dx * t, cy + dy * t)

    #--------------------------------------------------------------------
    #  D2S_orthogonal / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # p_isAuto (no waypoints, both ends are shapes, no exitX/entryX): a Z route, horizontal when the shapes are more apart
    # in x than in y. Else a corner is put between two points that differ in x and in y.
    @staticmethod
    def D2S_orthogonal(p_path: List[D2S_Point], p_sourceBox: D2S_Box, p_targetBox: D2S_Box, p_isAuto: bool, p_style: Dict[str, str]) -> List[D2S_Point]:
        out: List[D2S_Point] = [p_path[0]]

        if p_isAuto and p_sourceBox and p_targetBox and len(p_path) == 2 and "exitX" not in p_style and "entryX" not in p_style:
            return D2S_Edges.D2S_zRoute(p_sourceBox, p_targetBox)
        for p in p_path[1:]:
            q: D2S_Point = out[-1]
            if abs(q[0] - p[0]) > 0.5 and abs(q[1] - p[1]) > 0.5:
                out.append((p[0], q[1]))
            out.append(p)
        return out

    # Z route between two shapes. When the shapes overlap in y (or x), the route is one straight line in the middle of the overlap.
    @staticmethod
    def D2S_zRoute(p_sb: D2S_Box, p_tb: D2S_Box) -> List[D2S_Point]:
        scx: float = p_sb.gl_x + p_sb.gl_w / 2
        scy: float = p_sb.gl_y + p_sb.gl_h / 2
        tcx: float = p_tb.gl_x + p_tb.gl_w / 2
        tcy: float = p_tb.gl_y + p_tb.gl_h / 2

        if abs(tcx - scx) >= abs(tcy - scy):
            x0: float = p_sb.gl_x + p_sb.gl_w if tcx > scx else p_sb.gl_x
            x1: float = p_tb.gl_x if tcx > scx else p_tb.gl_x + p_tb.gl_w
            y0: float = scy
            y1: float = tcy
            if p_sb.gl_y <= tcy <= p_sb.gl_y + p_sb.gl_h and p_tb.gl_y <= scy <= p_tb.gl_y + p_tb.gl_h:
                y0 = y1 = (max(p_sb.gl_y, p_tb.gl_y) + min(p_sb.gl_y + p_sb.gl_h, p_tb.gl_y + p_tb.gl_h)) / 2
            mx: float = (x0 + x1) / 2
            return [(x0, y0), (mx, y0), (mx, y1), (x1, y1)]

        y0v: float = p_sb.gl_y + p_sb.gl_h if tcy > scy else p_sb.gl_y
        y1v: float = p_tb.gl_y if tcy > scy else p_tb.gl_y + p_tb.gl_h
        x0v: float = scx
        x1v: float = tcx
        if p_sb.gl_x <= tcx <= p_sb.gl_x + p_sb.gl_w and p_tb.gl_x <= scx <= p_tb.gl_x + p_tb.gl_w:
            x0v = x1v = (max(p_sb.gl_x, p_tb.gl_x) + min(p_sb.gl_x + p_sb.gl_w, p_tb.gl_x + p_tb.gl_w)) / 2
        my: float = (y0v + y1v) / 2
        return [(x0v, y0v), (x0v, my), (x1v, my), (x1v, y1v)]

    #--------------------------------------------------------------------
    #  D2S_marker / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Returns the id of the <marker> for an arrow; makes it once per arrow, fill and color. An unknown arrow is drawn
    # as "classic", with a warning. p_isFilled False: white inside.
    @staticmethod
    def D2S_marker(p_state: D2S_RenderState, p_kind: str, p_isFilled: bool, p_stroke: str, p_sw: float) -> str:
        key: str = p_kind + "|" + str(p_isFilled) + "|" + p_stroke
        markerId: str = "mk%d" % len(p_state.gl_markerIds)
        f: str = p_stroke if p_isFilled else "#FFFFFF"
        line: str = 'stroke="%s" stroke-width="%.1f" fill="none"' % (p_stroke, max(p_sw, 1))
        kind: str = p_kind

        if key in p_state.gl_markerIds:
            return p_state.gl_markerIds[key]
        # Arrow -> [width, height, SVG body]. The tip is at x = width, y = height / 2.
        shapes: Dict[str, list] = {
            "classic": [10, 10, '<path d="M0,0 L10,5 L0,10 L3,5 z" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "classicThin": [10, 8, '<path d="M0,0 L10,4 L0,8 L3,4 z" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "block": [10, 10, '<path d="M0,0 L10,5 L0,10 z" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "blockThin": [10, 8, '<path d="M0,0 L10,4 L0,8 z" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "open": [10, 10, '<path d="M0,0 L10,5 L0,10" %s/>' % line],
            "openThin": [10, 8, '<path d="M0,0 L10,4 L0,8" %s/>' % line],
            "diamond": [16, 10, '<path d="M0,5 L8,0 L16,5 L8,10 z" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "diamondThin": [16, 8, '<path d="M0,4 L8,0 L16,4 L8,8 z" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "oval": [10, 10, '<circle cx="5" cy="5" r="4.5" fill="%s" stroke="%s"/>' % (f, p_stroke)],
            "dash": [10, 10, '<path d="M5,0 L5,10" %s/>' % line],
            "cross": [10, 10, '<path d="M0,0 L10,10 M0,10 L10,0" %s/>' % line],
            "ERmandOne": [16, 16, '<path d="M6,2 L6,14 M10,2 L10,14 M0,8 L16,8" %s/>' % line],
            "ERone": [16, 16, '<path d="M8,2 L8,14 M0,8 L16,8" %s/>' % line],
            "ERmany": [16, 16, '<path d="M0,8 L16,8 M6,8 L16,1 M6,8 L16,15" %s/>' % line],
            "ERoneToMany": [20, 16, '<path d="M0,8 L20,8 M4,2 L4,14 M10,8 L20,1 M10,8 L20,15" %s/>' % line],
            "ERzeroToMany": [22, 16, '<circle cx="5" cy="8" r="4" fill="#FFFFFF" %s/><path d="M9,8 L22,8 M12,8 L22,1 M12,8 L22,15" %s/>'
                             % (line.replace(' fill="none"', ''), line)],
            "ERzeroToOne": [22, 16, '<circle cx="7" cy="8" r="4" fill="#FFFFFF" %s/><path d="M11,8 L22,8 M16,2 L16,14" %s/>'
                            % (line.replace(' fill="none"', ''), line)],
        }
        if kind not in shapes:
            D2S_Renderer.D2S_warn(p_state, "arrow '%s' drawn as 'classic'" % kind)
            kind = "classic"
        mw: int = shapes[kind][0]
        mh: int = shapes[kind][1]
        p_state.gl_markerIds[key] = markerId
        p_state.gl_markerDefs.append('<marker id="%s" viewBox="0 0 %d %d" refX="%d" refY="%g" markerWidth="%d" markerHeight="%d" '
                                     'orient="auto-start-reverse" markerUnits="userSpaceOnUse">%s</marker>'
                                     % (markerId, mw, mh, mw, mh / 2, mw, mh, shapes[kind][2]))
        return markerId

    # Path with round corners of radius p_radius (smaller at short segments).
    @staticmethod
    def D2S_roundedPath(p_path: List[D2S_Point], p_radius: float) -> str:
        d: str = "M%.1f,%.1f" % p_path[0]

        for i in range(1, len(p_path) - 1):
            p0: D2S_Point = p_path[i - 1]
            p1: D2S_Point = p_path[i]
            p2: D2S_Point = p_path[i + 1]
            l1: float = math.dist(p0, p1)
            l2: float = math.dist(p1, p2)
            rr: float = min(p_radius, l1 / 2, l2 / 2)
            if rr <= 0:
                d += " L%.1f,%.1f" % p1
                continue
            a: D2S_Point = (p1[0] + (p0[0] - p1[0]) * rr / l1, p1[1] + (p0[1] - p1[1]) * rr / l1)
            b: D2S_Point = (p1[0] + (p2[0] - p1[0]) * rr / l2, p1[1] + (p2[1] - p1[1]) * rr / l2)
            d += " L%.1f,%.1f Q%.1f,%.1f %.1f,%.1f" % (a[0], a[1], p1[0], p1[1], b[0], b[1])
        return d + " L%.1f,%.1f" % p_path[-1]

    # Label of the edge itself: at the middle of the path, or at x (-1..1) of a relative geometry, plus the offset.
    @staticmethod
    def D2S_edgeLabel(p_state: D2S_RenderState, p_cell: D2S_Cell, p_path: List[D2S_Point]) -> List[str]:
        if not p_cell.gl_value:
            return []
        p: D2S_Point = D2S_Model.D2S_pointAt(p_path, (p_cell.gl_x + 1) / 2 if p_cell.gl_isRelative else 0.5)
        return D2S_Edges.D2S_textAt(p_state, p_cell.gl_value, p_cell.gl_style, p[0] + p_cell.gl_offset[0], p[1] + p_cell.gl_offset[1])

    # Label that is a child cell of an edge. Style edgeLabel without labelBackgroundColor gets a white background.
    @staticmethod
    def D2S_edgeChildLabel(p_state: D2S_RenderState, p_cell: D2S_Cell) -> List[str]:
        edge: D2S_Cell = p_state.gl_cells[p_cell.gl_parent]
        style: Dict[str, str] = dict(p_cell.gl_style)

        if edge.gl_path is None:
            return []
        p: D2S_Point = D2S_Model.D2S_pointAt(edge.gl_path, (p_cell.gl_x + 1) / 2)
        if "labelBackgroundColor" not in style and "edgeLabel" in style:
            style["labelBackgroundColor"] = "#FFFFFF"
        return D2S_Edges.D2S_textAt(p_state, p_cell.gl_value, style, p[0] + p_cell.gl_offset[0], p[1] + p_cell.gl_offset[1])

    # Label centered at (p_px, p_py). Default font size 11 (draw.io edge labels).
    # 2026-12-08: style rotation turns the label and its background around (p_px, p_py).
    @staticmethod
    def D2S_textAt(p_state: D2S_RenderState, p_value: str, p_style: Dict[str, str], p_px: float, p_py: float) -> List[str]:
        lines: List[D2S_Line] = D2S_Labels.D2S_parseLabel(p_value, p_style, D2S_Model.D2S_toNumber(p_style.get("fontSize"), 11))
        rotation: float = D2S_Model.D2S_toNumber(p_style.get("rotation"), 0)
        out: List[str] = []

        if len(lines) == 0:
            return []
        textHeight: float = D2S_Labels.D2S_linesHeight(lines)
        textWidth: float = D2S_Labels.D2S_linesWidth(lines)
        background: str = D2S_Model.D2S_toColor(p_style.get("labelBackgroundColor"), "none")
        if background != "none":
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (p_px - textWidth / 2 - 2, p_py - textHeight / 2, textWidth + 4, textHeight, background))
        D2S_Renderer.D2S_extend(p_state, p_px - textWidth / 2, p_py - textHeight / 2, p_px + textWidth / 2, p_py + textHeight / 2)
        out += D2S_Labels.D2S_svgText(lines, p_px, p_py - textHeight / 2, "middle", D2S_Model.D2S_toColor(p_style.get("fontColor"), "#000000"),
                                      p_style.get("fontFamily", D2S_Labels.gl_DEFAULT_FONT), "")
        if rotation:
            return ['<g transform="rotate(%.1f %.1f %.1f)">' % (rotation, p_px, p_py)] + out + ["</g>"]
        return out


if __name__ == "__main__":
    sys.exit(D2S_Program.D2S_main(sys.argv[1:]))
