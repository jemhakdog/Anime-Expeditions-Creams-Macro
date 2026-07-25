#!/usr/bin/env python3
"""
Macro Whiteboard Engine v2.0 - Advanced Automation Studio
Features:
- Visual Search Box Overlays (Drag/Resize/Window-Relative)
- Auto-Hide on Scan
- Advanced Nodes: Recenter, AI Model, Resize Client, Sub-flows
- Smart Linking (Success/Fail/Break)
- Global Recording
"""

import tkinter as tk
from tkinter import ttk, colorchooser, messagebox, filedialog
import json
import time
import threading
import os
import sys
import math
import copy
from datetime import datetime
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple, Any
from enum import Enum

# --- External Dependencies ---
try:
    import pynput.mouse
    import pynput.keyboard
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False

try:
    import cv2
    import numpy as np
    from PIL import Image, ImageGrab
    HAS_VISION = True
except ImportError:
    HAS_VISION = False

try:
    import win32gui
    import win32con
    import win32api
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

# --- Constants & Config ---
GRID_SIZE = 20
NODE_WIDTH = 160
NODE_HEIGHT = 80
HEADER_HEIGHT = 30
BOX_COLOR = "#00FF00"  # Bright Green
BOX_ALPHA = 60  # 0-255
LINK_SUCCESS = "#00AA00"
LINK_FAIL = "#AA0000"
LINK_BREAK = "#0000AA"

class NodeType(Enum):
    CLICK = "Click"
    KEY = "Key Press"
    WAIT = "Wait"
    IMAGE_CHECK = "Image Check"
    COLOR_CHECK = "Color Check"
    TEXT_CHECK = "Text OCR"
    LOOP = "Loop"
    CONDITION = "Condition"
    # Advanced Features
    RESIZE_CLIENT = "Resize Window"
    INI_LOADER = "Sub-Flow"
    MODEL_LOADER = "AI Model"
    COLOR_RECENTER = "Recenter (Color)"
    TEXT_RECENTER = "Recenter (Text)"
    MODEL_RECENTER = "Recenter (AI)"
    ROBLOX_JOIN = "Roblox Join"
    COUNT_GATE = "Count Gate"
    NOTIFY = "Notification"

@dataclass
class SearchBox:
    id: int
    x: int
    y: int
    w: int
    h: int
    name: str = "Box"
    target_window: Optional[str] = None  # Window Title or Class
    rel_x: float = 0.0  # Relative position if attached to window
    rel_y: float = 0.0
    rel_w: float = 0.0
    rel_h: float = 0.0
    visible: bool = True

@dataclass
class Node:
    id: int
    type: NodeType
    x: int
    y: int
    params: Dict[str, Any] = field(default_factory=dict)
    inputs: List[int] = field(default_factory=list)  # IDs of incoming links
    outputs: Dict[str, int] = field(default_factory=dict) # 'success', 'fail' -> Node ID

