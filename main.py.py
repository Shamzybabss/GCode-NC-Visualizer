#!/usr/bin/env python
# coding: utf-8

# In[ ]:


import tkinter as tk
from tkinter import filedialog, ttk
import re
import math
from dataclasses import dataclass

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk


@dataclass
class Move:
    x: float
    y: float
    z: float
    g: str
    line: int
    f: float = 0
    e: float = 0
    retraction: bool = False


class GCodeVisualizer:
    def __init__(self, root):
        self.root = root
        self.root.title("G-code / NC Code Visualizer")
        self.root.geometry("1350x820")
        self.root.configure(bg="#151515")

        self.moves = []
        self.canvas = None
        self.toolbar = None
        self.ax = None

        self.animation_index = 0
        self.animating = False
        self.paused = False

        self.machine_limits = {"x": 220, "y": 220, "z": 250}

        self.metadata = {
            "slicer": "Unknown",
            "machine": "Unknown",
            "layers": 0,
            "time": "Not found",
            "extrusion": False,
            "nozzle": [],
            "bed": []
        }

        self.setup_style()
        self.build_ui()

    def setup_style(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("Root.TFrame", background="#151515")
        style.configure("Header.TFrame", background="#202020")
        style.configure("Card.TFrame", background="#252525")
        style.configure("HeaderTitle.TLabel", background="#202020", foreground="white", font=("Segoe UI", 18, "bold"))
        style.configure("HeaderSub.TLabel", background="#202020", foreground="#aaaaaa", font=("Segoe UI", 9))
        style.configure("CardTitle.TLabel", background="#252525", foreground="white", font=("Segoe UI", 10, "bold"))
        style.configure("CardText.TLabel", background="#252525", foreground="#dddddd", font=("Segoe UI", 9))

        style.configure("TButton", font=("Segoe UI", 9, "bold"), padding=7, background="#333333", foreground="white")
        style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"), padding=7, background="#2563eb", foreground="white")
        style.map("TButton", background=[("active", "#444444")])
        style.map("Accent.TButton", background=[("active", "#1d4ed8")])

        style.configure("TCheckbutton", background="#252525", foreground="#dddddd", font=("Segoe UI", 9))
        style.configure("TNotebook", background="#151515", borderwidth=0)
        style.configure("TNotebook.Tab", background="#333333", foreground="white", padding=[12, 6])
        style.map("TNotebook.Tab", background=[("selected", "#2563eb")])

    def build_ui(self):
        header = ttk.Frame(self.root, style="Header.TFrame")
        header.pack(fill=tk.X)

        title_area = ttk.Frame(header, style="Header.TFrame")
        title_area.pack(side=tk.LEFT, padx=18, pady=12)

        ttk.Label(title_area, text="G-code / NC Code Visualizer", style="HeaderTitle.TLabel").pack(anchor="w")
        ttk.Label(
            title_area,
            text="CNC / 3D printer G-code viewer • plotting • animation • slicer detection",
            style="HeaderSub.TLabel"
        ).pack(anchor="w")

        button_frame = ttk.Frame(header, style="Header.TFrame")
        button_frame.pack(side=tk.RIGHT, padx=15)

        buttons = [
            ("Open", self.open_file, "Accent.TButton"),
            ("Plot", self.plot_toolpath, "TButton"),
            ("Animate", self.start_animation, "TButton"),
            ("Pause", self.pause_animation, "TButton"),
            ("Resume", self.resume_animation, "TButton"),
            ("Stop", self.stop_animation, "TButton"),
            ("Export", self.export_report, "TButton"),
            ("Clear", self.clear_all, "TButton"),
        ]

        for i, (text, command, style_name) in enumerate(buttons):
            ttk.Button(button_frame, text=text, command=command, width=9, style=style_name).grid(row=0, column=i, padx=3)

        main = ttk.Frame(self.root, style="Root.TFrame")
        main.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        left = ttk.Frame(main, style="Card.TFrame")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 10), ipadx=12, ipady=12)
        left.config(width=580)
        left.pack_propagate(False)

        right = ttk.Frame(main, style="Card.TFrame")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0), ipadx=12, ipady=12)

        self.build_left_panel(left)
        self.build_graph_panel(right)

    def build_left_panel(self, parent):
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True)

        dashboard_tab = ttk.Frame(notebook, style="Card.TFrame")
        gcode_tab = ttk.Frame(notebook, style="Card.TFrame")

        notebook.add(dashboard_tab, text="Dashboard")
        notebook.add(gcode_tab, text="G-code Viewer")

        self.build_dashboard(dashboard_tab)
        self.build_gcode_viewer(gcode_tab)

    def build_dashboard(self, parent):
        canvas = tk.Canvas(parent, bg="#252525", highlightthickness=0)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=canvas.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        canvas.configure(yscrollcommand=scrollbar.set)

        content = ttk.Frame(canvas, style="Card.TFrame")
        window = canvas.create_window((0, 0), window=content, anchor="nw")

        content.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(window, width=e.width))

        self.status_label = self.add_card(content, "Status", "No file loaded yet.")

        self.distance_label = ttk.Label(content, text="Distance not calculated.", style="CardText.TLabel")
        self.distance_label.pack(anchor="w", padx=20, pady=2)

        self.coordinate_label = ttk.Label(content, text="X= -, Y= -, Z= -, Mode= -, F= -, E= -", style="CardText.TLabel")
        self.coordinate_label.pack(anchor="w", padx=20, pady=2)

        controls = ttk.Frame(content, style="Card.TFrame")
        controls.pack(fill=tk.X, padx=10, pady=10)

        ttk.Label(controls, text="Controls", style="CardTitle.TLabel").pack(anchor="w")

        self.view_mode = tk.StringVar(value="2D View")
        ttk.OptionMenu(controls, self.view_mode, "2D View", "2D View", "3D View").pack(anchor="w", pady=4)

        self.show_rapid = tk.BooleanVar(value=True)
        self.show_feed = tk.BooleanVar(value=True)
        self.color_by_feedrate = tk.BooleanVar(value=False)

        ttk.Checkbutton(controls, text="Show G00 Rapid", variable=self.show_rapid).pack(anchor="w")
        ttk.Checkbutton(controls, text="Show G01 Feed", variable=self.show_feed).pack(anchor="w")
        ttk.Checkbutton(controls, text="Color by Feedrate", variable=self.color_by_feedrate).pack(anchor="w")

        speed_frame = ttk.Frame(controls, style="Card.TFrame")
        speed_frame.pack(anchor="w", pady=4)

        ttk.Label(speed_frame, text="Speed ms:", style="CardText.TLabel").pack(side=tk.LEFT)

        self.speed_entry = ttk.Entry(speed_frame, width=8)
        self.speed_entry.insert(0, "300")
        self.speed_entry.pack(side=tk.LEFT, padx=6)

        self.progress_label = ttk.Label(controls, text="Progress: 0%", style="CardText.TLabel")
        self.progress_label.pack(anchor="w", pady=(6, 0))

        self.progress_bar = ttk.Scale(controls, from_=0, to=100, orient=tk.HORIZONTAL, length=250)
        self.progress_bar.pack(anchor="w", pady=4)

        ttk.Label(controls, text="Timeline:", style="CardText.TLabel").pack(anchor="w", pady=(8, 0))

        self.timeline_slider = ttk.Scale(
            controls,
            from_=0,
            to=1,
            orient=tk.HORIZONTAL,
            length=250,
            command=self.timeline_changed
        )
        self.timeline_slider.pack(anchor="w", pady=4)

        self.slicer_label = self.add_card(content, "Slicer / Printer Metadata", "Slicer: Unknown")
        self.stats_label = self.add_card(content, "Statistics", "No statistics available.")

    def add_card(self, parent, title, text):
        card = ttk.Frame(parent, style="Card.TFrame")
        card.pack(fill=tk.X, padx=10, pady=10)

        ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor="w")

        label = ttk.Label(card, text=text, style="CardText.TLabel", justify="left")
        label.pack(anchor="w", pady=4)

        return label

    def build_gcode_viewer(self, parent):
        frame = ttk.Frame(parent, style="Card.TFrame")
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        ttk.Label(frame, text="G-code File Content", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 5))

        text_frame = ttk.Frame(frame, style="Card.TFrame")
        text_frame.pack(fill=tk.BOTH, expand=True)

        y_scroll = ttk.Scrollbar(text_frame)
        y_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        x_scroll = ttk.Scrollbar(text_frame, orient=tk.HORIZONTAL)
        x_scroll.pack(side=tk.BOTTOM, fill=tk.X)

        self.text_area = tk.Text(
            text_frame,
            bg="#020617",
            fg="#f8fafc",
            insertbackground="white",
            font=("Consolas", 13, "bold"),
            relief="flat",
            padx=14,
            pady=14,
            wrap="none",
            xscrollcommand=x_scroll.set,
            yscrollcommand=y_scroll.set
        )

        self.text_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        x_scroll.config(command=self.text_area.xview)
        y_scroll.config(command=self.text_area.yview)

        self.text_area.tag_config("rapid", foreground="#60a5fa")
        self.text_area.tag_config("feed", foreground="#4ade80")
        self.text_area.tag_config("zmove", foreground="#f87171")
        self.text_area.tag_config("feedrate", foreground="#f0abfc")
        self.text_area.tag_config("extrusion", foreground="#facc15")
        self.text_area.tag_config("temperature", foreground="#fb923c")
        self.text_area.tag_config("retraction", foreground="#38bdf8")
        self.text_area.tag_config("current_line", background="#92400e", foreground="white")

    def build_graph_panel(self, parent):
        ttk.Label(parent, text="Toolpath Preview", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 8))

        self.toolbar_frame = ttk.Frame(parent, style="Card.TFrame")
        self.toolbar_frame.pack(fill=tk.X)

        self.plot_frame = tk.Frame(parent, bg="#101010")
        self.plot_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

    def open_file(self):
        file_path = filedialog.askopenfilename(
            title="Open G-code File",
            filetypes=[("G-code files", "*.gcode *.nc *.txt"), ("All files", "*.*")]
        )

        if not file_path:
            return

        with open(file_path, "r") as file:
            content = file.read()

        lines = content.splitlines()

        self.parse_metadata(content, lines)
        self.display_gcode(lines)
        self.parse_moves(lines)

        self.status_label.config(text=f"Loaded successfully. Found {len(self.moves)} movement points.")
        self.coordinate_label.config(text="X= -, Y= -, Z= -, Mode= -, F= -, E= -")
        self.progress_label.config(text="Progress: 0%")
        self.progress_bar.set(0)

        self.timeline_slider.config(to=max(1, len(self.moves) - 1))
        self.timeline_slider.set(0)

        self.update_dashboard()

    def parse_moves(self, lines):
        self.moves = []

        x = y = z = f = e = 0

        for line_number, line in enumerate(lines, start=1):
            g_match = re.search(r'G0?([01])', line)
            x_match = re.search(r'X([-+]?\d*\.?\d+)', line)
            y_match = re.search(r'Y([-+]?\d*\.?\d+)', line)
            z_match = re.search(r'Z([-+]?\d*\.?\d+)', line)
            f_match = re.search(r'F([-+]?\d*\.?\d+)', line)
            e_match = re.search(r'E([-+]?\d*\.?\d+)', line)

            g = "G0" + g_match.group(1) if g_match else "G01"

            retraction = False

            if x_match:
                x = float(x_match.group(1))
            if y_match:
                y = float(y_match.group(1))
            if z_match:
                z = float(z_match.group(1))
            if f_match:
                f = float(f_match.group(1))
            if e_match:
                new_e = float(e_match.group(1))
                if new_e < e:
                    retraction = True
                e = new_e

            if x_match or y_match or z_match:
                self.moves.append(Move(x, y, z, g, line_number, f, e, retraction))

    def parse_metadata(self, content, lines):
        text = content.lower()

        slicers = {
            "cura": "Ultimaker Cura",
            "prusaslicer": "PrusaSlicer",
            "prusa slicer": "PrusaSlicer",
            "orcaslicer": "OrcaSlicer",
            "orca slicer": "OrcaSlicer",
            "bambustudio": "Bambu Studio",
            "bambu studio": "Bambu Studio",
            "slic3r": "Slic3r",
            "simplify3d": "Simplify3D",
            "ideamaker": "ideaMaker",
            "kisslicer": "KISSlicer",
            "superslicer": "SuperSlicer",
            "super slicer": "SuperSlicer"
        }

        self.metadata["slicer"] = "Unknown"

        for key, name in slicers.items():
            if key in text:
                self.metadata["slicer"] = name
                break

        upper = content.upper()

        has_extrusion = re.search(r'\bE[-+]?\d*\.?\d+', upper) is not None
        has_temp = any(code in upper for code in ["M104", "M109", "M140", "M190"])
        has_cnc = any(code in upper for code in ["M03", "M05", "M3", "M5", "S1000", "S12000"])

        if has_extrusion or has_temp:
            self.metadata["machine"] = "3D Printer G-code"
        elif has_cnc:
            self.metadata["machine"] = "CNC / Milling G-code"
        else:
            self.metadata["machine"] = "Generic G-code"

        self.metadata["layers"] = sum(
            1 for line in lines
            if ";LAYER:" in line.upper() or ";LAYER_CHANGE" in line.upper()
        )

        self.metadata["extrusion"] = has_extrusion
        self.metadata["nozzle"] = self.extract_temperatures(upper, r'M10[49].*S([-+]?\d*\.?\d+)')
        self.metadata["bed"] = self.extract_temperatures(upper, r'M1[49]0.*S([-+]?\d*\.?\d+)')
        self.metadata["time"] = self.extract_time(content)

    def extract_temperatures(self, text, pattern):
        return [float(match) for match in re.findall(pattern, text)]

    def extract_time(self, content):
        patterns = [
            r';\s*TIME:\s*(.+)',
            r';\s*estimated print.*?:\s*(.+)',
            r';\s*print time.*?:\s*(.+)',
            r';\s*estimated printing time.*?:\s*(.+)'
        ]

        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                return match.group(1).strip()

        return "Not found"

    def display_gcode(self, lines):
        self.text_area.delete("1.0", tk.END)

        previous_e = 0

        for line in lines:
            start = self.text_area.index(tk.END)
            self.text_area.insert(tk.END, line + "\n")
            end = self.text_area.index(tk.END)

            if "G00" in line or "G0 " in line:
                self.text_area.tag_add("rapid", start, end)
            if "G01" in line or "G1 " in line:
                self.text_area.tag_add("feed", start, end)
            if "Z" in line:
                self.text_area.tag_add("zmove", start, end)
            if "F" in line:
                self.text_area.tag_add("feedrate", start, end)
            if "E" in line:
                self.text_area.tag_add("extrusion", start, end)
            if any(code in line for code in ["M104", "M109", "M140", "M190"]):
                self.text_area.tag_add("temperature", start, end)

            e_match = re.search(r'E([-+]?\d*\.?\d+)', line)
            if e_match:
                current_e = float(e_match.group(1))
                if current_e < previous_e:
                    self.text_area.tag_add("retraction", start, end)
                previous_e = current_e

    def clear_plot(self):
        if self.canvas:
            self.canvas.get_tk_widget().destroy()
            self.canvas = None

        if self.toolbar:
            self.toolbar.destroy()
            self.toolbar = None

        self.ax = None

    def setup_plot(self, title):
        self.clear_plot()

        fig = plt.figure(figsize=(6, 5))

        if self.view_mode.get() == "3D View":
            self.ax = fig.add_subplot(111, projection="3d")
            self.ax.set_zlabel("Z Position")
            self.ax.view_init(elev=28, azim=-60)
        else:
            self.ax = fig.add_subplot(111)

        self.ax.set_title(title)
        self.ax.set_xlabel("X Position")
        self.ax.set_ylabel("Y Position")
        self.ax.grid(True)

        return fig

    def get_feedrate_color(self, feedrate):
        f_values = [move.f for move in self.moves if move.f > 0]

        if not f_values or feedrate <= 0:
            return "gray"

        f_min = min(f_values)
        f_max = max(f_values)

        if f_max == f_min:
            return "green"

        ratio = (feedrate - f_min) / (f_max - f_min)

        if ratio < 0.33:
            return "blue"
        elif ratio < 0.66:
            return "green"
        else:
            return "red"

    def draw_segment(self, start, end, label=""):
        if end.g == "G00" and not self.show_rapid.get():
            return

        if end.g == "G01" and not self.show_feed.get():
            return

        if self.color_by_feedrate.get():
            color = self.get_feedrate_color(end.f)
        else:
            color = "red" if end.z < 0 else "orange" if end.z > 0 else "black"

        line_style = "--" if end.g == "G00" else "-"

        if self.view_mode.get() == "3D View":
            self.ax.plot(
                [start.x, end.x],
                [start.y, end.y],
                [start.z, end.z],
                linestyle=line_style,
                linewidth=1.2,
                color=color,
                alpha=0.85,
                label=label
            )

            if end.retraction:
                self.ax.scatter(end.x, end.y, end.z, marker="x", color="cyan", s=40)

        else:
            self.ax.plot(
                [start.x, end.x],
                [start.y, end.y],
                linestyle=line_style,
                marker="o",
                markersize=4,
                linewidth=1.2,
                color=color,
                label=label
            )

            if end.retraction:
                self.ax.scatter(end.x, end.y, marker="x", color="cyan", s=40)

    def finish_plot(self, fig):
        if self.view_mode.get() == "2D View":
            self.ax.axis("equal")

        self.canvas = FigureCanvasTkAgg(fig, master=self.plot_frame)
        self.canvas.draw()

        plt.close(fig)

        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        self.toolbar = NavigationToolbar2Tk(self.canvas, self.toolbar_frame)
        self.toolbar.update()

    def plot_toolpath(self):
        if len(self.moves) < 2:
            self.status_label.config(text="Not enough coordinates to plot.")
            return

        fig = self.setup_plot("G-code Toolpath")

        rapid_added = False
        feed_added = False

        for start, end in zip(self.moves[:-1], self.moves[1:]):
            if end.g == "G00":
                label = "Rapid G00" if not rapid_added else ""
                rapid_added = True
            else:
                label = "Feed G01" if not feed_added else ""
                feed_added = True

            self.draw_segment(start, end, label)

        self.ax.legend()
        self.finish_plot(fig)

    def plot_until_index(self, index):
        if len(self.moves) < 2:
            return

        index = int(float(index))
        index = max(1, min(index, len(self.moves) - 1))

        fig = self.setup_plot(f"Timeline View: Move {index}")

        for i in range(index):
            self.draw_segment(self.moves[i], self.moves[i + 1])

        current = self.moves[index]

        if self.view_mode.get() == "3D View":
            self.ax.plot(current.x, current.y, current.z, marker="o", markersize=10, color="blue")
        else:
            self.ax.plot(current.x, current.y, marker="o", markersize=10, color="blue")

        self.coordinate_label.config(
            text=f"X={current.x:.2f}, Y={current.y:.2f}, Z={current.z:.2f}, Mode={current.g}, Line={current.line}, F={current.f:.2f}, E={current.e:.2f}"
        )

        self.highlight_line(current.line)
        self.finish_plot(fig)

    def timeline_changed(self, value):
        if self.moves and not self.animating:
            self.plot_until_index(value)

    def start_animation(self):
        if len(self.moves) < 2:
            self.status_label.config(text="Not enough points to animate.")
            return

        self.animation_index = 0
        self.animating = True
        self.paused = False

        self.animate_step()

    def animate_step(self):
        if not self.animating or self.paused:
            return

        fig = self.setup_plot("Animated Toolpath")

        for i in range(self.animation_index):
            self.draw_segment(self.moves[i], self.moves[i + 1])

        current = self.moves[self.animation_index]

        if self.view_mode.get() == "3D View":
            self.ax.plot(current.x, current.y, current.z, marker="o", markersize=10, color="blue")
        else:
            self.ax.plot(current.x, current.y, marker="o", markersize=10, color="blue")

        self.coordinate_label.config(
            text=f"X={current.x:.2f}, Y={current.y:.2f}, Z={current.z:.2f}, Mode={current.g}, Line={current.line}, F={current.f:.2f}, E={current.e:.2f}"
        )

        self.highlight_line(current.line)
        self.finish_plot(fig)

        progress = (self.animation_index / (len(self.moves) - 1)) * 100
        self.progress_label.config(text=f"Progress: {progress:.1f}%")
        self.progress_bar.set(progress)
        self.timeline_slider.set(self.animation_index)

        self.animation_index += 1

        if self.animation_index < len(self.moves) - 1:
            delay = int(self.speed_entry.get()) if self.speed_entry.get().isdigit() else 300
            self.root.after(delay, self.animate_step)
        else:
            self.animating = False
            self.progress_label.config(text="Progress: 100%")
            self.progress_bar.set(100)
            self.timeline_slider.set(len(self.moves) - 1)
            self.status_label.config(text="Animation finished.")

    def pause_animation(self):
        self.paused = True
        self.status_label.config(text="Animation paused.")

    def resume_animation(self):
        if self.paused:
            self.paused = False
            self.status_label.config(text="Animation resumed.")
            self.animate_step()

    def stop_animation(self):
        self.animating = False
        self.paused = False
        self.animation_index = 0

        self.progress_label.config(text="Progress: 0%")
        self.progress_bar.set(0)
        self.timeline_slider.set(0)
        self.coordinate_label.config(text="X= -, Y= -, Z= -, Mode= -, F= -, E= -")
        self.text_area.tag_remove("current_line", "1.0", tk.END)

    def highlight_line(self, line):
        self.text_area.tag_remove("current_line", "1.0", tk.END)
        self.text_area.tag_add("current_line", f"{line}.0", f"{line}.end")
        self.text_area.see(f"{line}.0")

    def calculate_distances(self):
        total = 0
        cutting = 0
        rapid = 0
        time_minutes = 0

        for start, end in zip(self.moves[:-1], self.moves[1:]):
            distance = math.sqrt(
                (end.x - start.x) ** 2 +
                (end.y - start.y) ** 2 +
                (end.z - start.z) ** 2
            )

            total += distance

            if end.g == "G00":
                rapid += distance
            else:
                cutting += distance

                if end.f > 0:
                    time_minutes += distance / end.f

        return total, cutting, rapid, time_minutes * 60

    def get_material_usage(self):
        filament_length = 0

        for start, end in zip(self.moves[:-1], self.moves[1:]):
            difference = end.e - start.e
            if difference > 0:
                filament_length += difference

        filament_diameter = 1.75
        density = 1.24

        radius = filament_diameter / 2
        volume_mm3 = math.pi * radius ** 2 * filament_length
        mass_g = volume_mm3 * density / 1000

        return filament_length, mass_g

    def count_out_of_bounds(self):
        count = 0

        for move in self.moves:
            if (
                move.x < 0 or move.x > self.machine_limits["x"] or
                move.y < 0 or move.y > self.machine_limits["y"] or
                move.z < 0 or move.z > self.machine_limits["z"]
            ):
                count += 1

        return count

    def update_dashboard(self):
        if not self.moves:
            return

        x_values = [move.x for move in self.moves]
        y_values = [move.y for move in self.moves]
        z_values = [move.z for move in self.moves]
        f_values = [move.f for move in self.moves if move.f > 0]
        e_values = [move.e for move in self.moves if move.e > 0]

        rapid_count = sum(1 for move in self.moves if move.g == "G00")
        feed_count = sum(1 for move in self.moves if move.g == "G01")
        z_below_zero = sum(1 for z in z_values if z < 0)
        retractions = sum(1 for move in self.moves if move.retraction)
        out_of_bounds = self.count_out_of_bounds()

        total_distance, cutting_distance, rapid_distance, estimated_time = self.calculate_distances()
        filament_length, material_mass = self.get_material_usage()

        nozzle = self.metadata["nozzle"]
        bed = self.metadata["bed"]

        nozzle_text = f"{min(nozzle):.0f} → {max(nozzle):.0f} °C" if nozzle else "Not found"
        bed_text = f"{min(bed):.0f} → {max(bed):.0f} °C" if bed else "Not found"
        feedrate_text = f"{min(f_values):.2f} → {max(f_values):.2f}" if f_values else "Not found"
        extrusion_text = f"{min(e_values):.2f} → {max(e_values):.2f}" if e_values else "Not found"

        self.distance_label.config(
            text=(
                f"Total distance: {total_distance:.2f} | "
                f"Cutting: {cutting_distance:.2f} | "
                f"Rapid: {rapid_distance:.2f} | "
                f"Time: {estimated_time:.1f}s"
            )
        )

        self.slicer_label.config(
            text=(
                f"Slicer: {self.metadata['slicer']}\n"
                f"Type: {self.metadata['machine']}\n"
                f"Layers: {self.metadata['layers']}\n"
                f"Time: {self.metadata['time']}\n"
                f"Extrusion: {self.metadata['extrusion']}\n"
                f"Nozzle: {nozzle_text}\n"
                f"Bed: {bed_text}"
            )
        )

        self.stats_label.config(
            text=(
                f"Points: {len(self.moves)}\n"
                f"G00 rapid: {rapid_count}\n"
                f"G01 feed: {feed_count}\n"
                f"Z < 0 points: {z_below_zero}\n"
                f"Z levels: {len(set(z_values))}\n"
                f"Retractions: {retractions}\n"
                f"Out-of-bounds points: {out_of_bounds}\n"
                f"Feedrate: {feedrate_text}\n"
                f"Extrusion E: {extrusion_text}\n"
                f"Filament used: {filament_length:.2f} mm\n"
                f"Estimated material: {material_mass:.2f} g\n"
                f"X: {min(x_values):.2f} → {max(x_values):.2f}\n"
                f"Y: {min(y_values):.2f} → {max(y_values):.2f}\n"
                f"Z: {min(z_values):.2f} → {max(z_values):.2f}"
            )
        )

    def export_report(self):
        if not self.moves:
            self.status_label.config(text="No data to export.")
            return

        total_distance, cutting_distance, rapid_distance, estimated_time = self.calculate_distances()
        filament_length, material_mass = self.get_material_usage()

        file_path = filedialog.asksaveasfilename(
            title="Save Report",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt")]
        )

        if not file_path:
            return

        report = (
            "G-code Visualizer Report\n"
            "------------------------\n"
            f"Slicer: {self.metadata['slicer']}\n"
            f"Machine type: {self.metadata['machine']}\n"
            f"Layers: {self.metadata['layers']}\n"
            f"Estimated slicer time: {self.metadata['time']}\n"
            f"Movement points: {len(self.moves)}\n"
            f"Total distance: {total_distance:.2f}\n"
            f"Cutting distance: {cutting_distance:.2f}\n"
            f"Rapid distance: {rapid_distance:.2f}\n"
            f"Estimated movement time: {estimated_time:.1f}s\n"
            f"Retractions: {sum(1 for move in self.moves if move.retraction)}\n"
            f"Out-of-bounds points: {self.count_out_of_bounds()}\n"
            f"Filament used: {filament_length:.2f} mm\n"
            f"Estimated material: {material_mass:.2f} g\n"
        )

        with open(file_path, "w") as file:
            file.write(report)

        self.status_label.config(text="Report exported successfully.")

    def clear_all(self):
        self.moves = []
        self.animating = False
        self.paused = False
        self.animation_index = 0

        self.text_area.delete("1.0", tk.END)

        self.status_label.config(text="No file loaded yet.")
        self.distance_label.config(text="Distance not calculated.")
        self.coordinate_label.config(text="X= -, Y= -, Z= -, Mode= -, F= -, E= -")
        self.stats_label.config(text="No statistics available.")
        self.slicer_label.config(text="Slicer: Unknown")
        self.progress_label.config(text="Progress: 0%")
        self.progress_bar.set(0)
        self.timeline_slider.set(0)

        self.clear_plot()


root = tk.Tk()
app = GCodeVisualizer(root)
root.mainloop()

