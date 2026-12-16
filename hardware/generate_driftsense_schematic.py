"""
Generate a publication-grade electrical schematic of the
DriftSense ESP32 Edge Node using schemdraw 0.23 and matplotlib.

Outputs:
  - driftsense_schematic.svg
  - driftsense_schematic.png (300 DPI, crisp white background)
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

import schemdraw
import schemdraw.elements as elm


def add_group_box(
    ax,
    x0,
    y0,
    x1,
    y1,
    title,
    *,
    edgecolor="#475569",
    facecolor="#f8fafc",
    title_color="#0f172a",
    linestyle=(0, (5, 3)),
    linewidth=1.35,
    title_fontsize=9.0,
    pad_top=0.30,
):
    """Draw a rounded dashed functional group box with a header title."""
    patch = FancyBboxPatch(
        (x0, y0),
        x1 - x0,
        y1 - y0,
        boxstyle="round,pad=0.04,rounding_size=0.30",
        edgecolor=edgecolor,
        facecolor=facecolor,
        linestyle=linestyle,
        linewidth=linewidth,
        zorder=-10,
    )
    ax.add_patch(patch)
    ax.text(
        x0 + 0.35,
        y1 - pad_top,
        title,
        fontsize=title_fontsize,
        fontweight="bold",
        color=title_color,
        va="top",
        ha="left",
        zorder=5,
    )


def build_schematic(
    svg_path="driftsense_schematic.svg",
    png_path="driftsense_schematic.png",
):
    schemdraw.theme("default")

    fig, ax = plt.subplots(figsize=(18.5, 13.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    d = schemdraw.Drawing(canvas=ax, show=False)
    d.config(
        fontsize=8.8,
        font="DejaVu Sans",
        color="#1e293b",
        lw=1.35,
        inches_per_unit=0.36,
        margin=0.4,
    )

    # ------------------------------------------------------------------
    # CENTRAL BLOCK: ESP32 DevKit V1 (30-pin)
    # ------------------------------------------------------------------
    left_pins = [
        elm.IcPin(name="3V3", side="left", slot="7/7", lblsize=8.0),
        elm.IcPin(name="GND", anchorname="GND_L", side="left", slot="6/7", lblsize=8.0),
        elm.IcPin(name="GPIO 4", side="left", slot="5/7", lblsize=8.0),
        elm.IcPin(name="GPIO 35 (ADC1)", side="left", slot="4/7", lblsize=7.6),
        elm.IcPin(name="GPIO 32 (ADC1)", side="left", slot="3/7", lblsize=7.6),
        elm.IcPin(name="GPIO 33 (ADC1)", side="left", slot="2/7", lblsize=7.6),
        elm.IcPin(name="GPIO 34 (ADC1)", side="left", slot="1/7", lblsize=7.6),
    ]
    right_pins = [
        elm.IcPin(name="VIN (+5V)", side="right", slot="6/6", lblsize=7.8),
        elm.IcPin(name="GPIO 25", side="right", slot="5/6", lblsize=8.0),
        elm.IcPin(name="GPIO 26", side="right", slot="4/6", lblsize=8.0),
        elm.IcPin(name="GPIO 27", side="right", slot="3/6", lblsize=8.0),
        elm.IcPin(name="GPIO 18", side="right", slot="2/6", lblsize=8.0),
        elm.IcPin(name="GND", anchorname="GND_R", side="right", slot="1/6", lblsize=8.0),
    ]
    esp = (
        elm.Ic(
            size=(7.6, 11.8),
            pins=left_pins + right_pins,
            leadlen=0.7,
            edgepadH=0.85,
            edgepadW=0.45,
            fill="#eff6ff",
            color="#1e3a8a",
            lw=1.9,
            anchor="center",
        )
        .right()
        .at((0, -0.3))
    )
    d += esp

    p_3v3 = esp.absanchors["3V3"]
    p_gnd_l = esp.absanchors["GND_L"]
    p_gpio4 = esp.absanchors["GPIO 4"]
    p_gpio35 = esp.absanchors["GPIO 35 (ADC1)"]
    p_gpio32 = esp.absanchors["GPIO 32 (ADC1)"]
    p_gpio33 = esp.absanchors["GPIO 33 (ADC1)"]
    p_gpio34 = esp.absanchors["GPIO 34 (ADC1)"]

    p_vin = esp.absanchors["VIN (+5V)"]
    p_gpio25 = esp.absanchors["GPIO 25"]
    p_gpio26 = esp.absanchors["GPIO 26"]
    p_gpio27 = esp.absanchors["GPIO 27"]
    p_gpio18 = esp.absanchors["GPIO 18"]
    p_gnd_r = esp.absanchors["GND_R"]

    # Local power symbols on ESP32 power pins
    d += elm.Line().at(p_3v3).left(0.55)
    d += elm.Line().up(0.45)
    d += elm.Vdd(color="#dc2626").label("+3.3V", loc="top", ofst=0.14, fontsize=8.0, color="#b91c1c")

    d += elm.Line().at(p_gnd_l).left(0.55)
    d += elm.Line().down(0.45)
    d += elm.Ground(color="#0f172a")

    d += elm.Line().at(p_vin).right(0.55)
    d += elm.Line().up(0.45)
    d += elm.Vdd(color="#ea580c").label("+5V (VIN)", loc="top", ofst=0.14, fontsize=7.8, color="#c2410c")

    d += elm.Line().at(p_gnd_r).right(0.55)
    d += elm.Line().down(0.45)
    d += elm.Ground(color="#0f172a")

    # ------------------------------------------------------------------
    # TOP-LEFT BOX 1: DS18B20 Temperature Sensor + Power Decoupling (C1)
    # Box: x=[-22.2, -6.4], y=[4.3, 11.4]
    # ------------------------------------------------------------------
    ds_center = (-19.1, 7.6)
    ds = (
        elm.Ic(
            size=(4.4, 3.6),
            pins=[
                elm.IcPin(name="Red (VCC)", side="right", slot="3/3", lblsize=7.4),
                elm.IcPin(name="Yellow (DQ)", side="right", slot="2/3", lblsize=7.4),
                elm.IcPin(name="Black (GND)", side="right", slot="1/3", lblsize=7.4),
            ],
            leadlen=0.55,
            edgepadH=0.45,
            edgepadW=0.35,
            fill="#ffffff",
            color="#0f766e",
            lw=1.5,
            anchor="center",
        )
        .right()
        .at(ds_center)
    )
    d += ds

    # Red (VCC) -> +3.3V
    d += elm.Line().at(ds.absanchors["Red (VCC)"]).right(0.85)
    d += elm.Line().up(0.45)
    d += elm.Vdd(color="#dc2626").label("+3.3V", loc="top", ofst=0.12, fontsize=8.0, color="#b91c1c")

    # Black (GND) -> GND
    d += elm.Line().at(ds.absanchors["Black (GND)"]).right(0.85)
    d += elm.Line().down(0.45)
    d += elm.Ground(color="#0f172a")

    # Yellow (DQ) -> horizontal to ESP32 GPIO 4 (with R1 4.7k pull-up to +3.3V)
    dq_node_x = -12.6
    dq_y = ds.absanchors["Yellow (DQ)"][1]
    dq_node = (dq_node_x, dq_y)
    d += elm.Line().at(ds.absanchors["Yellow (DQ)"]).to(dq_node)
    d += elm.Dot(color="#0f766e").at(dq_node)

    # Route DQ orthogonally to ESP32 GPIO 4
    d += elm.Wire("-|").at(dq_node).to((-5.6, p_gpio4[1]))
    d += elm.Line().to(p_gpio4)

    # R1 4.7kΩ pull-up from DQ node up to +3.3V
    r1_top_y = dq_y + 1.95
    d += elm.Resistor(color="#1e293b").at(dq_node).to((dq_node_x, r1_top_y))
    d += elm.Vdd(color="#dc2626").at((dq_node_x, r1_top_y)).label("+3.3V", loc="top", ofst=0.12, fontsize=8.0, color="#b91c1c")
    ax.text(dq_node_x + 0.42, (dq_y + r1_top_y) / 2, "R1\n4.7kΩ\n(1/4W)",
            ha="left", va="center", fontsize=7.8, color="#0f172a")

    # C1 Power Rail Decoupling Capacitor (0.1µF, 104)
    c1_x = -8.7
    c1_top = (c1_x, 9.65)
    c1_bot = (c1_x, 7.05)
    d += elm.Vdd(color="#dc2626").at(c1_top).label("+3.3V", loc="top", ofst=0.12, fontsize=8.0, color="#b91c1c")
    d += elm.Capacitor(color="#1e293b").at(c1_top).to(c1_bot)
    d += elm.Ground(color="#0f172a").at(c1_bot)
    ax.text(c1_x + 0.48, (c1_top[1] + c1_bot[1]) / 2, "C1\n0.1µF\n(104)",
            ha="left", va="center", fontsize=7.8, color="#0f172a")

    # ------------------------------------------------------------------
    # MID-LEFT BOX 2: ADXL335 (GY-61) 3-Axis Accelerometer
    # Box: x=[-22.2, -6.4], y=[-3.5, 3.6]
    # ------------------------------------------------------------------
    adxl_center = (-15.5, -0.05)
    adxl = (
        elm.Ic(
            size=(4.6, 4.2),
            pins=[
                elm.IcPin(name="VCC", side="left", slot="2/2", lblsize=7.6),
                elm.IcPin(name="GND", side="left", slot="1/2", lblsize=7.6),
                elm.IcPin(name="X_OUT", side="right", slot="3/3", lblsize=7.6),
                elm.IcPin(name="Y_OUT", side="right", slot="2/3", lblsize=7.6),
                elm.IcPin(name="Z_OUT", side="right", slot="1/3", lblsize=7.6),
            ],
            leadlen=0.55,
            edgepadH=0.55,
            edgepadW=0.4,
            fill="#ffffff",
            color="#4338ca",
            lw=1.5,
            anchor="center",
        )
        .right()
        .at(adxl_center)
    )
    d += adxl

    # ADXL335 VCC -> +3.3V
    d += elm.Line().at(adxl.absanchors["VCC"]).left(1.0)
    d += elm.Line().up(0.28)
    d += elm.Vdd(color="#dc2626").label("+3.3V", loc="top", ofst=0.10, fontsize=7.8, color="#b91c1c")

    # ADXL335 GND -> GND
    d += elm.Line().at(adxl.absanchors["GND"]).left(1.0)
    d += elm.Line().down(0.35)
    d += elm.Ground(color="#0f172a")

    # ADXL335 X_OUT, Y_OUT, Z_OUT -> ESP32 GPIO 35, 32, 33 (orthogonal, zero crossings)
    d += elm.Wire("-|").at(adxl.absanchors["X_OUT"]).to((-7.9, p_gpio35[1]))
    d += elm.Line().to(p_gpio35)

    d += elm.Wire("-|").at(adxl.absanchors["Y_OUT"]).to((-7.2, p_gpio32[1]))
    d += elm.Line().to(p_gpio32)

    d += elm.Wire("-|").at(adxl.absanchors["Z_OUT"]).to((-7.9, p_gpio33[1]))
    d += elm.Line().to(p_gpio33)

    # ------------------------------------------------------------------
    # BOTTOM-LEFT BOX 3: SCT-013 (100A/1V) Current Sensor & 1.65V Bias
    # Box: x=[-22.2, -5.8], y=[-12.9, -4.2]
    # ------------------------------------------------------------------
    sct_y = -8.5
    sct = (
        elm.Ic(
            size=(3.2, 2.8),
            pins=[
                elm.IcPin(name="+", side="right", slot="2/2", lblsize=8.2),
                elm.IcPin(name="−", side="right", slot="1/2", lblsize=8.2),
            ],
            leadlen=0.35,
            edgepadH=0.5,
            edgepadW=0.3,
            fill="#ffffff",
            color="#0369a1",
            lw=1.45,
            anchor="center",
        )
        .right()
        .at((-20.0, sct_y))
    )
    d += sct

    jack = (
        elm.Ic(
            size=(3.2, 3.6),
            pins=[
                elm.IcPin(name="CT1", side="left", slot="2/2", lblsize=7.0),
                elm.IcPin(name="CT2", side="left", slot="1/2", lblsize=7.0),
                elm.IcPin(name="Tip", side="right", slot="3/3", lblsize=7.4),
                elm.IcPin(name="Ring", side="right", slot="2/3", lblsize=7.4),
                elm.IcPin(name="Sleeve", side="right", slot="1/3", lblsize=7.2),
            ],
            leadlen=0.35,
            edgepadH=0.45,
            edgepadW=0.3,
            fill="#f1f5f9",
            color="#0369a1",
            lw=1.45,
            anchor="center",
        )
        .right()
        .at((-15.7, sct_y))
    )
    d += jack

    # Connect SCT-013 CT clamp to 3.5mm TRS Jack
    d += elm.Wire("-|").at(sct.absanchors["+"]).to((-17.9, jack.absanchors["CT1"][1]))
    d += elm.Line().to(jack.absanchors["CT1"])
    d += elm.Wire("-|").at(sct.absanchors["−"]).to((-17.9, jack.absanchors["CT2"][1]))
    d += elm.Line().to(jack.absanchors["CT2"])

    # Jack Ring -> NC
    d += elm.Line().at(jack.absanchors["Ring"]).right(0.55)
    d += elm.NoConnect(color="#dc2626")
    ax.text(jack.absanchors["Ring"][0] + 0.55, jack.absanchors["Ring"][1] + 0.25, "NC",
            ha="center", va="bottom", fontsize=7.4, fontweight="bold", color="#b91c1c")

    # Voltage Divider (R2, R3) + Polarized Electrolytic Cap (C2)
    div_x = -11.2
    mid_y = jack.absanchors["Tip"][1]
    mid_node = (div_x, mid_y)
    c2_x = -8.6

    # R2 (+3.3V to MID_1V65)
    r2_top_y = mid_y + 1.55
    d += elm.Vdd(color="#dc2626").at((div_x, r2_top_y)).label("+3.3V", loc="right", ofst=0.18, fontsize=7.6, color="#b91c1c")
    d += elm.Resistor(color="#1e293b").at((div_x, r2_top_y)).to(mid_node)
    ax.text(div_x - 0.36, (r2_top_y + mid_y) / 2, "R2\n10kΩ\n(1/4W)",
            ha="right", va="center", fontsize=7.0, color="#0f172a")

    d += elm.Dot(color="#0369a1").at(mid_node)

    # R3 (MID_1V65 to GND)
    r3_bot_y = mid_y - 2.35
    d += elm.Resistor(color="#1e293b").at(mid_node).to((div_x, r3_bot_y))
    d += elm.Ground(color="#0f172a").at((div_x, r3_bot_y))
    ax.text(div_x - 0.36, (mid_y + r3_bot_y) / 2, "R3\n10kΩ\n(1/4W)",
            ha="right", va="center", fontsize=7.0, color="#0f172a")

    # Jack Tip -> MID_1V65
    d += elm.Line().at(jack.absanchors["Tip"]).to(mid_node)

    # MID_1V65 -> C2 (100µF polarized electrolytic) -> GND
    d += elm.Line().at(mid_node).to((c2_x, mid_y))
    d += elm.Dot(color="#0369a1").at((c2_x, mid_y))
    c2_bot_y = mid_y - 2.35
    d += elm.Capacitor(polar=True, color="#1e293b").at((c2_x, mid_y)).to((c2_x, c2_bot_y))
    d += elm.Ground(color="#0f172a").at((c2_x, c2_bot_y))
    ax.text(c2_x + 0.42, (mid_y + c2_bot_y) / 2, "C2\n100µF\n16V/25V\n(Electr.)",
            ha="left", va="center", fontsize=6.9, color="#0f172a")

    # Jack Sleeve -> C3 (0.1µF ADC1 Noise Filter) -> ESP32 GPIO 34 (ADC1)
    g34_bus_y = -10.55
    c3_x = -6.9
    d += elm.Wire("|-").at(jack.absanchors["Sleeve"]).to((c3_x, g34_bus_y))
    d += elm.Dot(color="#1e293b").at((c3_x, g34_bus_y))

    # Orthogonal route up to ESP32 GPIO 34
    d += elm.Wire("-|").at((c3_x, g34_bus_y)).to((-4.9, p_gpio34[1]))
    d += elm.Line().to(p_gpio34)

    # C3 from GPIO 34 line to GND
    c3_bot_y = g34_bus_y - 1.65
    d += elm.Capacitor(color="#1e293b").at((c3_x, g34_bus_y)).to((c3_x, c3_bot_y))
    d += elm.Ground(color="#0f172a").at((c3_x, c3_bot_y))
    ax.text(c3_x - 0.36, (g34_bus_y + c3_bot_y) / 2, "C3\n0.1µF\n(104)",
            ha="right", va="center", fontsize=6.9, color="#0f172a")

    # ------------------------------------------------------------------
    # TOP-RIGHT BOX 4: Status Indicator LEDs (Green / Amber / Red)
    # Box: x=[6.2, 21.8], y=[2.7, 11.4]
    # ------------------------------------------------------------------
    led_rows = [
        (p_gpio25, 8.6, "LED1 (Green)", "#15803d", "R4  330Ω (1/4W)"),
        (p_gpio26, 6.2, "LED2 (Amber)", "#d97706", "R5  330Ω (1/4W)"),
        (p_gpio27, 3.8, "LED3 (Red)",   "#dc2626", "R6  330Ω (1/4W)"),
    ]
    led_fan_xs = [7.1, 7.8, 8.5]

    for (pin_pt, row_y, led_lbl, led_col, res_lbl), fan_x in zip(led_rows, led_fan_xs):
        d += elm.Line().at(pin_pt).to((fan_x, pin_pt[1]))
        d += elm.Line().to((fan_x, row_y))
        d += elm.Line().to((10.3, row_y))
        d += elm.LED(color=led_col, fill=led_col).right(2.4)
        d += elm.Line().right(1.0)
        d += elm.Resistor(color="#1e293b").right(2.7)
        d += elm.Line().right(0.9)
        d += elm.Line().down(0.45)
        d += elm.Ground(color="#0f172a")

        # Clean explicit labels above/below symbols
        ax.text(11.5, row_y + 0.96, led_lbl, ha="center", va="bottom",
                fontsize=8.0, fontweight="bold", color=led_col)
        ax.text(10.55, row_y - 0.42, "+", ha="center", va="top",
                fontsize=7.6, fontweight="bold", color="#475569")
        ax.text(12.45, row_y - 0.42, "−", ha="center", va="top",
                fontsize=7.6, fontweight="bold", color="#475569")
        ax.text(15.05, row_y + 0.48, res_lbl, ha="center", va="bottom",
                fontsize=7.6, color="#0f172a")

    # ------------------------------------------------------------------
    # MID-RIGHT BOX 5: 5V Active Buzzer Driver (BC547 Low-Side Switch)
    # Box: x=[6.2, 21.8], y=[-4.6, 2.1]
    # ------------------------------------------------------------------
    q1_y = -2.65
    q1_base_x = 13.0

    # ESP32 GPIO 18 -> R7 (1kΩ, 1/4W) -> Q1 Base (B)
    d += elm.Wire("-|").at(p_gpio18).to((7.6, q1_y))
    d += elm.Line().to((8.5, q1_y))
    r7_end = (11.3, q1_y)
    d += elm.Resistor(color="#1e293b").at((8.5, q1_y)).to(r7_end)
    ax.text(9.9, q1_y + 0.48, "R7  1kΩ (1/4W)", ha="center", va="bottom", fontsize=7.8, color="#0f172a")
    d += elm.Line().at(r7_end).to((q1_base_x, q1_y))

    q1 = (
        elm.BjtNpn(circle=True, color="#1e293b", fill="#f8fafc", lw=1.55)
        .right()
        .at((q1_base_x, q1_y))
        .anchor("base")
    )
    d += q1
    ax.text(q1.collector[0] + 1.15, q1.base[1], "Q1\nBC547\n(NPN)",
            ha="left", va="center", fontsize=8.1, fontweight="bold", color="#0f172a")

    # Q1 Emitter (E) -> GND
    d += elm.Line().at(q1.emitter).down(0.55)
    d += elm.Ground(color="#0f172a")

    # Q1 Collector (C) -> 5V Active Buzzer (-)
    buzz_x = q1.collector[0]
    buzz_y = -0.55
    buzzer = (
        elm.Ic(
            size=(3.1, 1.65),
            pins=[
                elm.IcPin(name="+", side="top", slot="1/1", lblsize=8.6),
                elm.IcPin(name="−", side="bottom", slot="1/1", lblsize=8.6),
            ],
            leadlen=0.22,
            fill="#fef3c7",
            color="#b45309",
            lw=1.55,
            anchor="center",
        )
        .right()
        .at((buzz_x, buzz_y))
    )
    d += buzzer

    d += elm.Line().at(q1.collector).to(buzzer.absanchors["−"])

    # Buzzer (+) -> +5V (VIN)
    d += elm.Line().at(buzzer.absanchors["+"]).up(0.28)
    d += elm.Vdd(color="#ea580c").label("+5V (VIN)", loc="right", ofst=0.22, fontsize=8.0, color="#c2410c")

    # ------------------------------------------------------------------
    # BOTTOM-RIGHT BOX 6: ISOLATED VIBRATION TEST RIG
    # Box: x=[6.2, 21.8], y=[-12.9, -5.2]
    # ------------------------------------------------------------------
    rig_x_left = 9.2
    rig_x_right = 16.4
    rig_y_top = -7.65
    rig_y_bot = -10.55

    # 9V Battery (+ top, - bottom)
    d += elm.Battery(color="#9a3412", lw=1.6).at((rig_x_left, rig_y_bot)).to((rig_x_left, rig_y_top))
    ax.text(rig_x_left - 0.65, (rig_y_top + rig_y_bot) / 2, "9V Battery\n+ Snap Clip",
            ha="right", va="center", fontsize=8.0, fontweight="bold", color="#7c2d12")
    ax.text(rig_x_left + 0.30, rig_y_top - 0.25, "+", ha="left", va="top", fontsize=9.0, fontweight="bold", color="#dc2626")
    ax.text(rig_x_left + 0.30, rig_y_bot + 0.25, "−", ha="left", va="bottom", fontsize=9.5, fontweight="bold", color="#1e293b")

    # Top rail: Battery (+) -> Optional Toggle Switch -> DC Motor T1
    d += elm.Line(color="#9a3412").at((rig_x_left, rig_y_top)).right(1.5)
    d += elm.Switch(color="#9a3412").right(2.4)
    ax.text(11.9, rig_y_top + 0.62, "Optional Switch", ha="center", va="bottom",
            fontsize=7.8, fontweight="bold", color="#7c2d12")
    d += elm.Line(color="#9a3412").to((rig_x_right, rig_y_top))
    d += elm.Dot(color="#9a3412").at((rig_x_right, rig_y_top))

    # Bottom rail: Battery (-) -> DC Motor T2
    d += elm.Line(color="#9a3412").at((rig_x_left, rig_y_bot)).to((rig_x_right, rig_y_bot))
    d += elm.Dot(color="#9a3412").at((rig_x_right, rig_y_bot))

    # 5V-9V DC Motor
    d += elm.Motor(color="#9a3412", lw=1.6).at((rig_x_right, rig_y_top)).to((rig_x_right, rig_y_bot))
    ax.text(rig_x_right, rig_y_top + 0.25, "T1", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#7c2d12")
    ax.text(rig_x_right, rig_y_bot - 0.25, "T2", ha="center", va="top", fontsize=7.6, fontweight="bold", color="#7c2d12")
    ax.text(rig_x_right - 0.95, (rig_y_top + rig_y_bot) / 2, "5V–9V\nDC Motor",
            ha="right", va="center", fontsize=8.0, fontweight="bold", color="#7c2d12")

    # C4 Optional EMI Filter Capacitor across Motor T1 & T2
    c4_x = 18.8
    d += elm.Line(color="#9a3412").at((rig_x_right, rig_y_top)).to((c4_x, rig_y_top))
    d += elm.Capacitor(color="#9a3412").at((c4_x, rig_y_top)).to((c4_x, rig_y_bot))
    d += elm.Line(color="#9a3412").at((c4_x, rig_y_bot)).to((rig_x_right, rig_y_bot))
    ax.text(c4_x + 0.45, (rig_y_top + rig_y_bot) / 2, "C4\n0.1µF (104)\nOptional\nEMI Filter",
            ha="left", va="center", fontsize=7.5, color="#7c2d12")

    # ------------------------------------------------------------------
    # Draw schemdraw elements onto matplotlib axes
    # ------------------------------------------------------------------
    d.draw(show=False)

    # ------------------------------------------------------------------
    # Dashed Functional Group Boxes
    # ------------------------------------------------------------------
    add_group_box(
        ax, -22.2, 4.3, -6.4, 11.4,
        "1. DS18B20 Temperature Sensor & Power Decoupling",
        edgecolor="#0f766e", facecolor="#f0fdfa", title_color="#115e59",
    )
    add_group_box(
        ax, -22.2, -3.5, -6.4, 3.6,
        "2. ADXL335 (GY-61) 3-Axis Accelerometer",
        edgecolor="#4338ca", facecolor="#eef2ff", title_color="#312e81",
    )
    add_group_box(
        ax, -22.2, -12.9, -5.8, -4.2,
        "3. SCT-013 (100A/1V) Current Sensor & 1.65V Bias Network",
        edgecolor="#0369a1", facecolor="#f0f9ff", title_color="#0c4a6e",
    )
    add_group_box(
        ax, 6.2, 2.7, 21.8, 11.4,
        "4. Status Indicator LEDs (3× 5mm)",
        edgecolor="#475569", facecolor="#f8fafc", title_color="#0f172a",
    )
    add_group_box(
        ax, 6.2, -4.6, 21.8, 2.1,
        "5. 5V Active Buzzer Driver (BC547 Low-Side Switch)",
        edgecolor="#b45309", facecolor="#fffbeb", title_color="#78350f",
    )
    add_group_box(
        ax, 6.2, -12.9, 21.8, -5.2,
        "6. ISOLATED VIBRATION TEST RIG (NO SHARED GND OR POWER WITH ESP32)",
        edgecolor="#dc2626", facecolor="#fff7ed", title_color="#991b1b",
        linestyle=(0, (6, 3)), linewidth=1.9, title_fontsize=8.5,
    )

    # ------------------------------------------------------------------
    # Clean Internal Component Labels & Engineering Notes
    # ------------------------------------------------------------------
    # ESP32 title & bottom note (never overlaps pin labels)
    ax.text(0, 6.1, "ESP32 DevKit V1 (30-pin)", ha="center", va="bottom",
            fontsize=10.6, fontweight="bold", color="#0f172a")
    ax.text(0, -6.55, "USB 5V Powered  |  GPIO 0 = Onboard BOOT (INPUT_PULLUP)",
            ha="center", va="top", fontsize=7.6, style="italic", color="#1e3a8a",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#eff6ff", edgecolor="#93c5fd", lw=0.9))

    # Box 1 internal labels
    ax.text(-19.8, ds_center[1], "DS18B20\nWaterproof\nTemp Probe",
            ha="center", va="center", fontsize=8.0, fontweight="bold", color="#0f766e")
    ax.text(c1_x, 5.85, "Power Rail\nDecoupling",
            ha="center", va="center", fontsize=7.4, style="italic", color="#475569")

    # Box 2 internal labels
    ax.text(adxl_center[0], adxl_center[1], "ADXL335\n(GY-61)\n3-Axis\nAccel.",
            ha="center", va="center", fontsize=8.2, fontweight="bold", color="#3730a3")
    ax.text(-10.2, adxl.absanchors["Z_OUT"][1] - 0.35, "(Primary Sampled Axis)",
            ha="center", va="top", fontsize=7.3, fontweight="bold", color="#4338ca")

    # Box 3 internal labels
    ax.text(-20.25, sct_y, "SCT-013\n100A/1V\nCT Clamp",
            ha="center", va="center", fontsize=7.5, fontweight="bold", color="#0369a1")
    ax.text(-15.7, sct_y, "3.5mm\nTRS\nJack",
            ha="center", va="center", fontsize=7.4, fontweight="bold", color="#0c4a6e")
    ax.text(-14.0, -5.0, "Internal burden resistor — NO external burden resistor",
            ha="center", va="center", fontsize=7.7, color="#0c4a6e",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="#e0f2fe", edgecolor="#38bdf8", lw=0.85))
    ax.text(div_x, mid_y + 0.25, "MID_1V65\n(~1.65V DC)",
            ha="left", va="bottom", fontsize=7.0, fontweight="bold", color="#0369a1",
            bbox=dict(boxstyle="round,pad=0.14", facecolor="#f0f9ff", edgecolor="#7dd3fc", lw=0.6))
    ax.text(c2_x - 0.42, mid_y - 0.55, "(+)", ha="right", va="center",
            fontsize=7.2, fontweight="bold", color="#dc2626")
    ax.text(c2_x - 0.42, mid_y - 1.85, "(−)", ha="right", va="center",
            fontsize=7.2, fontweight="bold", color="#1e293b")
    ax.text(c3_x, g34_bus_y + 0.28, "ADC1\nFilter", ha="center", va="bottom",
            fontsize=6.8, style="italic", color="#475569")

    # Box 4 note
    ax.text(14.0, 10.35, "Active-High Drive — Diode Arrows Point Toward GND",
            ha="center", va="center", fontsize=7.8, style="italic", color="#475569")

    # Box 5 labels
    ax.text(buzz_x, buzz_y, "5V Active\nBuzzer", ha="center", va="center",
            fontsize=7.9, fontweight="bold", color="#92400e")
    ax.text(q1.base[0] - 0.30, q1.base[1] + 0.22, "B", ha="right", va="bottom",
            fontsize=7.8, fontweight="bold", color="#0f172a")
    ax.text(q1.collector[0] - 0.26, q1.collector[1] + 0.08, "C", ha="right", va="bottom",
            fontsize=7.8, fontweight="bold", color="#0f172a")
    ax.text(q1.emitter[0] - 0.26, q1.emitter[1] - 0.08, "E", ha="right", va="top",
            fontsize=7.8, fontweight="bold", color="#0f172a")

    # Box 6 prominent warning banner
    ax.text(14.0, -12.05, "ELECTRICALLY ISOLATED — DO NOT CONNECT TO ESP32 GND OR POWER",
            ha="center", va="center", fontsize=8.0, fontweight="bold", color="#991b1b",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#fee2e2", edgecolor="#ef4444", lw=1.0))

    # ------------------------------------------------------------------
    # Title Block (Top)
    # ------------------------------------------------------------------
    title_patch = FancyBboxPatch(
        (-22.2, 12.1),
        44.0,
        2.35,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        edgecolor="#0f172a",
        facecolor="#0f172a",
        linewidth=1.5,
        zorder=1,
    )
    ax.add_patch(title_patch)
    ax.text(-0.2, 13.55, "DriftSense Edge Node — Complete Hardware Schematic",
            ha="center", va="center", fontsize=15.2, fontweight="bold", color="white", zorder=2)
    ax.text(-0.2, 12.60, "ESP32 DevKit V1 (30-pin)  |  DS18B20  ·  ADXL335  ·  SCT-013  ·  Status LEDs  ·  5V Active Buzzer  ·  Isolated Vibration Rig",
            ha="center", va="center", fontsize=8.8, color="#cbd5e1", zorder=2)

    # ------------------------------------------------------------------
    # Component Summary / Notes Box (Bottom)
    # ------------------------------------------------------------------
    bom_patch = FancyBboxPatch(
        (-22.2, -16.8),
        44.0,
        3.2,
        boxstyle="round,pad=0.05,rounding_size=0.25",
        edgecolor="#64748b",
        facecolor="#f8fafc",
        linewidth=1.2,
        zorder=-10,
    )
    ax.add_patch(bom_patch)
    ax.text(-21.7, -14.05, "COMPONENT SUMMARY & ENGINEERING NOTES",
            ha="left", va="top", fontsize=8.8, fontweight="bold", color="#0f172a")
    ax.text(21.3, -14.05, "Isolated Rig:  1× 5V–9V DC Motor · 1× 9V Battery + Snap Clip · 1× Switch (opt.)",
            ha="right", va="top", fontsize=7.65, fontweight="bold", color="#991b1b")

    bom_lines = (
        "Modules / Active:  1× ESP32 DevKit V1 (30-pin)  ·  1× DS18B20 Waterproof Probe  ·  1× ADXL335 (GY-61) Module  ·  "
        "1× SCT-013 (100A/1V) CT + 1× 3.5mm 3-Pin Female TRS Jack\n"
        "Indicators / Driver:  3× 5mm LEDs (Green, Amber/Yellow, Red)  ·  1× 5V Active Buzzer  ·  1× BC547 NPN Transistor (Q1)\n"
        "Resistors (all 1/4W):  R1 = 4.7 kΩ (DQ pull-up)  ·  R2, R3 = 10 kΩ (1.65V divider)  ·  R4, R5, R6 = 330 Ω (LED current limit)  ·  R7 = 1 kΩ (Q1 base)\n"
        "Capacitors:  C1 = 0.1 µF (104) ceramic (3.3V decoupling)  ·  C2 = 100 µF 16V/25V electrolytic (bias filter)  ·  C3 = 0.1 µF (104) ceramic (ADC1 filter)  ·  C4 = 0.1 µF (104) optional EMI"
    )
    ax.text(-21.7, -14.62, bom_lines, ha="left", va="top", fontsize=7.6, color="#334155", linespacing=1.45)

    # Tight clean bounds
    ax.set_xlim(-23.0, 22.6)
    ax.set_ylim(-17.4, 15.1)
    ax.set_aspect("equal")
    ax.axis("off")

    plt.tight_layout(pad=0.35)
    fig.savefig(svg_path, format="svg", facecolor="white", bbox_inches="tight", pad_inches=0.25)
    fig.savefig(png_path, format="png", dpi=300, facecolor="white", bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print(f"Saved: {svg_path}")
    print(f"Saved: {png_path}")


if __name__ == "__main__":
    build_schematic()