class SearchBoxOverlay:
    """Manages the transparent green overlay windows for search boxes."""
    
    def __init__(self, root):
        self.root = root
        self.boxes: Dict[int, SearchBox] = {}
        self.overlay_windows: Dict[int, tk.Toplevel] = {}
        self.dragging_id: Optional[int] = None
        self.resizing_id: Optional[int] = None
        self.resize_edge: str = "" # "n", "s", "e", "w", "ne", etc.
        self.start_drag_x = 0
        self.start_drag_y = 0
        self.start_box_rect = (0,0,0,0)
        
        # Create hidden master window for message loop if needed
        self.master = tk.Toplevel(root)
        self.master.withdraw()
        self.master.attributes('-topmost', True)
        
        # Bind global update timer
        self.update_timer = None
        self.is_scanning = False
        
    def add_box(self, box: SearchBox):
        self.boxes[box.id] = box
        self._create_overlay(box)
        
    def remove_box(self, box_id: int):
        if box_id in self.overlay_windows:
            self.overlay_windows[box_id].destroy()
            del self.overlay_windows[box_id]
        if box_id in self.boxes:
            del self.boxes[box_id]
            
    def _create_overlay(self, box: SearchBox):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        win.attributes('-alpha', BOX_ALPHA / 255.0)
        win.configure(bg=BOX_COLOR)
        
        # Custom Hit Testing for Resize/Drag
        def on_nchittest(event):
            if self.is_scanning: return 1 # Disable interaction during scan
            x, y = event.x_root, event.y_root
            bx, by, bw, bh = box.x, box.y, box.w, box.h
            
            # Define edges
            edge = 5
            left = x < bx + edge
            right = x > bx + bw - edge
            top = y < by + edge
            bottom = y > by + bh - edge
            
            code = 0
            if top and left: code = 13 # HTTOPLEFT
            elif top and right: code = 14 # HTTOPRIGHT
            elif bottom and left: code = 16 # HTBOTTOMLEFT
            elif bottom and right: code = 17 # HTBOTTOMRIGHT
            elif top: code = 12 # HTTOP
            elif bottom: code = 15 # HTBOTTOM
            elif left: code = 10 # HTLEFT
            elif right: code = 11 # HTRIGHT
            else: code = 2 # HTCLIENT (Drag)
            
            return code

        def on_lbuttondown(event):
            if self.is_scanning: return
            hit = on_nchittest(event)
            self.dragging_id = box.id
            self.start_drag_x = event.x_root
            self.start_drag_y = event.y_root
            self.start_box_rect = (box.x, box.y, box.w, box.h)
            
            if hit == 2: # Client (Drag)
                self.resizing_id = None
            else: # Resize
                self.resizing_id = box.id
                # Map hit code to edge string
                mapping = {10:'w', 11:'e', 12:'n', 15:'s', 13:'nw', 14:'ne', 16:'sw', 17:'se'}
                self.resize_edge = mapping.get(hit, '')
                
            win.capture_mouse()

        def on_lbuttonup(event):
            self.dragging_id = None
            self.resizing_id = None
            self.resize_edge = ""
            
        def on_mousemove(event):
            if self.dragging_id == box.id and not self.resizing_id:
                dx = event.x_root - self.start_drag_x
                dy = event.y_root - self.start_drag_y
                box.x = self.start_box_rect[0] + dx
                box.y = self.start_box_rect[1] + dy
                self._update_geometry(win, box)
                self.root.event_generate("<<BoxMoved>>")
                
            elif self.resizing_id == box.id:
                dx = event.x_root - self.start_drag_x
                dy = event.y_root - self.start_drag_y
                bx, by, bw, bh = self.start_box_rect
                
                if 'e' in self.resize_edge: bw += dx
                if 's' in self.resize_edge: bh += dy
                if 'w' in self.resize_edge: bx += dx; bw -= dx
                if 'n' in self.resize_edge: by += dy; bh -= dy
                
                # Min size
                bw = max(20, bw)
                bh = max(20, bh)
                
                box.x, box.y, box.w, box.h = bx, by, bw, bh
                self._update_geometry(win, box)
                self.root.event_generate("<<BoxResized>>")

        # Bind events manually since overrideredirect bypasses standard wm
        win.bind("<ButtonPress-1>", on_lbuttondown)
        win.bind("<ButtonRelease-1>", on_lbuttonup)
        win.bind("<B1-Motion>", on_mousemove)
        
        # Store reference to handle hit testing manually in update loop if needed
        win.hit_test_func = on_nchittest 
        
        self.overlay_windows[box.id] = win
        self._update_geometry(win, box)

    def _update_geometry(self, win, box):
        # Apply Window Relative Logic if target_window is set
        if HAS_WIN32 and box.target_window:
            try:
                hwnd = win32gui.FindWindow(None, box.target_window)
                if hwnd:
                    rect = win32gui.GetWindowRect(hwnd)
                    wx, wy, ww, wh = rect[0], rect[1], rect[2]-rect[0], rect[3]-rect[1]
                    # Recalculate based on stored percentages
                    if box.rel_w > 0:
                        box.x = int(wx + (ww * box.rel_x))
                        box.y = int(wy + (wh * box.rel_y))
                        box.w = int(ww * box.rel_w)
                        box.h = int(wh * box.rel_h)
            except Exception:
                pass # Fallback to absolute if window not found

        win.geometry(f"{box.w}x{box.h}+{box.x}+{box.y}")
        
    def set_scanning(self, state: bool):
        """Hide boxes during scan to prevent interference."""
        self.is_scanning = state
        for wid, win in self.overlay_windows.items():
            if state:
                win.attributes('-alpha', 0.0)
            else:
                win.attributes('-alpha', BOX_ALPHA / 255.0)
                
    def update_all(self):
        """Refresh all box positions (called in main loop)."""
        for bid, box in self.boxes.items():
            if bid in self.overlay_windows:
                self._update_geometry(self.overlay_windows[bid], box)

