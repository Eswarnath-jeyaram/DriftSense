"""
Generate a clean, hand-routed, A4-Landscape KiCad 8/9 schematic project
for the DriftSense ESP32 Edge Node using the FULL 38-pin ESP32 DevKit
physical header and full physical pinouts on every sensor module.

Outputs (inside this script's directory):
  - driftsense_node.kicad_pro
  - driftsense_node.kicad_sch        (format version 20231120)
  - driftsense_kicad_preview.svg     (vector preview rendered from exact geometry)
  - driftsense_kicad_preview.png     (300 DPI PNG preview for visual inspection)

Design rules:
  - A4 Landscape (297 mm x 210 mm), clean classic white schematic theme.
  - NO decorative coloured subsystem boxes and NO floating signal net labels.
  - Continuous orthogonal point-to-point wires ONLY to used pins.
  - Explicit KiCad (no_connect ...) X markers on ALL unused physical pins.
  - SINGLE thin dashed border around the Isolated 9V DC Motor Rig (no global
    power symbols inside it).
  - All coordinates snapped strictly to the 2.54 mm (100 mil) grid.
"""

from __future__ import annotations

import json
import math
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle as MplCircle, Polygon as MplPolygon, Rectangle

GRID = 2.54  # 100 mil in mm
PROJECT_NAME = "driftsense_node"
SCH_VERSION = 20231120
GENERATOR = "driftsense_kicad_gen"
GENERATOR_VER = "2.0"


def g(units: float) -> float:
    return round(units * GRID, 4)


def fmt(val: float) -> str:
    s = f"{val:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def new_uuid() -> str:
    return str(uuid.uuid4())


