#!/usr/bin/env python3
# Self-test of mx2svg. Usage: python -I run_tests.py
# Writes only into a temporary folder, the log too. Return code: 0 all checks passed, 1 a check failed.
# Code style: CodeStyles\CSharp_code_style_EN.md, adapted to Python (see the header of mx2svg.py).
import base64
import os
import shutil
import sys
import tempfile
import urllib.parse
import zlib
from typing import Callable, List

gl_HERE: str = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(gl_HERE, "..", "scripts"))
import mx2svg  # noqa: E402

gl_SAMPLE: str = os.path.join(gl_HERE, "sample_shapes.drawio")


# Test runner: each D2S_test... method adds its failed checks to gl_fails.
class D2S_Tests:
    gl_fails: int = 0

    #--------------------------------------------------------------------
    #  D2S_run / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Returns 0 when every check passed, else 1.
    @staticmethod
    def D2S_run() -> int:
        tmp: str = tempfile.mkdtemp(prefix="mx2svg_")

        try:
            mx2svg.D2S_Program.gl_logFile = os.path.join(tmp, "mx2svg.log")
            D2S_Tests.D2S_testPlain(tmp)
            D2S_Tests.D2S_testCompressed(tmp)
            D2S_Tests.D2S_testRerender(tmp)
            D2S_Tests.D2S_testCommandLine(tmp)
            D2S_Tests.D2S_testExamples(tmp)
            D2S_Tests.D2S_testFixes(tmp)
            D2S_Tests.D2S_testLog(tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        print("RESULT: " + ("OK" if D2S_Tests.gl_fails == 0 else str(D2S_Tests.gl_fails) + " FAILED"))
        return 1 if D2S_Tests.gl_fails > 0 else 0

    @staticmethod
    def D2S_ok(p_name: str, p_isPassed: bool) -> None:
        print(("PASS " if p_isPassed else "FAIL ") + p_name)
        if not p_isPassed:
            D2S_Tests.gl_fails += 1

    # Plain file -> .drawio.svg, the model is kept unchanged.
    @staticmethod
    def D2S_testPlain(p_tmp: str) -> None:
        out: str = os.path.join(p_tmp, "a.drawio.svg")
        res: mx2svg.D2S_ConvertResult = mx2svg.D2S_Converter.D2S_convertFile(gl_SAMPLE, out, 1, 1.0, 10)

        D2S_Tests.D2S_ok("plain convert", res.gl_vertices == 8 and res.gl_edges == 4)
        D2S_Tests.D2S_ok("model embedded unchanged", mx2svg.D2S_Source.D2S_readSource(out).gl_xml == mx2svg.D2S_Source.D2S_readSource(gl_SAMPLE).gl_xml)
        D2S_Tests.D2S_ok("check passes", len(mx2svg.D2S_Checker.D2S_checkFile(out, gl_SAMPLE)) == 0)

    # Compressed diagram: URL coding, raw deflate, base64, as draw.io writes it.
    @staticmethod
    def D2S_testCompressed(p_tmp: str) -> None:
        with open(gl_SAMPLE, encoding="utf-8") as f:
            raw: str = f.read()
        model: str = raw[raw.index("<mxGraphModel"): raw.index("</mxGraphModel>") + len("</mxGraphModel>")]
        packer: object =zlib.compressobj(9, zlib.DEFLATED, -15)
        data: str = base64.b64encode(packer.compress(urllib.parse.quote(model, safe="").encode()) + packer.flush()).decode()
        comp: str = os.path.join(p_tmp, "c.drawio")

        with open(comp, "w", encoding="utf-8") as f:
            f.write('<mxfile><diagram id="x" name="C">%s</diagram></mxfile>' % data)
        res: mx2svg.D2S_ConvertResult = mx2svg.D2S_Converter.D2S_convertFile(comp, os.path.join(p_tmp, "c.drawio.svg"), 1, 1.0, 10)
        D2S_Tests.D2S_ok("compressed convert", res.gl_vertices == 8 and res.gl_edges == 4)

    # Re-render the picture from the model in a .drawio.svg.
    @staticmethod
    def D2S_testRerender(p_tmp: str) -> None:
        res: mx2svg.D2S_ConvertResult = mx2svg.D2S_Converter.D2S_convertFile(os.path.join(p_tmp, "a.drawio.svg"), os.path.join(p_tmp, "b.drawio.svg"), 1, 1.0, 10)

        D2S_Tests.D2S_ok("re-render from .drawio.svg", res.gl_vertices == 8)

    # Commands and return codes: 0 ok, 1 wrong use, 2 input not found, 3 failed or skipped.
    @staticmethod
    def D2S_testCommandLine(p_tmp: str) -> None:
        out: str = os.path.join(p_tmp, "a.drawio.svg")
        main: Callable[[List[str]], int] = mx2svg.D2S_Program.D2S_main

        D2S_Tests.D2S_ok("no argument -> 1", main([]) == 1)
        D2S_Tests.D2S_ok("unknown command -> 1", main(["render", gl_SAMPLE]) == 1)
        D2S_Tests.D2S_ok("unknown option -> 1", main(["convert", gl_SAMPLE, "--colour", "red"]) == 1)
        D2S_Tests.D2S_ok("wrong --page text -> 1", main(["convert", gl_SAMPLE, "--page", "two"]) == 1)
        D2S_Tests.D2S_ok("missing input -> 2", main(["convert", os.path.join(p_tmp, "missing.drawio")]) == 2)
        D2S_Tests.D2S_ok("page not in file -> 3", main(["convert", gl_SAMPLE, "--out", os.path.join(p_tmp, "p.drawio.svg"), "--page", "5"]) == 3)
        D2S_Tests.D2S_ok("no overwrite without --force -> 3", main(["convert", gl_SAMPLE, "--out", out]) == 3)
        D2S_Tests.D2S_ok("overwrite with --force -> 0", main(["convert", gl_SAMPLE, "--out", out, "--force"]) == 0)
        D2S_Tests.D2S_ok("check command -> 0", main(["check", out, "--source", gl_SAMPLE]) == 0)
        D2S_Tests.D2S_ok("check with other source -> 3", main(["check", out, "--source", os.path.join(p_tmp, "c.drawio")]) == 3)

    #--------------------------------------------------------------------
    #  D2S_testExamples / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # Real draw.io files (app.diagrams.net). Expected values come from the run of 2026-12-08, checked by a screenshot:
    # DB_example: 15 tables, 21 orthogonal edges, no warning. Network_Architecture_example: 5 images -> 5 warnings, exit code 4.
    # A change of the renderer can change these numbers: check the picture, then update the table.
    @staticmethod
    def D2S_testExamples(p_tmp: str) -> None:
        main: Callable[[List[str]], int] = mx2svg.D2S_Program.D2S_main
        # name, vertices, edges, warnings, width, height, exit code of convert
        examples: List[List[object]] = [
            ["DB_example", 15, 21, 0, 1060, 770, 0],
            ["Network_Architecture_example", 6, 4, 5, 510, 379, 4],
            # 2026-12-08: mindmap: curved edges, Comic Sans MS, 5 images from icons.diagrams.net -> 5 warnings.
            ["mindmap", 45, 25, 5, 679, 461, 4],
            # 2026-12-08: test1: 19 images as data:image/svg+xml in the style, all embedded -> no warning.
            ["test1", 19, 18, 0, 843, 537, 0],
        ]

        for example in examples:
            name: str = str(example[0])
            source: str = os.path.join(gl_HERE, name + ".drawio")
            out: str = os.path.join(p_tmp, name + ".drawio.svg")
            res: mx2svg.D2S_ConvertResult = mx2svg.D2S_Converter.D2S_convertFile(source, out, 1, 1.0, 10)
            D2S_Tests.D2S_ok(name + ": vertices " + str(example[1]) + ", edges " + str(example[2]),
                             res.gl_vertices == example[1] and res.gl_edges == example[2])
            D2S_Tests.D2S_ok(name + ": warnings " + str(example[3]), len(res.gl_warnings) == example[3])
            D2S_Tests.D2S_ok(name + ": picture " + str(example[4]) + " x " + str(example[5]) + " px",
                             res.gl_width == example[4] and res.gl_height == example[5])
            D2S_Tests.D2S_ok(name + ": check against the source", len(mx2svg.D2S_Checker.D2S_checkFile(out, source)) == 0)
            D2S_Tests.D2S_ok(name + ": convert -> " + str(example[6]), main(["convert", source, "--out", out, "--force"]) == example[6])

    #--------------------------------------------------------------------
    #  D2S_testFixes / 2026-12-08 / ANa
    #--------------------------------------------------------------------
    # The 5 fixes of 2026-12-08. The checks read the SVG body only: the "content" attribute holds the source text unchanged.
    @staticmethod
    def D2S_testFixes(p_tmp: str) -> None:
        probe: str = D2S_Tests.D2S_convertBody(p_tmp, "limits_probe")
        network: str = D2S_Tests.D2S_convertBody(p_tmp, "Network_Architecture_example")
        test1: str = D2S_Tests.D2S_convertBody(p_tmp, "test1")
        mindmap: str = D2S_Tests.D2S_convertBody(p_tmp, "mindmap")

        D2S_Tests.D2S_ok("fix: hidden layer (attribute visible=0) not drawn", "SHOULD NOT SHOW" not in probe)
        D2S_Tests.D2S_ok("fix: unsafe fillColor not in the SVG", "onload" not in probe and 'fill="#FFFFFF"' in probe)
        D2S_Tests.D2S_ok("fix: placeholder from the parent", "192.168.0.1" in network and "192.168.0.2" in network and "%subnet%" not in network)
        D2S_Tests.D2S_ok("fix: 19 data: images embedded", test1.count("<image ") == 19 and "data:image/svg+xml;base64," in test1)
        D2S_Tests.D2S_ok("fix: URL image -> placeholder frame", mindmap.count('stroke="#999999"') == 5 and "<image " not in mindmap)
        D2S_Tests.D2S_ok("fix: edge label rotation", '<g transform="rotate(-30.0' in mindmap)
        D2S_Tests.D2S_ok("fix: unsafe values cleaned", mx2svg.D2S_Model.D2S_toColor('red" onload="x', "#FFFFFF") == "#FFFFFF"
                         and mx2svg.D2S_Model.D2S_toDash('4 2"/><script>', "3 3") == "4 2"
                         and mx2svg.D2S_Model.D2S_toImageHref("https://example.com/a.png") == "")

    # Converts tests\<p_name>.drawio and returns the SVG text after the <svg> line (without the content attribute).
    @staticmethod
    def D2S_convertBody(p_tmp: str, p_name: str) -> str:
        out: str = os.path.join(p_tmp, p_name + "_fix.drawio.svg")

        mx2svg.D2S_Converter.D2S_convertFile(os.path.join(gl_HERE, p_name + ".drawio"), out, 1, 1.0, 10)
        with open(out, encoding="utf-8") as f:
            lines: List[str] = f.read().split("\n")
        return "\n".join(lines[3:])

    # Log lines: "<date> <time> === mx2svg <level> <text>", one finish line per command.
    @staticmethod
    def D2S_testLog(p_tmp: str) -> None:
        with open(os.path.join(p_tmp, "mx2svg.log"), encoding="utf-8") as f:
            lines: List[str] = f.read().splitlines()
        finished: List[str] = [line for line in lines if " finished, return code " in line]

        D2S_Tests.D2S_ok("log line format", len(lines) > 0 and all(" === mx2svg " in line for line in lines))
        D2S_Tests.D2S_ok("log has one finish line per command", len(finished) == 14)


if __name__ == "__main__":
    sys.exit(D2S_Tests.D2S_run())