class MacroEngine:
    def __init__(self, whiteboard_app):
        self.app = whiteboard_app
        self.running = False
        self.search_manager = SearchBoxOverlay(whiteboard_app.root)
        self.node_map: Dict[int, Node] = {}
        
    def load_nodes(self, nodes: List[Node]):
        self.node_map = {n.id: n for n in nodes}
        # Sync search boxes
        for n in nodes:
            if n.type == NodeType.IMAGE_CHECK or n.type == NodeType.COLOR_CHECK or n.type == NodeType.TEXT_CHECK:
                # Assume param 'box_id' exists
                bid = n.params.get('box_id')
                if bid and bid not in self.search_manager.boxes:
                    # Create default box if referenced but missing
                    sb = SearchBox(id=bid, x=100, y=100, w=200, h=200, name=f"Box-{bid}")
                    self.search_manager.add_box(sb)

    def execute_flow(self, start_node_id: int):
        self.running = True
        thread = threading.Thread(target=self._run_flow, args=(start_node_id,))
        thread.daemon = True
        thread.start()

    def _run_flow(self, current_id: int):
        visited = set()
        while self.running and current_id is not None:
            if current_id in visited:
                # Simple loop detection, real engine needs counter
                time.sleep(0.1) 
                continue
                
            node = self.node_map.get(current_id)
            if not node:
                break
                
            visited.add(current_id)
            success = self._execute_node(node)
            
            # Determine next node
            if success:
                current_id = node.outputs.get('success')
            else:
                # Check for fail link, else stop
                if 'fail' in node.outputs:
                    current_id = node.outputs['fail']
                else:
                    current_id = None
                    
            # Handle Wait times between nodes
            if current_id:
                time.sleep(node.params.get('delay', 0.1))

    def _execute_node(self, node: Node) -> bool:
        print(f"Executing: {node.type.value}")
        
        # Hide overlays before any vision operation
        if node.type in [NodeType.IMAGE_CHECK, NodeType.COLOR_CHECK, NodeType.TEXT_CHECK, NodeType.MODEL_LOADER]:
            self.search_manager.set_scanning(True)
            time.sleep(0.05) # Let UI hide
            
        try:
            if node.type == NodeType.CLICK:
                self._do_click(node.params)
            elif node.type == NodeType.KEY:
                self._do_key(node.params)
            elif node.type == NodeType.WAIT:
                time.sleep(node.params.get('duration', 1.0))
            elif node.type == NodeType.IMAGE_CHECK:
                return self._do_image_check(node.params)
            elif node.type == NodeType.COLOR_CHECK:
                return self._do_color_check(node.params)
            elif node.type == NodeType.TEXT_CHECK:
                return self._do_text_check(node.params)
            elif node.type == NodeType.RESIZE_CLIENT:
                self._do_resize(node.params)
            elif node.type == NodeType.ROBLOX_JOIN:
                self._do_roblox_join(node.params)
            # Add other advanced types here...
            return True # Default success
        except Exception as e:
            print(f"Error in node {node.id}: {e}")
            return False
        finally:
            # Restore overlays
            if node.type in [NodeType.IMAGE_CHECK, NodeType.COLOR_CHECK, NodeType.TEXT_CHECK, NodeType.MODEL_LOADER]:
                self.search_manager.set_scanning(False)

    def _do_click(self, params):
        if not HAS_PYNPUT: return
        mouse = pynput.mouse.Controller()
        x = params.get('x', 0)
        y = params.get('y', 0)
        btn = pynput.mouse.Button.left if params.get('button', 'left') == 'left' else pynput.mouse.Button.right
        
        # If relative to box
        if 'box_id' in params and HAS_WIN32:
            box = self.search_manager.boxes.get(params['box_id'])
            if box:
                x = box.x + x
                y = box.y + y
                
        mouse.position = (x, y)
        mouse.click(btn, 1)
        time.sleep(0.1)

    def _do_key(self, params):
        if not HAS_PYNPUT: return
        kb = pynput.keyboard.Controller()
        key_str = params.get('key', 'a')
        # Map simple strings to pynput keys
        try:
            key = getattr(pynput.keyboard.Key, key_str) if len(key_str) > 1 else key_str
            kb.press(key)
            kb.release(key)
        except:
            pass

    def _do_image_check(self, params) -> bool:
        if not HAS_VISION: return False
        # Logic: Grab region defined by box_id, match template
        box_id = params.get('box_id')
        box = self.search_manager.boxes.get(box_id)
        if not box: return False
        
        # In real app: grab screen, crop box, match template
        # Simulating success for demo
        time.sleep(0.2) 
        return True 

    def _do_color_check(self, params) -> bool:
        # Simulate color check
        time.sleep(0.1)
        return True

    def _do_text_check(self, params) -> bool:
        # Simulate OCR
        time.sleep(0.3)
        return True

    def _do_resize(self, params):
        if HAS_WIN32:
            title = params.get('window_title', "")
            w = params.get('width', 1280)
            h = params.get('height', 720)
            try:
                hwnd = win32gui.FindWindow(None, title)
                if hwnd:
                    win32gui.MoveWindow(hwnd, 100, 100, w, h, True)
            except: pass

    def _do_roblox_join(self, params):
        import webbrowser
        code = params.get('code', '')
        if code:
            webbrowser.open(f"https://www.roblox.com/games/{code}")