def q(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def pin_world_pos(
    sx: float, sy: float, angle_deg: float, px: float, py: float
) -> Tuple[float, float]:
    rad = math.radians(angle_deg)
    rx = px * math.cos(rad) - py * math.sin(rad)
    ry = px * math.sin(rad) + py * math.cos(rad)
    return (round(sx + rx, 4), round(sy - ry, 4))


# ---------------------------------------------------------------------------
# Embedded Library Symbols (local coords: +Y UP, pin tips on 2.54 mm grid)
# ---------------------------------------------------------------------------

def make_pin_sexp(
    elec_type: str,
    px: float,
    py: float,
    pangle: int,
    length: float,
    name: str,
    number: str,
    hide_name: bool = False,
    hide_num: bool = False,
    font_size: float = 1.016,
) -> str:
    hn = " hide" if hide_name else ""
    hnum = " hide" if hide_num else ""
    return (
        f'      (pin {elec_type} line (at {fmt(px)} {fmt(py)} {pangle}) (length {fmt(length)})\n'
        f'        (name {q(name)} (effects (font (size {fmt(font_size)} {fmt(font_size)})){hn}))\n'
        f'        (number {q(number)} (effects (font (size {fmt(font_size)} {fmt(font_size)})){hnum}))\n'
        f'      )'
    )


def build_lib_symbols() -> Tuple[str, Dict[str, Dict[str, Tuple[float, float, str, str]]]]:
    blocks: List[str] = []
    pin_map: Dict[str, Dict[str, Tuple[float, float, str, str]]] = {}

    def register(
        lib_id: str,
        ref_prefix: str,
        default_val: str,
        graphics: List[str],
        pins: List[tuple],
        is_power: bool = False,
        hide_pin_numbers: bool = False,
        hide_pin_names: bool = False,
        pin_names_offset: float = 0.762,
    ) -> None:
        sym_name = lib_id.split(":", 1)[1]
        pwr_line = "    (power)\n" if is_power else ""
        hpn = " (hide yes)" if hide_pin_numbers else ""
        hnm = " (hide yes)" if hide_pin_names else ""
        pin_sexps = []
        pmap = {}
        for p in pins:
            et, px, py, pa, ln, nm, num, hn, hnum = p[:9]
            fs = p[9] if len(p) > 9 else 1.016
            pin_sexps.append(make_pin_sexp(et, px, py, pa, ln, nm, num, hn, hnum, fs))
            pmap[num] = (px, py, nm, et)
        pin_map[lib_id] = pmap

        block = (
            f'  (symbol {q(lib_id)}\n'
            f'{pwr_line}'
            f'    (pin_numbers{hpn})\n'
            f'    (pin_names (offset {fmt(pin_names_offset)}){hnm})\n'
            f'    (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
            f'    (property "Reference" {q(ref_prefix)} (at 0 2.54 0)\n'
            f'      (effects (font (size 1.27 1.27)) hide))\n'
            f'    (property "Value" {q(default_val)} (at 0 -2.54 0)\n'
            f'      (effects (font (size 1.27 1.27)) hide))\n'
            f'    (property "Footprint" "" (at 0 0 0)\n'
            f'      (effects (font (size 1.27 1.27)) hide))\n'
            f'    (property "Datasheet" "" (at 0 0 0)\n'
            f'      (effects (font (size 1.27 1.27)) hide))\n'
            f'    (symbol "{sym_name}_0_1"\n'
            + "\n".join(graphics) + "\n"
            f'    )\n'
            f'    (symbol "{sym_name}_1_1"\n'
            + "\n".join(pin_sexps) + "\n"
            f'    )\n'
            f'  )'
        )
        blocks.append(block)

    # 1. Resistor (vertical default: pin 1 top (0, 2.54), pin 2 bottom (0, -2.54))
    register(
        "Device:R", "R", "R",
        [
            '      (rectangle (start -0.889 -1.905) (end 0.889 1.905) (stroke (width 0.254) (type default)) (fill (type none)))',
        ],
        [
            ("passive", 0.0, 2.54, 270, 0.635, "~", "1", True, True),
            ("passive", 0.0, -2.54, 90, 0.635, "~", "2", True, True),
        ],
        hide_pin_numbers=True, hide_pin_names=True,
    )

    # 2. Capacitor (vertical: pin 1 top (0, 2.54), pin 2 bottom (0, -2.54))
    register(
        "Device:C", "C", "C",
        [
            '      (polyline (pts (xy -1.524 0.508) (xy 1.524 0.508)) (stroke (width 0.4) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -1.524 -0.508) (xy 1.524 -0.508)) (stroke (width 0.4) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 2.54) (xy 0 0.508)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 -2.54) (xy 0 -0.508)) (stroke (width 0) (type default)) (fill (type none)))',
        ],
        [
            ("passive", 0.0, 2.54, 270, 0.0, "~", "1", True, True),
            ("passive", 0.0, -2.54, 90, 0.0, "~", "2", True, True),
        ],
        hide_pin_numbers=True, hide_pin_names=True,
    )

    # 3. Polarized Capacitor (pin 1 '+' top (0, 2.54), pin 2 '-' bottom (0, -2.54))
    register(
        "Device:C_Polarized", "C", "CP",
        [
            '      (rectangle (start -1.524 0.381) (end 1.524 0.762) (stroke (width 0.2) (type default)) (fill (type none)))',
            '      (rectangle (start -1.524 -0.762) (end 1.524 -0.381) (stroke (width 0.2) (type default)) (fill (type outline)))',
            '      (polyline (pts (xy 0 2.54) (xy 0 0.762)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 -2.54) (xy 0 -0.762)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -1.27 1.524) (xy -0.508 1.524)) (stroke (width 0.2) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -0.889 1.143) (xy -0.889 1.905)) (stroke (width 0.2) (type default)) (fill (type none)))',
        ],
        [
            ("passive", 0.0, 2.54, 270, 0.0, "+", "1", True, True),
            ("passive", 0.0, -2.54, 90, 0.0, "-", "2", True, True),
        ],
        hide_pin_numbers=True, hide_pin_names=True,
    )

    # 4. LED (horizontal: pin 2 Anode left (-2.54, 0), pin 1 Cathode right (2.54, 0))
    register(
        "Device:LED", "D", "LED",
        [
            '      (polyline (pts (xy -1.016 1.016) (xy -1.016 -1.016) (xy 1.016 0) (xy -1.016 1.016)) (stroke (width 0.25) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 1.016 1.016) (xy 1.016 -1.016)) (stroke (width 0.3) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -1.016 0) (xy 1.016 0)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -0.381 1.524) (xy 0.635 2.54)) (stroke (width 0.16) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0.635 1.27) (xy 1.651 2.286)) (stroke (width 0.16) (type default)) (fill (type none)))',
        ],
        [
            ("passive", -2.54, 0.0, 0, 1.524, "A", "2", True, True),
            ("passive", 2.54, 0.0, 180, 1.524, "K", "1", True, True),
        ],
        hide_pin_numbers=True, hide_pin_names=True,
    )

    # 5. BC547 NPN BJT (TO-92: pin 1=C (2.54, 5.08), pin 2=B (-5.08, 0), pin 3=E (2.54, -5.08))
    register(
        "Transistor_BJT:BC547", "Q", "BC547",
        [
            '      (circle (center 0.762 0) (radius 2.794) (stroke (width 0.254) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -0.508 1.524) (xy -0.508 -1.524)) (stroke (width 0.45) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -2.54 0) (xy -0.508 0)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -0.508 0.508) (xy 2.54 2.54)) (stroke (width 0.2) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -0.508 -0.508) (xy 2.54 -2.54)) (stroke (width 0.2) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 1.778 -2.032) (xy 1.27 -1.27) (xy 2.032 -1.27) (xy 1.778 -2.032)) (stroke (width 0.15) (type default)) (fill (type outline)))',
        ],
        [
            ("passive", 2.54, 5.08, 270, 2.54, "C", "1", False, False, 0.9),
            ("input", -5.08, 0.0, 0, 2.54, "B", "2", False, False, 0.9),
            ("passive", 2.54, -5.08, 90, 2.54, "E", "3", False, False, 0.9),
        ],
        pin_names_offset=0.4,
    )

    # 6. 5V Active Buzzer (pin 1 '+' top (0, 5.08), pin 2 '-' bottom (0, -5.08))
    register(
        "Device:Buzzer", "BZ", "Buzzer_5V",
        [
            '      (rectangle (start -3.81 -2.54) (end 3.81 2.54) (stroke (width 0.254) (type default)) (fill (type background)))',
            '      (text "5V Buzzer" (at 0 0 0) (effects (font (size 1.05 1.05) bold)))',
        ],
        [
            ("passive", 0.0, 5.08, 270, 2.54, "+", "1", False, True, 0.9),
            ("passive", 0.0, -5.08, 90, 2.54, "-", "2", False, True, 0.9),
        ],
        hide_pin_numbers=True,
    )

    # 7. DC Motor (pin 1 top (0, 5.08), pin 2 bottom (0, -5.08))
    register(
        "Motor:Motor_DC", "M", "Motor_DC",
        [
            '      (circle (center 0 0) (radius 2.54) (stroke (width 0.254) (type default)) (fill (type none)))',
            '      (text "M" (at 0 0 0) (effects (font (size 1.6 1.6) bold)))',
        ],
        [
            ("passive", 0.0, 5.08, 270, 2.54, "1", "1", True, False, 0.9),
            ("passive", 0.0, -5.08, 90, 2.54, "2", "2", True, False, 0.9),
        ],
        hide_pin_names=True,
    )

    # 8. 9V Battery (pin 1 '+' top (0, 5.08), pin 2 '-' bottom (0, -5.08))
    register(
        "Device:Battery", "BT", "9V",
        [
            '      (polyline (pts (xy -2.032 1.27) (xy 2.032 1.27)) (stroke (width 0.4) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -1.016 0.254) (xy 1.016 0.254)) (stroke (width 0.4) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762)) (stroke (width 0.4) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -1.016 -1.778) (xy 1.016 -1.778)) (stroke (width 0.4) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 2.54) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 -2.54) (xy 0 -1.778)) (stroke (width 0) (type default)) (fill (type none)))',
        ],
        [
            ("passive", 0.0, 5.08, 270, 2.54, "+", "1", False, True, 0.9),
            ("passive", 0.0, -5.08, 90, 2.54, "-", "2", False, True, 0.9),
        ],
        hide_pin_numbers=True,
    )

    # 9. SPST Toggle Switch (pin 1 left (-5.08, 0), pin 2 right (5.08, 0))
    register(
        "Switch:SW_SPST", "SW", "SW_SPST",
        [
            '      (circle (center -1.778 0) (radius 0.45) (stroke (width 0.2) (type default)) (fill (type none)))',
            '      (circle (center 1.778 0) (radius 0.45) (stroke (width 0.2) (type default)) (fill (type none)))',
            '      (polyline (pts (xy -1.397 0.254) (xy 1.524 1.524)) (stroke (width 0.25) (type default)) (fill (type none)))',
        ],
        [
            ("passive", -5.08, 0.0, 0, 2.794, "A", "1", True, True),
            ("passive", 5.08, 0.0, 180, 2.794, "B", "2", True, True),
        ],
        hide_pin_numbers=True, hide_pin_names=True,
    )

    # 10. SCT-013 (100A/1V) 2-pin CT Clamp (pins on exact 2.54 mm grid!)
    register(
        "DriftSense:SCT013_100A_1V", "CT", "SCT-013",
        [
            '      (rectangle (start -3.81 -3.81) (end 2.54 3.81) (stroke (width 0.254) (type default)) (fill (type background)))',
            '      (text "SCT-013" (at -0.635 1.0 0) (effects (font (size 0.9 0.9) bold)))',
            '      (text "100A/1V" (at -0.635 -1.0 0) (effects (font (size 0.8 0.8))))',
        ],
        [
            ("passive", 5.08, 2.54, 180, 2.54, "Coil+", "1", False, True, 0.8),
            ("passive", 5.08, -2.54, 180, 2.54, "Coil-", "2", False, True, 0.8),
        ],
        hide_pin_numbers=True,
    )

    # 11. 3.5mm 3-Pin TRS Female Jack (J1)
    # Left side: Coil+ (1) / Coil- (2) plug input. Right side: 1:Tip, 2:Ring, 3:Sleeve
    register(
        "Connector:AudioJack3", "J", "AudioJack3",
        [
            '      (rectangle (start -5.08 -6.35) (end 5.08 6.35) (stroke (width 0.254) (type default)) (fill (type background)))',
            '      (text "3.5mm" (at 0 1.0 0) (effects (font (size 0.9 0.9) bold)))',
            '      (text "TRS" (at 0 -1.0 0) (effects (font (size 0.9 0.9) bold)))',
        ],
        [
            ("passive", -7.62, 2.54, 0, 2.54, "P+", "4", True, True, 0.85),
            ("passive", -7.62, -2.54, 0, 2.54, "P-", "5", True, True, 0.85),
            ("passive", 7.62, 5.08, 180, 2.54, "Tip", "1", False, False, 0.85),
            ("passive", 7.62, 0.0, 180, 2.54, "Ring", "2", False, False, 0.85),
            ("passive", 7.62, -5.08, 180, 2.54, "Sleeve", "3", False, False, 0.85),
        ],
    )

    # 12. DS18B20 Waterproof 3-Pin Probe (U2) — pins on LEFT facing ESP32 Pin 26 (GPIO4)
    # 1: Red(VCC), 2: Yellow(DQ), 3: Black(GND)
    register(
        "DriftSense:DS18B20_Probe", "U", "DS18B20",
        [
            '      (rectangle (start -7.62 -7.62) (end 7.62 7.62) (stroke (width 0.254) (type default)) (fill (type background)))',
            '      (text "DS18B20" (at 1.5 1.0 0) (effects (font (size 1.1 1.1) bold)))',
            '      (text "Probe" (at 1.5 -1.2 0) (effects (font (size 0.95 0.95))))',
        ],
        [
            ("power_in", -10.16, 5.08, 0, 2.54, "Red(VCC)", "1", False, False, 0.85),
            ("bidirectional", -10.16, 0.0, 0, 2.54, "Yellow(DQ)", "2", False, False, 0.85),
            ("power_in", -10.16, -5.08, 0, 2.54, "Black(GND)", "3", False, False, 0.85),
        ],
    )

    # 13. GY-61 ADXL335 5-Pin Header (U3) — exact physical pin order 1..5 facing ESP32 right!
    # 1: VCC, 2: X_OUT, 3: Y_OUT, 4: Z_OUT, 5: GND
    register(
        "DriftSense:ADXL335_GY61", "U", "ADXL335",
        [
            '      (rectangle (start -7.62 -12.7) (end 7.62 12.7) (stroke (width 0.254) (type default)) (fill (type background)))',
            '      (text "ADXL335" (at -1.5 1.0 0) (effects (font (size 1.1 1.1) bold)))',
            '      (text "(GY-61)" (at -1.5 -1.2 0) (effects (font (size 0.95 0.95))))',
        ],
        [
            ("power_in", 10.16, 10.16, 180, 2.54, "VCC", "1", False, False, 0.85),
            ("output", 10.16, 5.08, 180, 2.54, "X_OUT", "2", False, False, 0.85),
            ("output", 10.16, 0.0, 180, 2.54, "Y_OUT", "3", False, False, 0.85),
            ("output", 10.16, -5.08, 180, 2.54, "Z_OUT", "4", False, False, 0.85),
            ("power_in", 10.16, -10.16, 180, 2.54, "GND", "5", False, False, 0.85),
        ],
    )

    # 14. EXACT 38-PIN ESP32 DevKit Symbol (U1)
    # Body: -15.24..15.24 x -48.26..48.26 (pins at +-17.78, spacing = 5.08 mm = 2 grid units)
    # Antenna at TOP, Micro-USB at BOTTOM
    esp_left = [
        ("1",  "3V3",          "power_in"),
        ("2",  "EN",           "input"),
        ("3",  "GPIO36 (VP)",  "input"),
        ("4",  "GPIO39 (VN)",  "input"),
        ("5",  "GPIO34 (ADC1)","input"),
        ("6",  "GPIO35 (ADC1)","input"),
        ("7",  "GPIO32 (ADC1)","input"),
        ("8",  "GPIO33 (ADC1)","input"),
        ("9",  "GPIO25",       "output"),
        ("10", "GPIO26",       "output"),
        ("11", "GPIO27",       "output"),
        ("12", "GPIO14",       "bidirectional"),
        ("13", "GPIO12",       "bidirectional"),
        ("14", "GND",          "power_in"),
        ("15", "GPIO13",       "bidirectional"),
        ("16", "GPIO9 (SD2)",  "bidirectional"),
        ("17", "GPIO10 (SD3)", "bidirectional"),
        ("18", "GPIO11 (CMD)", "bidirectional"),
        ("19", "VIN (5V)",     "power_in"),
    ]
    esp_right = [
        ("38", "GND",          "power_in"),
        ("37", "GPIO23",       "bidirectional"),
        ("36", "GPIO22",       "bidirectional"),
        ("35", "GPIO1 (TX0)",  "bidirectional"),
        ("34", "GPIO3 (RX0)",  "bidirectional"),
        ("33", "GPIO21",       "bidirectional"),
        ("32", "GND",          "power_in"),
        ("31", "GPIO19",       "bidirectional"),
        ("30", "GPIO18",       "output"),
        ("29", "GPIO5",        "bidirectional"),
        ("28", "GPIO17",       "bidirectional"),
        ("27", "GPIO16",       "bidirectional"),
        ("26", "GPIO4",        "bidirectional"),
        ("25", "GPIO0 (BOOT)", "bidirectional"),
        ("24", "GPIO2",        "bidirectional"),
        ("23", "GPIO15",       "bidirectional"),
        ("22", "GPIO8 (SD1)",  "bidirectional"),
        ("21", "GPIO7 (SD0)",  "bidirectional"),
        ("20", "GPIO6 (CLK)",  "bidirectional"),
    ]
    esp_pins = []
    for i, (num, nm, et) in enumerate(esp_left):
        py = round((9 - i) * 5.08, 4)  # +45.72 down to -45.72
        esp_pins.append((et, -17.78, py, 0, 2.54, nm, num, False, False, 0.88))
    for i, (num, nm, et) in enumerate(esp_right):
        py = round((9 - i) * 5.08, 4)
        esp_pins.append((et, 17.78, py, 180, 2.54, nm, num, False, False, 0.88))

    register(
        "DriftSense:ESP32_DevKit_38Pin", "U", "ESP32_DevKit_38Pin",
        [
            '      (rectangle (start -15.24 -48.26) (end 15.24 48.26) (stroke (width 0.35) (type default)) (fill (type background)))',
            '      (text "ESP32" (at 0 2.54 0) (effects (font (size 1.9 1.9) bold)))',
            '      (text "DevKit" (at 0 -0.5 0) (effects (font (size 1.5 1.5))))',
            '      (text "(38-pin)" (at 0 -3.2 0) (effects (font (size 1.25 1.25))))',
            '      (text "[PCB Antenna]" (at 0 46.2 0) (effects (font (size 0.8 0.8) italic)))',
            '      (text "[Micro-USB]" (at 0 -46.2 0) (effects (font (size 0.8 0.8) italic)))',
        ],
        esp_pins,
        pin_names_offset=0.635,
    )

    # 15. Power symbols (+3.3V, +5V, GND, PWR_FLAG)
    register(
        "power:+3.3V", "#PWR", "+3.3V",
        [
            '      (polyline (pts (xy -0.762 1.27) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 0) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 2.54) (xy 0.762 1.27)) (stroke (width 0) (type default)) (fill (type none)))',
        ],
        [("power_in", 0.0, 0.0, 90, 0.0, "+3.3V", "1", True, True)],
        is_power=True, hide_pin_numbers=True, hide_pin_names=True,
    )
    register(
        "power:+5V", "#PWR", "+5V",
        [
            '      (polyline (pts (xy -0.762 1.27) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 0) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))',
            '      (polyline (pts (xy 0 2.54) (xy 0.762 1.27)) (stroke (width 0) (type default)) (fill (type none)))',
        ],
        [("power_in", 0.0, 0.0, 90, 0.0, "+5V", "1", True, True)],
        is_power=True, hide_pin_numbers=True, hide_pin_names=True,
    )
    register(
        "power:GND", "#PWR", "GND",
        [
            '      (polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.016 -1.27) (xy 0 -2.286) (xy -1.016 -1.27) (xy 0 -1.27)) (stroke (width 0) (type default)) (fill (type none)))',
        ],
        [("power_in", 0.0, 0.0, 270, 0.0, "GND", "1", True, True)],
        is_power=True, hide_pin_numbers=True, hide_pin_names=True,
    )
    register(
        "power:PWR_FLAG", "#FLG", "PWR_FLAG",
        [
            '      (polyline (pts (xy 0 0) (xy 0 1.27) (xy -0.889 1.778) (xy 0 2.286) (xy 0.889 1.778) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))',
        ],
        [("power_out", 0.0, 0.0, 90, 0.0, "pwr", "1", True, True)],
        is_power=True, hide_pin_numbers=True, hide_pin_names=True,
    )

    return " (lib_symbols\n" + "\n".join(blocks) + "\n )", pin_map


# ---------------------------------------------------------------------------
# Schematic Builder
# ---------------------------------------------------------------------------

class KiCadSchematicBuilder:
    def __init__(self, project_name: str):
        self.project_name = project_name
        self.root_uuid = new_uuid()
        self.lib_symbols_sexp, self.pin_map = build_lib_symbols()
        self.items: List[str] = []
        self.all_uuids: List[str] = [self.root_uuid]
        self.symbols_meta: List[dict] = []
        self.wires_meta: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
        self.junctions_meta: List[Tuple[float, float]] = []
        self.no_connects_meta: List[Tuple[float, float]] = []
        self.rects_meta: List[tuple] = []
        self.texts_meta: List[tuple] = []
        self._pwr_idx = 1
        self._flg_idx = 1

    def _u(self) -> str:
        u = new_uuid()
        self.all_uuids.append(u)
        return u

    def add_symbol(
        self,
        lib_id: str,
        ref: str,
        value: str,
        x: float,
        y: float,
        angle: int = 0,
        footprint: str = "",
        ref_offset: Tuple[float, float] = (0.0, -3.0),
        val_offset: Tuple[float, float] = (0.0, 3.0),
        hide_ref: bool = False,
        hide_val: bool = False,
    ) -> Dict[str, Tuple[float, float]]:
        sym_uuid = self._u()
        rx, ry = x + ref_offset[0], y + ref_offset[1]
        vx, vy = x + val_offset[0], y + val_offset[1]
        hr = " hide" if hide_ref else ""
        hv = " hide" if hide_val else ""

        pin_entries = []
        world_pins: Dict[str, Tuple[float, float]] = {}
        for pnum, (px, py, pname, etype) in self.pin_map[lib_id].items():
            wx, wy = pin_world_pos(x, y, angle, px, py)
            world_pins[pnum] = (wx, wy)
            pin_entries.append(f'  (pin {q(pnum)} (uuid "{self._u()}"))')

        sexp = (
            f' (symbol (lib_id {q(lib_id)}) (at {fmt(x)} {fmt(y)} {angle}) (unit 1)\n'
            f'  (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)\n'
            f'  (uuid "{sym_uuid}")\n'
            f'  (property "Reference" {q(ref)} (at {fmt(rx)} {fmt(ry)} 0)\n'
            f'    (effects (font (size 1.15 1.15) bold){hr}))\n'
            f'  (property "Value" {q(value)} (at {fmt(vx)} {fmt(vy)} 0)\n'
            f'    (effects (font (size 1.05 1.05)){hv}))\n'
            f'  (property "Footprint" {q(footprint)} (at {fmt(x)} {fmt(y)} 0)\n'
            f'    (effects (font (size 1.0 1.0)) hide))\n'
            f'  (property "Datasheet" "" (at {fmt(x)} {fmt(y)} 0)\n'
            f'    (effects (font (size 1.0 1.0)) hide))\n'
            + "\n".join(pin_entries) + "\n"
            f'  (instances\n'
            f'    (project {q(self.project_name)}\n'
            f'      (path "/{self.root_uuid}" (reference {q(ref)}) (unit 1))\n'
            f'    )\n'
            f'  )\n'
            f' )'
        )
        self.items.append(sexp)
        self.symbols_meta.append({
            "ref": ref, "value": value, "lib_id": lib_id,
            "pos": (x, y), "angle": angle, "footprint": footprint,
            "pins": world_pins, "is_power": lib_id.startswith("power:"),
            "ref_pos": (rx, ry), "val_pos": (vx, vy),
            "hide_ref": hide_ref, "hide_val": hide_val,
        })
        return world_pins

    def add_power(self, rail: str, x: float, y: float, angle: int = 0) -> None:
        ref = f"#PWR{self._pwr_idx:03d}"
        self._pwr_idx += 1
        off = (0.0, -3.2) if rail != "GND" else (0.0, 3.2)
        self.add_symbol(
            f"power:{rail}", ref, rail, x, y, angle=angle,
            hide_ref=True, hide_val=False,
            ref_offset=(0.0, 0.0), val_offset=off,
        )

    def add_pwr_flag(self, x: float, y: float, angle: int = 0) -> None:
        ref = f"#FLG{self._flg_idx:02d}"
        self._flg_idx += 1
        self.add_symbol(
            "power:PWR_FLAG", ref, "PWR_FLAG", x, y, angle=angle,
            hide_ref=True, hide_val=True,
            ref_offset=(0.0, 0.0), val_offset=(0.0, -2.54),
        )

    def add_wire(self, p1: Tuple[float, float], p2: Tuple[float, float]) -> None:
        if p1 == p2:
            return
        sexp = (
            f' (wire (pts (xy {fmt(p1[0])} {fmt(p1[1])}) (xy {fmt(p2[0])} {fmt(p2[1])}))\n'
            f'  (stroke (width 0) (type default))\n'
            f'  (uuid "{self._u()}")\n'
            f' )'
        )
        self.items.append(sexp)
        self.wires_meta.append((p1, p2))

    def add_junction(self, pt: Tuple[float, float]) -> None:
        sexp = (
            f' (junction (at {fmt(pt[0])} {fmt(pt[1])}) (diameter 0) (color 0 0 0 0)\n'
            f'  (uuid "{self._u()}")\n'
            f' )'
        )
        self.items.append(sexp)
        self.junctions_meta.append(pt)

    def add_no_connect(self, pt: Tuple[float, float]) -> None:
        sexp = f' (no_connect (at {fmt(pt[0])} {fmt(pt[1])}) (uuid "{self._u()}"))'
        self.items.append(sexp)
        self.no_connects_meta.append(pt)

    def add_rect(
        self, x1: float, y1: float, x2: float, y2: float,
        stroke_width: float = 0.35, stroke_type: str = "dash",
        color: Tuple[int, int, int, float] = (185, 28, 28, 1.0),
    ) -> None:
        r, gr, b, a = color
        sexp = (
            f' (rectangle (start {fmt(x1)} {fmt(y1)}) (end {fmt(x2)} {fmt(y2)})\n'
            f'  (stroke (width {fmt(stroke_width)}) (type {stroke_type}) (color {r} {gr} {b} {fmt(a)}))\n'
            f'  (fill (type none))\n'
            f'  (uuid "{self._u()}")\n'
            f' )'
        )
        self.items.append(sexp)
        self.rects_meta.append((x1, y1, x2, y2, stroke_width, stroke_type, color))

    def add_text(
        self, text: str, x: float, y: float, size: float = 1.2,
        bold: bool = False, italic: bool = False,
        color: Tuple[int, int, int, float] | None = None, justify: str = "left",
    ) -> None:
        style = (" bold" if bold else "") + (" italic" if italic else "")
        col = f" (color {color[0]} {color[1]} {color[2]} {fmt(color[3])})" if color else ""
        sexp = (
            f' (text {q(text)} (exclude_from_sim no) (at {fmt(x)} {fmt(y)} 0)\n'
            f'  (effects (font (size {fmt(size)} {fmt(size)}){style}{col}) (justify {justify}))\n'
            f'  (uuid "{self._u()}")\n'
            f' )'
        )
        self.items.append(sexp)
        self.texts_meta.append((text, x, y, size, bold, italic, color, justify))

    def render(self) -> str:
        header = (
            f'(kicad_sch (version {SCH_VERSION}) (generator {q(GENERATOR)}) (generator_version {q(GENERATOR_VER)})\n\n'
            f' (uuid "{self.root_uuid}")\n\n'
            f' (paper "A4")\n\n'
            f' (title_block\n'
            f'  (title "DriftSense Edge Node — 38-Pin ESP32 Schematic")\n'
            f'  (date "2026-12-15")\n'
            f'  (rev "2.0")\n'
            f'  (company "DriftSense")\n'
            f'  (comment 1 "Full physical headers | Direct point-to-point wiring | NC on unused pins")\n'
            f' )\n\n'
            f'{self.lib_symbols_sexp}\n\n'
        )
        return header + "\n".join(self.items) + '\n\n (sheet_instances\n  (path "/" (page "1"))\n )\n)\n'


# ---------------------------------------------------------------------------
# Build the Complete 38-Pin Hand-Routed A4 Schematic
# ---------------------------------------------------------------------------

def build_driftsense_kicad() -> KiCadSchematicBuilder:
    sch = KiCadSchematicBuilder(PROJECT_NAME)

    FP_R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
    FP_C_DISC = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P2.50mm"
    FP_C_POL = "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm"
    FP_LED = "LED_THT:LED_D5.0mm"
    FP_TO92 = "Package_TO_SOT_THT:TO-92_Inline"
    FP_BZ = "Buzzer_Beeper:Buzzer_12x9.5RM7.6"
    FP_HDR2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
    FP_HDR3 = "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical"
    FP_HDR5 = "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical"
    FP_ESP38 = "Module:ESP32_DevKit_38Pin"
    FP_JACK = "Connector_Audio:Jack_3.5mm_PJ320D_Horizontal"
    FP_SW = "Button_Switch_THT:SW_Slide_SPDT_Straight_CK_OS102011MA1QN1"

    # ------------------------------------------------------------------
    # CENTRAL U1: ESP32 DevKit 38-Pin (center at gx=58, gy=38)
    # Left pins x=50, Right pins x=66, y=20,22,...,56 (5.08 mm pitch)
    # ------------------------------------------------------------------
    u1 = sch.add_symbol(
        "DriftSense:ESP32_DevKit_38Pin", "U1", "ESP32 DevKit (38-pin)",
        g(58), g(38), footprint=FP_ESP38,
        ref_offset=(0.0, -g(20.2)), val_offset=(0.0, g(20.2)),
    )

    # Mark ALL unused physical ESP32 pins with explicit NC (X)
    unused_esp = [
        "2", "3", "4", "12", "13", "15", "16", "17", "18",
        "37", "36", "35", "34", "33", "32", "31", "29", "28", "27",
        "25", "24", "23", "22", "21", "20",
    ]
    for pn in unused_esp:
        sch.add_no_connect(u1[pn])

    # Power pins + attached PWR_FLAGs + C1 decoupling near Pin 1 (3V3)
    p1_3v3_jct = (u1["1"][0] - g(4), u1["1"][1])
    sch.add_wire(u1["1"], p1_3v3_jct)
    sch.add_junction(p1_3v3_jct)
    sch.add_power("+3.3V", p1_3v3_jct[0], p1_3v3_jct[1] - g(1))
    sch.add_wire(p1_3v3_jct, (p1_3v3_jct[0], p1_3v3_jct[1] - g(1)))
    sch.add_pwr_flag(p1_3v3_jct[0] - g(2), p1_3v3_jct[1], angle=90)
    sch.add_wire(p1_3v3_jct, (p1_3v3_jct[0] - g(2), p1_3v3_jct[1]))

    # C1 (0.1uF 104) decoupling capacitor near U1 Pin 1 (3V3)
    c1 = sch.add_symbol(
        "Device:C", "C1", "0.1uF (104)",
        p1_3v3_jct[0], p1_3v3_jct[1] + g(3), footprint=FP_C_DISC,
        ref_offset=(-g(2.0), -g(0.5)), val_offset=(-g(2.5), g(0.8)),
    )
    sch.add_wire(p1_3v3_jct, c1["1"])
    sch.add_wire(c1["2"], (c1["2"][0], c1["2"][1] + g(1)))
    sch.add_power("GND", c1["2"][0], c1["2"][1] + g(1))

    # U1 Pin 14 GND + PWR_FLAG
    p14_gnd = (u1["14"][0] - g(3), u1["14"][1])
    sch.add_wire(u1["14"], p14_gnd)
    sch.add_junction(p14_gnd)
    sch.add_power("GND", p14_gnd[0], p14_gnd[1] + g(1))
    sch.add_wire(p14_gnd, (p14_gnd[0], p14_gnd[1] + g(1)))
    sch.add_pwr_flag(p14_gnd[0] - g(2), p14_gnd[1], angle=90)
    sch.add_wire(p14_gnd, (p14_gnd[0] - g(2), p14_gnd[1]))

    # U1 Pin 19 VIN (5V) + PWR_FLAG
    p19_vin = (u1["19"][0] - g(3), u1["19"][1])
    sch.add_wire(u1["19"], p19_vin)
    sch.add_junction(p19_vin)
    sch.add_power("+5V", p19_vin[0], p19_vin[1] - g(1))
    sch.add_wire(p19_vin, (p19_vin[0], p19_vin[1] - g(1)))
    sch.add_pwr_flag(p19_vin[0] - g(2), p19_vin[1], angle=90)
    sch.add_wire(p19_vin, (p19_vin[0] - g(2), p19_vin[1]))

    # U1 Pin 38 GND (right side top)
    p38_gnd = (u1["38"][0] + g(3), u1["38"][1])
    sch.add_wire(u1["38"], p38_gnd)
    sch.add_power("GND", p38_gnd[0], p38_gnd[1])

    # Note on Pin 25 (GPIO0 BOOT)
    sch.add_text(
        "Onboard BOOT button (INPUT_PULLUP)",
        u1["25"][0] + g(1.2), u1["25"][1], size=0.9, italic=True, color=(71, 85, 105, 1.0),
    )

    # ------------------------------------------------------------------
    # 1. TOP-LEFT: SCT-013 + 3.5mm TRS Jack + 1.65V Bias Network -> U1 Pin 5 (GPIO34)
    # ------------------------------------------------------------------
    ct1 = sch.add_symbol(
        "DriftSense:SCT013_100A_1V", "CT1", "SCT-013",
        g(9), g(14), footprint=FP_HDR2,
        ref_offset=(0.0, -g(2.4)), val_offset=(0.0, g(2.4)),
    )
    j1 = sch.add_symbol(
        "Connector:AudioJack3", "J1", "3.5mm TRS",
        g(18), g(14), footprint=FP_JACK,
        ref_offset=(0.0, -g(3.3)), val_offset=(0.0, g(3.3)),
    )
    sch.add_wire(ct1["1"], j1["4"])
    sch.add_wire(ct1["2"], j1["5"])

    # J1 Ring (2) -> NC
    sch.add_no_connect(j1["R" if "R" in j1 else "2"])

    # MID_1V65 node on J1 Tip (1)
    mid_pt = (g(26), j1["1"][1])
    sch.add_wire(j1["1"], mid_pt)
    sch.add_junction(mid_pt)
    sch.add_text("MID_1V65 (~1.65V DC)", mid_pt[0] + g(0.6), mid_pt[1] - g(0.8), size=0.95, bold=True, color=(3, 105, 161, 1.0))

    # R2 (10k) from +3.3V to MID_1V65
    r2 = sch.add_symbol(
        "Device:R", "R2", "10k",
        g(26), g(9), footprint=FP_R,
        ref_offset=(-g(1.6), -g(0.5)), val_offset=(-g(1.6), g(0.7)),
    )
    sch.add_wire(r2["2"], mid_pt)
    sch.add_wire(r2["1"], (g(26), g(7)))
    sch.add_power("+3.3V", g(26), g(7))

    # R3 (10k) from MID_1V65 to GND
    r3 = sch.add_symbol(
        "Device:R", "R3", "10k",
        g(26), g(15), footprint=FP_R,
        ref_offset=(-g(1.6), -g(0.5)), val_offset=(-g(1.6), g(0.7)),
    )
    sch.add_wire(r3["1"], mid_pt)
    sch.add_wire(r3["2"], (g(26), g(17)))
    sch.add_power("GND", g(26), g(17))

    # C2 (100uF polarized electrolytic) from MID_1V65 to GND
    c2_top = (g(32), j1["1"][1])
    sch.add_wire(mid_pt, c2_top)
    c2 = sch.add_symbol(
        "Device:C_Polarized", "C2", "100uF",
        g(32), g(15), footprint=FP_C_POL,
        ref_offset=(g(1.7), -g(0.5)), val_offset=(g(2.0), g(0.7)),
    )
    sch.add_wire(c2["1"], c2_top)
    sch.add_wire(c2["2"], (g(32), g(17)))
    sch.add_power("GND", g(32), g(17))

    # J1 Sleeve (3) -> direct orthogonal wire to U1 Pin 5 (GPIO34, gy=28) + C3 filter
    ct_jct = (g(38), j1["3"][1])
    sch.add_wire(j1["3"], ct_jct)
    sch.add_junction(ct_jct)

    c3 = sch.add_symbol(
        "Device:C", "C3", "0.1uF",
        g(38), j1["3"][1] + g(3), footprint=FP_C_DISC,
        ref_offset=(g(1.7), -g(0.5)), val_offset=(g(1.9), g(0.7)),
    )
    sch.add_wire(ct_jct, c3["1"])
    sch.add_wire(c3["2"], (g(38), c3["2"][1] + g(1)))
    sch.add_power("GND", g(38), c3["2"][1] + g(1))

    # Route J1 Sleeve -> across open top lane -> down at gx=42 -> straight into U1 Pin 5 (GPIO34)
    sch.add_wire(ct_jct, (g(42), ct_jct[1]))
    sch.add_wire((g(42), ct_jct[1]), (g(42), u1["5"][1]))
    sch.add_wire((g(42), u1["5"][1]), u1["5"])

    sch.add_text(
        "SCT-013 100A/1V: internal burden resistor — NO external burden resistor",
        g(6), g(22.5), size=0.95, italic=True, color=(3, 105, 161, 1.0),
    )

    # ------------------------------------------------------------------
    # 2. MID-LEFT: GY-61 ADXL335 (5-pin) -> Straight horizontal to U1 Pins 6, 7, 8
    # ------------------------------------------------------------------
    u3 = sch.add_symbol(
        "DriftSense:ADXL335_GY61", "U3", "ADXL335 (GY-61)",
        g(24), g(32), footprint=FP_HDR5,
        ref_offset=(0.0, -g(6.0)), val_offset=(0.0, g(6.0)),
    )
    # 1: VCC -> +3.3V
    sch.add_wire(u3["1"], (u3["1"][0] + g(3), u3["1"][1]))
    sch.add_power("+3.3V", u3["1"][0] + g(3), u3["1"][1])
    # 2: X_OUT -> straight horizontal to U1 Pin 6 (GPIO35)
    sch.add_wire(u3["2"], u1["6"])
    # 3: Y_OUT -> straight horizontal to U1 Pin 7 (GPIO32)
    sch.add_wire(u3["3"], u1["7"])
    # 4: Z_OUT -> straight horizontal to U1 Pin 8 (GPIO33)
    sch.add_wire(u3["4"], u1["8"])
    sch.add_text("Primary Sampled Axis", g(38), u3["4"][1] - g(0.65), size=0.88, bold=True, color=(67, 56, 202, 1.0))
    # 5: GND -> GND (step down to keep clear of LED1 row)
    sch.add_wire(u3["5"], (u3["5"][0] + g(2), u3["5"][1]))
    sch.add_wire((u3["5"][0] + g(2), u3["5"][1]), (u3["5"][0] + g(2), u3["5"][1] + g(1)))
    sch.add_power("GND", u3["5"][0] + g(2), u3["5"][1] + g(1))

    # ------------------------------------------------------------------
    # 3. BOTTOM-LEFT: 3x Status LEDs -> Direct wires from U1 Pins 9, 10, 11
    # ------------------------------------------------------------------
    led_rows = [
        ("9",  g(40), g(46), "D1", "Green LED", "R4", "330R"),
        ("10", g(38), g(51), "D2", "Amber LED", "R5", "330R"),
        ("11", g(36), g(56), "D3", "Red LED",   "R6", "330R"),
    ]
    for pin_num, elbow_x, row_y, dref, dval, rref, rval in led_rows:
        # Orthogonal route from U1 pin -> elbow_x -> row_y -> D Anode
        sch.add_wire(u1[pin_num], (elbow_x, u1[pin_num][1]))
        sch.add_wire((elbow_x, u1[pin_num][1]), (elbow_x, row_y))
        d_sym = sch.add_symbol(
            "Device:LED", dref, dval,
            g(29), row_y, angle=180, footprint=FP_LED,  # Anode right (facing U1), Cathode left (facing R/GND)
            ref_offset=(0.0, -g(1.6)), val_offset=(0.0, g(1.6)),
        )
        sch.add_wire((elbow_x, row_y), d_sym["2"])
        r_sym = sch.add_symbol(
            "Device:R", rref, rval,
            g(19), row_y, angle=90, footprint=FP_R,
            ref_offset=(0.0, -g(1.1)), val_offset=(0.0, g(1.3)),
        )
        sch.add_wire(d_sym["1"], r_sym["1"])
        gnd_x = g(13)
        sch.add_wire(r_sym["2"], (gnd_x, row_y))
        sch.add_power("GND", gnd_x, row_y)

    # ------------------------------------------------------------------
    # 4. UPPER-RIGHT: 5V Active Buzzer Driver -> Straight from U1 Pin 30 (GPIO18)
    # ------------------------------------------------------------------
    r7 = sch.add_symbol(
        "Device:R", "R7", "1k",
        g(76), u1["30"][1], angle=90, footprint=FP_R,
        ref_offset=(0.0, -g(1.1)), val_offset=(0.0, g(1.3)),
    )
    sch.add_wire(u1["30"], r7["1"])

    q1 = sch.add_symbol(
        "Transistor_BJT:BC547", "Q1", "BC547",
        g(87), u1["30"][1], footprint=FP_TO92,
        ref_offset=(g(2.3), -g(0.5)), val_offset=(g(2.3), g(0.8)),
    )
    sch.add_wire(r7["2"], q1["2"])  # Base (B)
    # Route Q1 Emitter (E) right to GND so it never touches U2's +3.3V symbol
    q1_e_elbow = (q1["3"][0] + g(2), q1["3"][1])
    sch.add_wire(q1["3"], q1_e_elbow)
    sch.add_power("GND", q1_e_elbow[0], q1_e_elbow[1])  # Emitter (E)

    bz1 = sch.add_symbol(
        "Device:Buzzer", "BZ1", "5V Active Buzzer",
        q1["1"][0], g(29), footprint=FP_BZ,
        ref_offset=(g(2.9), -g(0.5)), val_offset=(g(4.2), g(0.8)),
    )
    sch.add_wire(q1["1"], bz1["2"])  # Collector (C) -> Buzzer (-)
    sch.add_wire(bz1["1"], (bz1["1"][0], g(25)))
    sch.add_power("+5V", bz1["1"][0], g(25))

    # ------------------------------------------------------------------
    # 5. MID-RIGHT: DS18B20 Waterproof Temp Probe -> Straight from U1 Pin 26 (GPIO4)
    # ------------------------------------------------------------------
    u2 = sch.add_symbol(
        "DriftSense:DS18B20_Probe", "U2", "DS18B20",
        g(94), u1["26"][1], footprint=FP_HDR3,
        ref_offset=(0.0, -g(3.9)), val_offset=(0.0, g(3.9)),
    )
    # 1: Red (VCC) -> +3.3V
    sch.add_wire(u2["1"], (u2["1"][0] - g(3), u2["1"][1]))
    sch.add_power("+3.3V", u2["1"][0] - g(3), u2["1"][1])

    # 2: Yellow (DQ) -> straight horizontal to U1 Pin 26 (GPIO4), R1 pull-up to +3.3V
    dq_jct = (g(80), u1["26"][1])
    sch.add_wire(u1["26"], dq_jct)
    sch.add_wire(dq_jct, u2["2"])
    sch.add_junction(dq_jct)

    r1 = sch.add_symbol(
        "Device:R", "R1", "4.7k",
        g(80), g(41), footprint=FP_R,
        ref_offset=(-g(1.6), -g(0.5)), val_offset=(-g(1.6), g(0.7)),
    )
    sch.add_wire(r1["2"], dq_jct)
    sch.add_wire(r1["1"], (g(80), g(39)))
    sch.add_power("+3.3V", g(80), g(39))

    # 3: Black (GND) -> GND
    sch.add_wire(u2["3"], (u2["3"][0] - g(3), u2["3"][1]))
    sch.add_power("GND", u2["3"][0] - g(3), u2["3"][1])

    # ------------------------------------------------------------------
    # 6. BOTTOM-RIGHT: SINGLE DASHED BOX — ISOLATED 9V DC MOTOR RIG
    # Zero global power symbols (+3.3V, +5V, GND) inside!
    # ------------------------------------------------------------------
    sch.add_rect(g(76), g(52), g(111), g(65), stroke_width=0.35, stroke_type="dash", color=(185, 28, 28, 1.0))

    bt1 = sch.add_symbol(
        "Device:Battery", "BT1", "9V Battery",
        g(81), g(58), footprint=FP_HDR2,
        ref_offset=(-g(2.0), -g(0.5)), val_offset=(-g(2.2), g(0.8)),
    )
    sw1 = sch.add_symbol(
        "Switch:SW_SPST", "SW1", "Opt. Switch",
        g(90), bt1["1"][1], footprint=FP_SW,
        ref_offset=(0.0, -g(1.3)), val_offset=(0.0, g(1.3)),
    )
    m1 = sch.add_symbol(
        "Motor:Motor_DC", "M1", "5V-9V Motor",
        g(99), g(58), footprint=FP_HDR2,
        ref_offset=(-g(2.6), -g(0.5)), val_offset=(-g(2.6), g(0.8)),
    )
    c4 = sch.add_symbol(
        "Device:C", "C4", "0.1uF (Opt.)",
        g(106), g(58), footprint=FP_C_DISC,
        ref_offset=(g(1.6), -g(0.5)), val_offset=(g(2.1), g(0.8)),
    )
    sch.add_wire(bt1["1"], sw1["1"])
    sch.add_wire(sw1["2"], m1["1"])
    sch.add_junction(m1["1"])
    c4_top_corner = (c4["1"][0], m1["1"][1])
    sch.add_wire(m1["1"], c4_top_corner)
    sch.add_wire(c4_top_corner, c4["1"])

    sch.add_wire(bt1["2"], m1["2"])
    sch.add_junction(m1["2"])
    c4_bot_corner = (c4["2"][0], m1["2"][1])
    sch.add_wire(m1["2"], c4_bot_corner)
    sch.add_wire(c4_bot_corner, c4["2"])

    sch.add_text(
        "ISOLATED RIG — NO SHARED GND OR POWER WITH ESP32",
        g(93.5), g(63.5), size=1.0, bold=True, color=(185, 28, 28, 1.0), justify="center",
    )

    return sch


def build_kicad_pro() -> str:
    pro = {
        "board": {"3dviewports": [], "design_settings": {}, "ipc2581": {}, "layer_presets": [], "viewports": []},
        "boards": [],
        "cvpcb": {"equivalence_files": []},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": f"{PROJECT_NAME}.kicad_pro", "version": 1},
        "net_settings": {"classes": [{"bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1, "name": "Default", "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)", "track_width": 0.25, "via_diameter": 0.8, "via_drill": 0.4, "wire_width": 6}], "meta": {"version": 3}},
        "pcbnew": {"last_paths": {"gencad": "", "idf": "", "netlist": "", "specctra_dsn": "", "step": "", "vrml": ""}, "page_layout_descr_file": ""},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [],
        "text_variables": {},
    }
    return json.dumps(pro, indent=2) + "\n"


# ---------------------------------------------------------------------------
# Validator & Visual Preview Renderer (SVG + PNG)
# ---------------------------------------------------------------------------

def validate_schematic(sch: KiCadSchematicBuilder, sexpr: str) -> List[str]:
    errors: List[str] = []

    depth = 0
    in_str = False
    esc = False
    for ch in sexpr:
        if esc:
            esc = False
            continue
        if ch == "\\" and in_str:
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    errors.append("Unmatched closing parenthesis.")
                    break
    if depth != 0:
        errors.append(f"Unbalanced parentheses: final depth = {depth}")

    if len(sch.all_uuids) != len(set(sch.all_uuids)):
        errors.append("Duplicate UUID detected.")

    def on_grid(pt: Tuple[float, float]) -> bool:
        return all(abs(round(c / GRID) * GRID - c) < 1e-3 for c in pt)

    for sym in sch.symbols_meta:
        if not on_grid(sym["pos"]):
            errors.append(f"Off-grid symbol origin: {sym['ref']} at {sym['pos']}")
        for pn, pt in sym["pins"].items():
            if not on_grid(pt):
                errors.append(f"Off-grid pin: {sym['ref']}.{pn} at {pt}")
    for p1, p2 in sch.wires_meta:
        if not on_grid(p1) or not on_grid(p2):
            errors.append(f"Off-grid wire: {p1} -> {p2}")

    # Connectivity graph
    adj: Dict[str, set] = defaultdict(set)

    def nid(pt: Tuple[float, float]) -> str:
        return f"pt:{round(pt[0], 3)},{round(pt[1], 3)}"

    for p1, p2 in sch.wires_meta:
        a, b = nid(p1), nid(p2)
        adj[a].add(b)
        adj[b].add(a)

    for sym in sch.symbols_meta:
        if sym["is_power"] and sym["lib_id"] != "power:PWR_FLAG":
            rail = sym["value"]
            a, b = nid(sym["pins"]["1"]), f"pwr:{rail}"
            adj[a].add(b)
            adj[b].add(a)

    nc_set = {nid(pt) for pt in sch.no_connects_meta}
    pin_lookup: Dict[str, Tuple[float, float]] = {}
    for sym in sch.symbols_meta:
        for pn, pt in sym["pins"].items():
            pin_lookup[f"{sym['ref']}.{pn}"] = pt
            if not sym["is_power"]:
                n = nid(pt)
                if n not in adj and n not in nc_set:
                    errors.append(f"Floating pin: {sym['ref']}.{pn} at {pt}")

    def connected(start: str) -> set:
        seen = {start}
        dq = deque([start])
        while dq:
            cur = dq.popleft()
            for nxt in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    dq.append(nxt)
        return seen

    def assert_net(pa: str, pb: str) -> None:
        if nid(pin_lookup[pb]) not in connected(nid(pin_lookup[pa])):
            errors.append(f"NET BREAK: {pa} is NOT connected to {pb}")

    # Verify all active connections
    assert_net("U1.1", "C1.1")
    assert_net("U1.1", "U3.1")
    assert_net("U1.1", "R2.1")
    assert_net("U1.1", "U2.1")
    assert_net("U1.1", "R1.1")
    assert_net("U1.5", "J1.3")   # GPIO34 -> J1 Sleeve
    assert_net("U1.5", "C3.1")   # GPIO34 -> C3
    assert_net("U1.6", "U3.2")   # GPIO35 -> X_OUT
    assert_net("U1.7", "U3.3")   # GPIO32 -> Y_OUT
    assert_net("U1.8", "U3.4")   # GPIO33 -> Z_OUT
    assert_net("U1.9", "D1.2")   # GPIO25 -> D1 Anode
    assert_net("D1.1", "R4.1")
    assert_net("U1.10", "D2.2")  # GPIO26 -> D2 Anode
    assert_net("D2.1", "R5.1")
    assert_net("U1.11", "D3.2")  # GPIO27 -> D3 Anode
    assert_net("D3.1", "R6.1")
    assert_net("U1.19", "BZ1.1") # VIN (5V) -> Buzzer (+)
    assert_net("U1.30", "R7.1")  # GPIO18 -> R7
    assert_net("R7.2", "Q1.2")   # R7 -> Q1 Base
    assert_net("Q1.1", "BZ1.2")  # Q1 Collector -> Buzzer (-)
    assert_net("U1.26", "U2.2")  # GPIO4 -> DS18B20 DQ
    assert_net("U1.26", "R1.2")  # GPIO4 -> R1 pull-up
    assert_net("R2.2", "R3.1")   # MID_1V65
    assert_net("R2.2", "C2.1")
    assert_net("R2.2", "J1.1")
    assert_net("CT1.1", "J1.4")
    assert_net("CT1.2", "J1.5")
    assert_net("BT1.1", "SW1.1")
    assert_net("SW1.2", "M1.1")
    assert_net("M1.1", "C4.1")
    assert_net("BT1.2", "M1.2")
    assert_net("M1.2", "C4.2")

    # Isolated rig check
    for rp in ["BT1.1", "BT1.2", "SW1.1", "SW1.2", "M1.1", "M1.2", "C4.1", "C4.2"]:
        cnet = connected(nid(pin_lookup[rp]))
        for forbidden in ["pwr:GND", "pwr:+3.3V", "pwr:+5V"]:
            if forbidden in cnet:
                errors.append(f"ISOLATION VIOLATION: {rp} touches {forbidden}")

    return errors


def render_preview(sch: KiCadSchematicBuilder, svg_path: Path, png_path: Path) -> None:
    """Render a crisp A4 Landscape engineering preview matching KiCad geometry."""
    fig, ax = plt.subplots(figsize=(16.5, 11.67), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0, 297)
    ax.set_ylim(210, 0)  # +Y down like KiCad
    ax.set_aspect("equal")
    ax.axis("off")

    # A4 sheet frame & title block
    ax.add_patch(Rectangle((6, 6), 285, 198, fill=False, ec="#64748b", lw=1.0))
    ax.add_patch(Rectangle((189, 174), 102, 30, fill=True, fc="#f8fafc", ec="#475569", lw=1.0))
    ax.text(192, 181, "DriftSense Edge Node — 38-Pin ESP32 Schematic", fontsize=8.8, fontweight="bold", color="#0f172a", va="center")
    ax.text(192, 189, "Full physical headers · Direct wiring · NC on unused pins", fontsize=6.6, color="#334155", va="center")
    ax.text(192, 196, "Rev: 2.0   |   Date: 2026-12-15   |   Sheet: A4 Landscape", fontsize=6.4, color="#64748b", va="center")

    # Dashed isolation box
    for x1, y1, x2, y2, sw, st, col in sch.rects_meta:
        ec = (col[0] / 255, col[1] / 255, col[2] / 255)
        ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, fill=False, ec=ec, ls=(0, (5, 3)), lw=1.3))

    # Wires
    for p1, p2 in sch.wires_meta:
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color="#15803d", lw=1.05, solid_capstyle="round", zorder=2)

    # Junctions
    for pt in sch.junctions_meta:
        ax.plot(pt[0], pt[1], "o", color="#15803d", ms=3.5, zorder=4)

    # No-connect X markers
    for pt in sch.no_connects_meta:
        ax.plot(pt[0], pt[1], "x", color="#1e3a8a", ms=4.2, mew=1.0, zorder=5)

    # Draw symbols
    for s in sch.symbols_meta:
        x, y = s["pos"]
        lib = s["lib_id"]
        if lib == "power:+3.3V":
            ax.plot([x, x], [y, y - 2.54], color="#b91c1c", lw=0.9)
            ax.plot([x - 0.8, x, x + 0.8], [y - 1.3, y - 2.54, y - 1.3], color="#b91c1c", lw=0.9)
            ax.text(x, y - 3.1, "+3.3V", fontsize=5.2, fontweight="bold", color="#b91c1c", ha="center", va="bottom")
        elif lib == "power:+5V":
            ax.plot([x, x], [y, y - 2.54], color="#c2410c", lw=0.9)
            ax.plot([x - 0.8, x, x + 0.8], [y - 1.3, y - 2.54, y - 1.3], color="#c2410c", lw=0.9)
            ax.text(x, y - 3.1, "+5V", fontsize=5.2, fontweight="bold", color="#c2410c", ha="center", va="bottom")
        elif lib == "power:GND":
            ax.plot([x, x], [y, y + 1.27], color="#0f172a", lw=0.9)
            ax.add_patch(MplPolygon([[x - 1.2, y + 1.27], [x + 1.2, y + 1.27], [x, y + 2.6]], closed=True, fill=False, ec="#0f172a", lw=0.9))
            ax.text(x, y + 3.2, "GND", fontsize=4.8, color="#0f172a", ha="center", va="top")
        elif lib == "power:PWR_FLAG":
            ax.plot([x, x - 1.2], [y, y], color="#475569", lw=0.7)
            ax.add_patch(MplPolygon([[x - 1.2, y], [x - 2.0, y - 0.8], [x - 2.8, y], [x - 2.0, y + 0.8]], closed=True, fc="#f1f5f9", ec="#475569", lw=0.6))
        elif lib == "DriftSense:ESP32_DevKit_38Pin":
            ax.add_patch(Rectangle((x - 15.24, y - 48.26), 30.48, 96.52, fc="#fefce8", ec="#7f1d1d", lw=1.4, zorder=1))
            ax.text(x, y - 2.2, "ESP32", fontsize=9.0, fontweight="bold", color="#7f1d1d", ha="center", va="center")
            ax.text(x, y + 1.2, "DevKit", fontsize=7.5, color="#7f1d1d", ha="center", va="center")
            ax.text(x, y + 4.0, "(38-pin)", fontsize=6.5, color="#7f1d1d", ha="center", va="center")
            ax.text(x, y - 45.8, "[PCB Antenna]", fontsize=4.6, style="italic", color="#64748b", ha="center", va="center")
            ax.text(x, y + 45.8, "[Micro-USB]", fontsize=4.6, style="italic", color="#64748b", ha="center", va="center")
            for pnum, (px, py, pname, _) in sch.pin_map[lib].items():
                wx, wy = s["pins"][pnum]
                edge_x = x - 15.24 if px < 0 else x + 15.24
                ax.plot([wx, edge_x], [wy, wy], color="#7f1d1d", lw=0.8, zorder=2)
                if px < 0:
                    ax.text(edge_x + 0.7, wy, pname, fontsize=4.8, color="#0f172a", ha="left", va="center")
                    ax.text(edge_x - 0.6, wy - 0.7, pnum, fontsize=4.0, color="#64748b", ha="right", va="bottom")
                else:
                    ax.text(edge_x - 0.7, wy, pname, fontsize=4.8, color="#0f172a", ha="right", va="center")
                    ax.text(edge_x + 0.6, wy - 0.7, pnum, fontsize=4.0, color="#64748b", ha="left", va="bottom")
        elif lib in ("DriftSense:ADXL335_GY61", "DriftSense:DS18B20_Probe", "Connector:AudioJack3", "DriftSense:SCT013_100A_1V"):
            sizes = {
                "DriftSense:ADXL335_GY61": (15.24, 25.4, "ADXL335\n(GY-61)", -1.8),
                "DriftSense:DS18B20_Probe": (15.24, 15.24, "DS18B20\nProbe", 2.2),
                "Connector:AudioJack3": (10.16, 12.7, "3.5mm\nTRS", -1.4),
                "DriftSense:SCT013_100A_1V": (6.35, 7.62, "SCT-013\n100A/1V", -0.6),
            }
            bw, bh, lbl, txoff = sizes[lib]
            ax.add_patch(Rectangle((x - bw / 2, y - bh / 2), bw, bh, fc="#fefce8", ec="#7f1d1d", lw=1.1, zorder=1))
            ax.text(x + txoff, y, lbl, fontsize=5.3, fontweight="bold", color="#7f1d1d", ha="center", va="center")
            for pnum, (px, py, pname, _) in sch.pin_map[lib].items():
                wx, wy = s["pins"][pnum]
                ex = x - bw / 2 if px < 0 else x + bw / 2
                ax.plot([wx, ex], [wy, wy], color="#7f1d1d", lw=0.8)
                if pname not in ("P+", "P-"):
                    if px < 0:
                        ax.text(ex + 0.5, wy, pname, fontsize=4.2, color="#0f172a", ha="left", va="center")
                    else:
                        ax.text(ex - 0.5, wy, pname, fontsize=4.2, color="#0f172a", ha="right", va="center")
        elif lib == "Device:R":
            if s["angle"] == 90:
                ax.add_patch(Rectangle((x - 1.9, y - 0.85), 3.8, 1.7, fc="white", ec="#7f1d1d", lw=1.0, zorder=3))
                ax.plot([x - 2.54, x + 2.54], [y, y], color="#7f1d1d", lw=0.8, zorder=2)
            else:
                ax.add_patch(Rectangle((x - 0.85, y - 1.9), 1.7, 3.8, fc="white", ec="#7f1d1d", lw=1.0, zorder=3))
                ax.plot([x, x], [y - 2.54, y + 2.54], color="#7f1d1d", lw=0.8, zorder=2)
        elif lib in ("Device:C", "Device:C_Polarized"):
            ax.plot([x, x], [y - 2.54, y - 0.5], color="#7f1d1d", lw=0.85)
            ax.plot([x, x], [y + 0.5, y + 2.54], color="#7f1d1d", lw=0.85)
            ax.plot([x - 1.5, x + 1.5], [y - 0.5, y - 0.5], color="#7f1d1d", lw=1.4)
            ax.plot([x - 1.5, x + 1.5], [y + 0.5, y + 0.5], color="#7f1d1d", lw=1.4 if lib == "Device:C" else 2.2)
            if lib == "Device:C_Polarized":
                ax.text(x - 1.6, y - 1.4, "+", fontsize=5.2, fontweight="bold", color="#b91c1c", ha="center", va="center")
        elif lib == "Device:LED":
            lcol = "#15803d" if "Green" in s["value"] else ("#d97706" if "Amber" in s["value"] else "#dc2626")
            ax.plot([x - 2.54, x + 2.54], [y, y], color=lcol, lw=0.9, zorder=2)
            ax.add_patch(MplPolygon([[x + 1.0, y - 1.1], [x + 1.0, y + 1.1], [x - 1.0, y]], closed=True, fc=lcol, ec=lcol, lw=0.9, zorder=3))
            ax.plot([x - 1.0, x - 1.0], [y - 1.1, y + 1.1], color=lcol, lw=1.3, zorder=3)
            ax.annotate("", xy=(x - 1.3, y - 2.6), xytext=(x - 0.2, y - 1.4), arrowprops=dict(arrowstyle="->", color=lcol, lw=0.7))
        elif lib == "Transistor_BJT:BC547":
            ax.add_patch(MplCircle((x + 0.76, y), 2.75, fc="white", ec="#7f1d1d", lw=1.0, zorder=2))
            ax.plot([x - 5.08, x - 0.5], [y, y], color="#7f1d1d", lw=0.9)
            ax.plot([x - 0.5, x - 0.5], [y - 1.5, y + 1.5], color="#7f1d1d", lw=1.6)
            ax.plot([x - 0.5, x + 2.54], [y - 0.5, y - 2.54], color="#7f1d1d", lw=0.9)
            ax.plot([x + 2.54, x + 2.54], [y - 2.54, y - 5.08], color="#7f1d1d", lw=0.9)
            ax.plot([x - 0.5, x + 2.54], [y + 0.5, y + 2.54], color="#7f1d1d", lw=0.9)
            ax.plot([x + 2.54, x + 2.54], [y + 2.54, y + 5.08], color="#7f1d1d", lw=0.9)
            ax.text(x - 1.8, y - 1.1, "B", fontsize=4.2, fontweight="bold")
            ax.text(x + 3.0, y - 3.6, "C", fontsize=4.2, fontweight="bold")
            ax.text(x + 3.0, y + 3.6, "E", fontsize=4.2, fontweight="bold")
        elif lib == "Device:Buzzer":
            ax.add_patch(Rectangle((x - 3.81, y - 2.54), 7.62, 5.08, fc="#fef3c7", ec="#b45309", lw=1.1, zorder=2))
            ax.plot([x, x], [y - 5.08, y - 2.54], color="#7f1d1d", lw=0.9)
            ax.plot([x, x], [y + 2.54, y + 5.08], color="#7f1d1d", lw=0.9)
            ax.text(x, y, "Buzzer\n(+ / −)", fontsize=4.8, fontweight="bold", color="#92400e", ha="center", va="center")
        elif lib == "Device:Battery":
            ax.plot([x, x], [y - 5.08, y - 1.2], color="#7f1d1d", lw=0.9)
            ax.plot([x, x], [y + 1.4, y + 5.08], color="#7f1d1d", lw=0.9)
            ax.plot([x - 2.0, x + 2.0], [y - 1.2, y - 1.2], color="#7f1d1d", lw=1.4)
            ax.plot([x - 1.0, x + 1.0], [y - 0.2, y - 0.2], color="#7f1d1d", lw=1.8)
            ax.plot([x - 2.0, x + 2.0], [y + 0.6, y + 0.6], color="#7f1d1d", lw=1.4)
            ax.plot([x - 1.0, x + 1.0], [y + 1.4, y + 1.4], color="#7f1d1d", lw=1.8)
            ax.text(x + 1.4, y - 2.8, "+", fontsize=5.2, fontweight="bold", color="#b91c1c")
            ax.text(x + 1.4, y + 2.8, "−", fontsize=5.5, fontweight="bold", color="#0f172a")
        elif lib == "Switch:SW_SPST":
            ax.plot([x - 5.08, x - 1.8], [y, y], color="#7f1d1d", lw=0.9)
            ax.plot([x + 1.8, x + 5.08], [y, y], color="#7f1d1d", lw=0.9)
            ax.add_patch(MplCircle((x - 1.8, y), 0.45, fc="white", ec="#7f1d1d", lw=0.9, zorder=3))
            ax.add_patch(MplCircle((x + 1.8, y), 0.45, fc="white", ec="#7f1d1d", lw=0.9, zorder=3))
            ax.plot([x - 1.4, x + 1.6], [y - 0.2, y - 1.6], color="#7f1d1d", lw=1.0)
        elif lib == "Motor:Motor_DC":
            ax.plot([x, x], [y - 5.08, y - 2.54], color="#7f1d1d", lw=0.9)
            ax.plot([x, x], [y + 2.54, y + 5.08], color="#7f1d1d", lw=0.9)
            ax.add_patch(MplCircle((x, y), 2.54, fc="white", ec="#7f1d1d", lw=1.1, zorder=2))
            ax.text(x, y, "M", fontsize=7.0, fontweight="bold", color="#7f1d1d", ha="center", va="center")

        if not s["hide_ref"]:
            ax.text(s["ref_pos"][0], s["ref_pos"][1], s["ref"], fontsize=5.0, fontweight="bold", color="#0f172a", ha="center", va="center")
        if not s["hide_val"] and not s["is_power"]:
            ax.text(s["val_pos"][0], s["val_pos"][1], s["value"], fontsize=4.6, color="#334155", ha="center", va="center")

    # Free annotations
    for txt, tx, ty, sz, bld, itl, col, just in sch.texts_meta:
        tc = (col[0] / 255, col[1] / 255, col[2] / 255) if col else "#0f172a"
        ax.text(tx, ty, txt, fontsize=sz * 4.7, fontweight="bold" if bld else "normal",
                style="italic" if itl else "normal", color=tc, ha=just, va="center")

    plt.tight_layout(pad=0.15)
    fig.savefig(svg_path, format="svg", facecolor="white", bbox_inches="tight", pad_inches=0.1)
    fig.savefig(png_path, format="png", dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)

    sch = build_driftsense_kicad()
    sexpr = sch.render()

    sch_path = out_dir / f"{PROJECT_NAME}.kicad_sch"
    pro_path = out_dir / f"{PROJECT_NAME}.kicad_pro"
    svg_path = out_dir / "driftsense_kicad_preview.svg"
    png_path = out_dir / "driftsense_kicad_preview.png"

    sch_path.write_text(sexpr, encoding="utf-8")
    pro_path.write_text(build_kicad_pro(), encoding="utf-8")
    render_preview(sch, svg_path, png_path)

    errors = validate_schematic(sch, sexpr)

    print(f"Generated: {pro_path}")
    print(f"Generated: {sch_path}")
    print(f"Generated: {svg_path}")
    print(f"Generated: {png_path}")
    print(f"Symbols: {len(sch.symbols_meta)} (non-power: {sum(not s['is_power'] for s in sch.symbols_meta)}) | Wires: {len(sch.wires_meta)} | NC: {len(sch.no_connects_meta)} | UUIDs: {len(sch.all_uuids)}")
    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print("  -", e)
        raise SystemExit(1)
    print("VALIDATION PASSED: 0 errors (38-pin ESP32, direct point-to-point wiring, all unused pins marked NC, motor rig 100% isolated).")


if __name__ == "__main__":
    main()