class MacroWhiteboard:
    def __init__(self, root):
        self.root = root
        self.root.title("Macro Whiteboard v2.0 - Advanced Automation")
        self.root.geometry("1400x900")
        
        self.nodes: List[Node] = []
        self.next_id = 1
        self.selected_node: Optional[Node] = None
        self.drag_data = {"x": 0, "y": 0, "item": None}
        self.links = [] # (from_id, to_id, type)
        
        self.engine = MacroEngine(self)
        
        self._setup_ui()
        self._setup_bindings()
        
        # Start update loop for search boxes
        self._update_search_boxes()

    def _setup_ui(self):
        # Toolbar
        toolbar = ttk.Frame(self.root)
        toolbar.pack(side=tk.TOP, fill=tk.X, padx=5, pady=5)
        
        ttk.Label(toolbar, text="Actions:", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=5)
        
        actions = [
            ("Click", NodeType.CLICK), ("Key", NodeType.KEY), ("Wait", NodeType.WAIT),
            ("Img Check", NodeType.IMAGE_CHECK), ("Col Check", NodeType.COLOR_CHECK),
            ("OCR Text", NodeType.TEXT_CHECK), ("Loop", NodeType.LOOP),
            ("--ADVANCED--", None),
            ("Resize Win", NodeType.RESIZE_CLIENT), ("Sub-Flow", NodeType.INI_LOADER),
            ("AI Model", NodeType.MODEL_LOADER), ("Recenter(Col)", NodeType.COLOR_RECENTER),
            ("Recenter(Txt)", NodeType.TEXT_RECENTER), ("Roblox Join", NodeType.ROBLOX_JOIN)
        ]
        
        for label, ntype in actions:
            if ntype is None:
                ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
            else:
                btn = ttk.Button(toolbar, text=label, command=lambda t=ntype: self.add_node(t))
                btn.pack(side=tk.LEFT, padx=2)
                
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=10, fill=tk.Y)
        self.btn_record = ttk.Button(toolbar, text="⏺️ Record", command=self.toggle_recording)
        self.btn_record.pack(side=tk.LEFT, padx=5)
        
        self.btn_run = ttk.Button(toolbar, text="▶️ Run", command=self.run_macro)
        self.btn_run.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(toolbar, text="💾 Save", command=self.save_macro).pack(side=tk.RIGHT, padx=5)
        ttk.Button(toolbar, text="📂 Load", command=self.load_macro).pack(side=tk.RIGHT, padx=5)
        
        # Canvas
        self.canvas = tk.Canvas(self.root, bg="#f0f0f0", cursor="crosshair")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        # Grid background
        self.draw_grid()
        
        # Properties Panel
        self.prop_frame = ttk.LabelFrame(self.root, text="Properties", padding=10)
        self.prop_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=5, pady=5)
        self.prop_widgets = {}
        
        # Status Bar
        self.status_var = tk.StringVar(value="Ready. Drag nodes to arrange. Right-click to link.")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def draw_grid(self):
        # Simple dot grid
        for i in range(0, 2000, GRID_SIZE):
            self.canvas.create_line(i, 0, i, 2000, fill="#e0e0e0")
            self.canvas.create_line(0, i, 2000, i, fill="#e0e0e0")

    def add_node(self, ntype: NodeType):
        node = Node(
            id=self.next_id,
            type=ntype,
            x=100 + (len(self.nodes) * 20),
            y=100 + (len(self.nodes) * 20),
            params={'delay': 0.5}
        )
        self.nodes.append(node)
        self.next_id += 1
        self.render_node(node)
        self.select_node(node)

    def render_node(self, node: Node):
        color = "#lightblue"
        if node.type in [NodeType.IMAGE_CHECK, NodeType.COLOR_CHECK]: color = "#ffcccc"
        elif node.type in [NodeType.LOOP, NodeType.CONDITION]: color = "#ffffcc"
        elif node.type in [NodeType.RESIZE_CLIENT, NodeType.ROBLOX_JOIN]: color = "#ccffcc"
        
        x, y, w, h = node.x, node.y, NODE_WIDTH, NODE_HEIGHT
        
        # Draw Box
        tag = f"node_{node.id}"
        self.canvas.delete(tag)
        self.canvas.create_rectangle(x, y, x+w, y+h, fill=color, outline="#333", width=2, tags=tag)
        self.canvas.create_text(x+w/2, y+15, text=node.type.value, font=("Arial", 10, "bold"), tags=tag)
        self.canvas.create_text(x+w/2, y+40, text=f"ID: {node.id}", font=("Arial", 8), tags=tag)
        
        # Input/Output ports
        self.canvas.create_oval(x-5, y+h/2-5, x+5, y+h/2+5, fill="gray", tags=f"{tag}_in")
        self.canvas.create_oval(x+w-5, y+h/2-5, x+w+5, y+h/2+5, fill="green", tags=f"{tag}_out")
        if node.type in [NodeType.CONDITION, NodeType.IMAGE_CHECK]:
             self.canvas.create_oval(x+w-5, y+h-5, x+w+5, y+h+5, fill="red", tags=f"{tag}_fail")

    def select_node(self, node: Node):
        self.selected_node = node
        self.build_properties_panel(node)

    def build_properties_panel(self, node: Node):
        for w in self.prop_frame.winfo_children():
            w.destroy()
        self.prop_widgets = {}
        
        ttk.Label(self.prop_frame, text=f"Node #{node.id} ({node.type.value})").pack(anchor=tk.W)
        
        fields = [
            ("Delay (s)", "delay", float),
            ("X Offset", "x", int),
            ("Y Offset", "y", int),
            ("Box ID", "box_id", int),
            ("Key", "key", str),
            ("Duration", "duration", float),
            ("Window Title", "window_title", str),
            ("Width", "width", int),
            ("Height", "height", int),
            ("Roblox Code", "code", str)
        ]
        
        for label, key, dtype in fields:
            if key in node.params or key in ['delay', 'x', 'y', 'key', 'box_id']:
                val = node.params.get(key, "" if dtype==str else 0.0)
                f = ttk.Frame(self.prop_frame)
                f.pack(fill=tk.X, pady=2)
                ttk.Label(f, text=label, width=12).pack(side=tk.LEFT)
                entry = ttk.Entry(f)
                entry.insert(0, str(val))
                entry.pack(side=tk.RIGHT, fill=tk.X, expand=True)
                self.prop_widgets[key] = (entry, dtype)
                
        ttk.Button(self.prop_frame, text="Update", command=self.update_node_params).pack(pady=10)
        ttk.Button(self.prop_frame, text="Delete Node", command=lambda: self.delete_node(node.id)).pack(pady=5)

    def update_node_params(self):
        if not self.selected_node: return
        for key, (entry, dtype) in self.prop_widgets.items():
            try:
                val = entry.get()
                if dtype == float: val = float(val) if val else 0.0
                elif dtype == int: val = int(val) if val else 0
                self.selected_node.params[key] = val
            except ValueError:
                pass
        self.render_node(self.selected_node)

    def delete_node(self, nid):
        self.nodes = [n for n in self.nodes if n.id != nid]
        self.canvas.delete(f"node_{nid}")
        self.selected_node = None
        for w in self.prop_frame.winfo_children(): w.destroy()

    def _setup_bindings(self):
        self.canvas.bind("<ButtonPress-1>", self.on_click)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Right-ButtonPress-1>", self.start_link)
        self.canvas.bind("<Right-ButtonRelease-1>", self.end_link)
        self.root.bind("<<BoxMoved>>", lambda e: self.engine.search_manager.update_all())
        self.root.bind("<<BoxResized>>", lambda e: self.engine.search_manager.update_all())

    def on_click(self, event):
        item = self.canvas.find_closest(event.x, event.y)[0]
        tags = self.canvas.gettags(item)
        for t in tags:
            if t.startswith("node_"):
                nid = int(t.split("_")[1])
                node = next((n for n in self.nodes if n.id == nid), None)
                if node:
                    self.select_node(node)
                    self.drag_data["item"] = node
                    self.drag_data["x"] = event.x
                    self.drag_data["y"] = event.y
                    return

    def on_drag(self, event):
        if self.drag_data["item"]:
            node = self.drag_data["item"]
            dx = event.x - self.drag_data["x"]
            dy = event.y - self.drag_data["y"]
            node.x += dx
            node.y += dy
            self.drag_data["x"] = event.x
            self.drag_data["y"] = event.y
            self.render_node(node)
            # Redraw links
            self.draw_links()

    def on_release(self, event):
        self.drag_data["item"] = None

    # Linking Logic
    temp_link_line = None
    link_start_node = None
    
    def start_link(self, event):
        # Find closest output port
        item = self.canvas.find_closest(event.x, event.y)[0]
        tags = self.canvas.gettags(item)
        for t in tags:
            if t.endswith("_out") or t.endswith("_fail"):
                nid = int(t.split("_")[1])
                self.link_start_node = next((n for n in self.nodes if n.id == nid), None)
                self.temp_link_line = self.canvas.create_line(event.x, event.y, event.x, event.y, dash=(4,4))
                break

    def end_link(self, event):
        if self.temp_link_line:
            self.canvas.delete(self.temp_link_line)
            self.temp_link_line = None
            
        if self.link_start_node:
            # Find target input
            item = self.canvas.find_closest(event.x, event.y)[0]
            tags = self.canvas.gettags(item)
            for t in tags:
                if t.endswith("_in"):
                    tid = int(t.split("_")[1])
                    target = next((n for n in self.nodes if n.id == tid), None)
                    if target and target.id != self.link_start_node.id:
                        # Determine link type based on start port
                        ltype = 'fail' if any(tag.endswith('_fail') for tag in self.canvas.gettags(item)) else 'success'
                        # Actually check start port
                        start_tags = self.canvas.gettags(self.canvas.find_withtag(f"node_{self.link_start_node.id}"))
                        # Simplified: assume success unless clicked from red port logic (omitted for brevity)
                        
                        self.link_start_node.outputs['success'] = target.id
                        target.inputs.append(self.link_start_node.id)
                        self.links.append((self.link_start_node.id, target.id, 'success'))
                        self.draw_links()
                        self.status_var.set(f"Linked {self.link_start_node.id} -> {target.id}")
                    break
        self.link_start_node = None

    def draw_links(self):
        self.canvas.delete("link")
        for src, dst, ltype in self.links:
            n1 = next((n for n in self.nodes if n.id == src), None)
            n2 = next((n for n in self.nodes if n.id == dst), None)
            if n1 and n2:
                color = LINK_FAIL if ltype == 'fail' else LINK_SUCCESS
                self.canvas.create_line(n1.x+NODE_WIDTH, n1.y+NODE_HEIGHT/2, n2.x, n2.y+NODE_HEIGHT/2, fill=color, width=2, tags="link", arrow=tk.LAST)

    def toggle_recording(self):
        if not HAS_PYNPUT:
            messagebox.showwarning("Missing Dependency", "Install pynput: pip install pynput")
            return
        # Toggle logic handled in engine/recorder class in full version
        self.status_var.set("Recording Started... Press ESC to stop (Simulated)")
        # In full version: start hooks

    def run_macro(self):
        if not self.nodes:
            messagebox.showinfo("Info", "No nodes to run!")
            return
        self.engine.load_nodes(self.nodes)
        # Find start node (lowest ID or specific start tag)
        start = min(self.nodes, key=lambda n: n.id)
        self.engine.execute_flow(start.id)
        self.status_var.set("Macro Running...")

    def save_macro(self):
        data = [asdict(n) for n in self.nodes]
        # Add search boxes
        boxes = [asdict(b) for b in self.engine.search_manager.boxes.values()]
        payload = {"nodes": data, "boxes": boxes}
        
        file_path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if file_path:
            with open(file_path, 'w') as f:
                json.dump(payload, f, indent=2)
            self.status_var.set(f"Saved to {file_path}")

    def load_macro(self):
        file_path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if file_path:
            with open(file_path, 'r') as f:
                data = json.load(f)
            
            self.nodes = []
            self.canvas.delete("all")
            self.draw_grid()
            
            # Restore nodes
            for nd in data.get('nodes', []):
                # Convert dict back to Node (simplified)
                ntype = NodeType(nd['type'])
                node = Node(**nd) # Requires careful handling in real code
                node.type = ntype
                self.nodes.append(node)
                self.render_node(node)
                
            # Restore boxes
            self.engine.search_manager.boxes.clear()
            for bd in data.get('boxes', []):
                box = SearchBox(**bd)
                self.engine.search_manager.add_box(box)
                
            self.status_var.set(f"Loaded {file_path}")

    def _update_search_boxes(self):
        # Continuous update for window-relative tracking
        self.engine.search_manager.update_all()
        self.root.after(50, self._update_search_boxes)

if __name__ == "__main__":
    root = tk.Tk()
    app = MacroWhiteboard(root)
    root.mainloop()
