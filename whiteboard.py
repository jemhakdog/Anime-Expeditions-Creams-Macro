"""
Generic Macro Whiteboard - A visual tool for creating macros for any game/application.
Provides a canvas-based interface for recording and editing macro sequences with
support for clicks, image searches, delays, keyboard inputs, and more.

Run: python whiteboard.py
"""
import os
import sys
import json
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
from datetime import datetime
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

# Add workspace to path for core imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Attempt to import pynput for global hook recording
HAS_PYNPUT = False
try:
    from pynput import mouse, keyboard
    HAS_PYNPUT = True
except ImportError:
    print("Note: 'pynput' not found. Recorder will run in demo/simulation mode.")
    print("Install it with: pip install pynput")

# Import core input/mouse/keyboard/vision modules (cross-platform)
# These are Windows-specific, so we gracefully handle non-Windows platforms
CORE_AVAILABLE = False
MOUSE_CLASS = None
KEYBOARD_CLASS = None

try:
    if sys.platform == 'win32':
        from core.mouse import Mouse
        from core.keyboard import Keyboard
        from core import vision
        from core import window as wm
        CORE_AVAILABLE = True
        MOUSE_CLASS = Mouse
        KEYBOARD_CLASS = Keyboard
    else:
        print("Note: Core modules are Windows-only. Running in demo mode.")
except Exception as e:
    print(f"Note: Core modules not available ({e}). Running in demo mode.")


class ActionType(Enum):
    """Types of actions supported in the macro whiteboard."""
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    MOVE = "move"
    DRAG = "drag"
    KEY_PRESS = "key_press"
    KEY_COMBO = "key_combo"
    TYPE_TEXT = "type_text"
    WAIT = "wait"
    IMAGE_SEARCH = "image_search"
    IMAGE_SEARCH_CLICK = "image_search_click"
    COLOR_SEARCH = "color_search"
    SCREENSHOT = "screenshot"
    SCROLL = "scroll"
    COMMENT = "comment"
    LOOP_START = "loop_start"
    LOOP_END = "loop_end"
    CONDITIONAL = "conditional"


@dataclass
class MacroAction:
    """Represents a single action in a macro sequence."""
    id: int
    action_type: str
    x: Optional[int] = None
    y: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    key: Optional[str] = None
    text: Optional[str] = None
    duration: float = 0.0
    delay: float = 0.1
    image_path: Optional[str] = None
    threshold: float = 0.9
    color: Optional[str] = None
    tolerance: int = 10
    scroll_amount: int = 0
    loop_count: int = 1
    condition: Optional[str] = None
    comment: str = ""
    enabled: bool = True
    created_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'MacroAction':
        return cls(**data)


class ActionPalette(ttk.Frame):
    """Palette of draggable action types for building macros."""
    
    def __init__(self, parent, on_drag_start):
        super().__init__(parent, style='Palette.TFrame')
        self.on_drag_start = on_drag_start
        self._build_palette()
    
    def _build_palette(self):
        """Build the action palette UI."""
        ttk.Label(self, text="Actions", style='Title.TLabel').pack(pady=(10, 5))
        
        # Categorize actions
        categories = {
            "Mouse": [
                (ActionType.CLICK.value, "🖱️ Click", "#4CAF50"),
                (ActionType.DOUBLE_CLICK.value, "🖱️ Double Click", "#45a049"),
                (ActionType.RIGHT_CLICK.value, "🖱️ Right Click", "#388E3C"),
                (ActionType.MOVE.value, "➡️ Move", "#8BC34A"),
                (ActionType.DRAG.value, "✋ Drag", "#689F38"),
                (ActionType.SCROLL.value, "📜 Scroll", "#558B2F"),
            ],
            "Keyboard": [
                (ActionType.KEY_PRESS.value, "⌨️ Key Press", "#2196F3"),
                (ActionType.KEY_COMBO.value, "⌨️ Key Combo", "#1976D2"),
                (ActionType.TYPE_TEXT.value, "⌨️ Type Text", "#1565C0"),
            ],
            "Vision": [
                (ActionType.IMAGE_SEARCH.value, "🔍 Image Search", "#FF9800"),
                (ActionType.IMAGE_SEARCH_CLICK.value, "🔍+🖱️ Search & Click", "#F57C00"),
                (ActionType.COLOR_SEARCH.value, "🎨 Color Search", "#EF6C00"),
                (ActionType.SCREENSHOT.value, "📸 Screenshot", "#E65100"),
            ],
            "Control": [
                (ActionType.WAIT.value, "⏳ Wait", "#9C27B0"),
                (ActionType.LOOP_START.value, "🔁 Loop Start", "#7B1FA2"),
                (ActionType.LOOP_END.value, "🔁 Loop End", "#6A1B9A"),
                (ActionType.CONDITIONAL.value, "❓ Conditional", "#4A148C"),
            ],
            "Other": [
                (ActionType.COMMENT.value, "💬 Comment", "#607D8B"),
            ]
        }
        
        for category, actions in categories.items():
            cat_frame = ttk.LabelFrame(self, text=category, padding=5)
            cat_frame.pack(fill='x', padx=5, pady=3)
            
            for action_type, label, color in actions:
                btn = tk.Button(
                    cat_frame, 
                    text=label,
                    bg=color,
                    fg='white',
                    font=('Segoe UI', 9),
                    cursor='hand2',
                    relief='flat',
                    padx=8,
                    pady=4
                )
                btn.pack(fill='x', pady=1)
                btn.bind('<Button-1>', lambda e, t=action_type: self.on_drag_start(e, t))


class CanvasWidget(tk.Canvas):
    """Main canvas for arranging macro actions visually."""
    
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.actions: List[Dict] = []
        self.selected_action: Optional[Dict] = None
        self.drag_data = {"item": None, "x": 0, "y": 0}
        self._setup_bindings()
        self._draw_grid()
    
    def _setup_bindings(self):
        """Setup canvas event bindings."""
        self.bind('<Button-1>', self._on_click)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Delete>', self._on_delete)
        self.bind('<Double-Button-1>', self._on_double_click)
    
    def _draw_grid(self):
        """Draw a subtle grid background."""
        self.grid_visible = True
        self._refresh_grid()
    
    def _refresh_grid(self):
        """Refresh the grid pattern."""
        if not self.grid_visible:
            return
        
        self.delete('grid')
        grid_spacing = 20
        
        for x in range(0, self.winfo_width(), grid_spacing):
            self.create_line(x, 0, x, self.winfo_height(), 
                           fill='#e0e0e0', tags='grid', dash=(2, 4))
        
        for y in range(0, self.winfo_height(), grid_spacing):
            self.create_line(0, y, self.winfo_width(), y, 
                           fill='#e0e0e0', tags='grid', dash=(2, 4))
    
    def add_action_block(self, action_type: str, x: int, y: int):
        """Add an action block to the canvas."""
        action_id = len(self.actions) + 1
        
        # Create visual representation
        width, height = 120, 60
        rect = self.create_rectangle(
            x, y, x + width, y + height,
            fill=self._get_action_color(action_type),
            outline='#333',
            width=2,
            tags=f'action_{action_id}'
        )
        
        label = self.create_text(
            x + width // 2, y + height // 2,
            text=self._get_action_label(action_type),
            fill='white',
            font=('Segoe UI', 9, 'bold'),
            tags=f'label_{action_id}'
        )
        
        action_data = {
            'id': action_id,
            'type': action_type,
            'x': x,
            'y': y,
            'width': width,
            'height': height,
            'rect_id': rect,
            'label_id': label,
            'config': {}
        }
        
        self.actions.append(action_data)
        self.select_action(action_data)
        return action_data
    
    def _get_action_color(self, action_type: str) -> str:
        """Get color for action type."""
        colors = {
            'click': '#4CAF50',
            'double_click': '#45a049',
            'right_click': '#388E3C',
            'move': '#8BC34A',
            'drag': '#689F38',
            'scroll': '#558B2F',
            'key_press': '#2196F3',
            'key_combo': '#1976D2',
            'type_text': '#1565C0',
            'image_search': '#FF9800',
            'image_search_click': '#F57C00',
            'color_search': '#EF6C00',
            'screenshot': '#E65100',
            'wait': '#9C27B0',
            'loop_start': '#7B1FA2',
            'loop_end': '#6A1B9A',
            'conditional': '#4A148C',
            'comment': '#607D8B',
        }
        return colors.get(action_type, '#757575')
    
    def _get_action_label(self, action_type: str) -> str:
        """Get display label for action type."""
        labels = {
            'click': 'Click',
            'double_click': 'Dbl Click',
            'right_click': 'Right Click',
            'move': 'Move',
            'drag': 'Drag',
            'scroll': 'Scroll',
            'key_press': 'Key',
            'key_combo': 'Combo',
            'type_text': 'Type',
            'image_search': 'Find Image',
            'image_search_click': 'Find+Click',
            'color_search': 'Find Color',
            'screenshot': 'Screenshot',
            'wait': 'Wait',
            'loop_start': 'Loop',
            'loop_end': 'End Loop',
            'conditional': 'If',
            'comment': 'Note',
        }
        return labels.get(action_type, action_type)
    
    def select_action(self, action_data: Dict):
        """Select an action on the canvas."""
        if self.selected_action:
            self.itemconfig(self.selected_action['rect_id'], outline='#333', width=2)
        
        self.selected_action = action_data
        if action_data:
            self.itemconfig(action_data['rect_id'], outline='#FFD700', width=3)
    
    def _on_click(self, event):
        """Handle canvas click."""
        clicked_item = self.find_withtag(tk.CURRENT)
        
        # Find if we clicked on an action
        for action in self.actions:
            if action['rect_id'] in clicked_item or action['label_id'] in clicked_item:
                self.select_action(action)
                self.drag_data["item"] = action
                self.drag_data["x"] = event.x
                self.drag_data["y"] = event.y
                break
        else:
            self.select_action(None)
    
    def _on_drag(self, event):
        """Handle dragging actions."""
        if self.drag_data["item"]:
            dx = event.x - self.drag_data["x"]
            dy = event.y - self.drag_data["y"]
            
            action = self.drag_data["item"]
            self.move(action['rect_id'], dx, dy)
            self.move(action['label_id'], dx, dy)
            
            action['x'] += dx
            action['y'] += dy
            
            self.drag_data["x"] = event.x
            self.drag_data["y"] = event.y
    
    def _on_release(self, event):
        """Handle release after drag."""
        self.drag_data["item"] = None
    
    def _on_delete(self, event):
        """Delete selected action."""
        if self.selected_action:
            self.delete(self.selected_action['rect_id'])
            self.delete(self.selected_action['label_id'])
            self.actions.remove(self.selected_action)
            self.selected_action = None
    
    def _on_double_click(self, event):
        """Handle double-click to edit action."""
        if self.selected_action:
            self.event_generate('<<EditAction>>')
    
    def get_sequence(self) -> List[Dict]:
        """Get actions sorted by position (top-to-bottom, left-to-right)."""
        sorted_actions = sorted(self.actions, key=lambda a: (a['y'], a['x']))
        return sorted_actions
    
    def clear_canvas(self):
        """Clear all actions from canvas."""
        for action in self.actions:
            self.delete(action['rect_id'])
            self.delete(action['label_id'])
        self.actions.clear()
        self.selected_action = None


class PropertiesPanel(ttk.Frame):
    """Panel for editing action properties."""
    
    def __init__(self, parent, on_change):
        super().__init__(parent)
        self.on_change = on_change
        self.current_action = None
        self.widgets = {}
        self._build_ui()
    
    def _build_ui(self):
        """Build properties UI."""
        ttk.Label(self, text="Properties", style='Title.TLabel').pack(pady=10)
        
        # Create form fields
        form_frame = ttk.Frame(self)
        form_frame.pack(fill='both', expand=True, padx=10, pady=5)
        
        # Common properties
        properties = [
            ('x', 'X Position', 'int'),
            ('y', 'Y Position', 'int'),
            ('delay', 'Delay (s)', 'float'),
            ('duration', 'Duration (s)', 'float'),
            ('key', 'Key', 'string'),
            ('text', 'Text', 'string'),
            ('image_path', 'Image Path', 'file'),
            ('threshold', 'Threshold', 'float'),
            ('color', 'Color', 'color'),
            ('tolerance', 'Tolerance', 'int'),
            ('scroll_amount', 'Scroll Amount', 'int'),
            ('loop_count', 'Loop Count', 'int'),
            ('condition', 'Condition', 'string'),
            ('comment', 'Comment', 'string'),
        ]
        
        for prop_name, label, prop_type in properties:
            lbl = ttk.Label(form_frame, text=label)
            lbl.pack(anchor='w', pady=(5, 0))
            
            if prop_type == 'file':
                frame = ttk.Frame(form_frame)
                frame.pack(fill='x', pady=(0, 5))
                
                entry = ttk.Entry(frame)
                entry.pack(side='left', fill='x', expand=True)
                
                browse_btn = ttk.Button(frame, text="...", width=3, 
                                       command=lambda p=prop_name: self._browse_file(p))
                browse_btn.pack(side='right', padx=(5, 0))
                
                self.widgets[prop_name] = entry
            elif prop_type == 'color':
                frame = ttk.Frame(form_frame)
                frame.pack(fill='x', pady=(0, 5))
                
                entry = ttk.Entry(frame)
                entry.pack(side='left', fill='x', expand=True)
                
                pick_btn = ttk.Button(frame, text="🎨", width=3,
                                     command=lambda p=prop_name: self._pick_color(p))
                pick_btn.pack(side='right', padx=(5, 0))
                
                self.widgets[prop_name] = entry
            else:
                entry = ttk.Entry(form_frame)
                entry.pack(fill='x', pady=(0, 5))
                self.widgets[prop_name] = entry
            
            # Bind change event
            if prop_name in self.widgets:
                self.widgets[prop_name].bind('<KeyRelease>', 
                                            lambda e, p=prop_name: self._on_property_change(p))
        
        # Save button
        save_btn = ttk.Button(self, text="Apply Changes", command=self._apply_changes)
        save_btn.pack(pady=10)
    
    def set_action(self, action_data: Dict):
        """Load action data into properties panel."""
        self.current_action = action_data
        
        # Clear all fields
        for widget in self.widgets.values():
            if isinstance(widget, ttk.Entry):
                widget.delete(0, 'end')
        
        # Populate with action config
        config = action_data.get('config', {})
        for prop_name, widget in self.widgets.items():
            if prop_name in config:
                widget.insert(0, str(config[prop_name]))
            elif prop_name in ['x', 'y']:
                widget.insert(0, str(action_data.get(prop_name, 0)))
    
    def _browse_file(self, prop_name: str):
        """Open file browser."""
        filepath = filedialog.askopenfilename(
            title="Select Image",
            filetypes=[("PNG files", "*.png"), ("JPG files", "*.jpg"), ("All files", "*.*")]
        )
        if filepath:
            self.widgets[prop_name].delete(0, 'end')
            self.widgets[prop_name].insert(0, filepath)
    
    def _pick_color(self, prop_name: str):
        """Open color picker."""
        color = colorchooser.askcolor(title="Select Color")[1]
        if color:
            self.widgets[prop_name].delete(0, 'end')
            self.widgets[prop_name].insert(0, color)
    
    def _on_property_change(self, prop_name: str):
        """Handle property change."""
        pass  # Real-time validation could go here
    
    def _apply_changes(self):
        """Apply changes to current action."""
        if not self.current_action:
            return
        
        config = {}
        for prop_name, widget in self.widgets.items():
            value = widget.get().strip()
            if value:
                # Convert to appropriate type
                if prop_name in ['x', 'y', 'tolerance', 'scroll_amount', 'loop_count']:
                    try:
                        config[prop_name] = int(value)
                    except ValueError:
                        pass
                elif prop_name in ['delay', 'duration', 'threshold']:
                    try:
                        config[prop_name] = float(value)
                    except ValueError:
                        pass
                else:
                    config[prop_name] = value
        
        self.current_action['config'] = config
        self.on_change(self.current_action)


class MacroWhiteboard:
    """Main application class for the Macro Whiteboard."""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Macro Whiteboard - Universal Macro Creator")
        self.root.geometry("1400x900")
        self.root.minsize(1000, 700)
        
        # Initialize core modules if available
        self.mouse = MOUSE_CLASS() if CORE_AVAILABLE else None
        self.keyboard = KEYBOARD_CLASS() if CORE_AVAILABLE else None
        
        # Recorder state
        self.is_recording = False
        self.recording_thread = None
        self.mouse_listener = None
        self.keyboard_listener = None
        self.recorded_actions = []
        self.last_recorded_pos = None
        self.record_start_time = 0
        
        self.current_macro_file = None
        
        self._setup_styles()
        self._build_ui()
        self._setup_menu()
    
    def _setup_styles(self):
        """Configure ttk styles."""
        style = ttk.Style()
        
        # Configure colors
        style.configure('Title.TLabel', font=('Segoe UI', 14, 'bold'))
        style.configure('Toolbar.TButton', padding=5)
        style.configure('Palette.TFrame', background='#f5f5f5')
    
    def _build_ui(self):
        """Build the main UI."""
        # Main container
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill='both', expand=True)
        
        # Left panel - Action palette
        left_panel = ttk.Frame(main_frame, width=200)
        left_panel.pack(side='left', fill='y', padx=5, pady=5)
        left_panel.pack_propagate(False)
        
        self.palette = ActionPalette(left_panel, self._on_palette_drag)
        self.palette.pack(fill='both', expand=True)
        
        # Center - Canvas
        center_frame = ttk.Frame(main_frame)
        center_frame.pack(side='left', fill='both', expand=True, padx=5, pady=5)
        
        # Toolbar
        toolbar = ttk.Frame(center_frame)
        toolbar.pack(fill='x', pady=(0, 5))
        
        ttk.Button(toolbar, text="▶️ Run", command=self._run_macro).pack(side='left', padx=2)
        ttk.Button(toolbar, text="⏹️ Stop", command=self._stop_macro).pack(side='left', padx=2)
        ttk.Button(toolbar, text="⏺️ Record", command=self._toggle_recording).pack(side='left', padx=2)
        
        ttk.Separator(toolbar, orient='vertical').pack(side='left', padx=10, fill='y')
        
        ttk.Button(toolbar, text="📁 New", command=self._new_macro).pack(side='left', padx=2)
        ttk.Button(toolbar, text="📂 Open", command=self._open_macro).pack(side='left', padx=2)
        ttk.Button(toolbar, text="💾 Save", command=self._save_macro).pack(side='left', padx=2)
        ttk.Button(toolbar, text="💾 Save As", command=self._save_macro_as).pack(side='left', padx=2)
        
        ttk.Separator(toolbar, orient='vertical').pack(side='left', padx=10, fill='y')
        
        ttk.Button(toolbar, text="🗑️ Clear", command=self._clear_canvas).pack(side='left', padx=2)
        ttk.Button(toolbar, text="📋 Export", command=self._export_macro).pack(side='left', padx=2)
        
        # Canvas
        self.canvas = CanvasWidget(center_frame, bg='white', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<<EditAction>>', self._on_edit_action)
        
        # Right panel - Properties
        right_panel = ttk.Frame(main_frame, width=250)
        right_panel.pack(side='right', fill='y', padx=5, pady=5)
        right_panel.pack_propagate(False)
        
        self.properties = PropertiesPanel(right_panel, self._on_action_changed)
        self.properties.pack(fill='both', expand=True)
        
        # Bottom - Sequence view
        bottom_frame = ttk.LabelFrame(main_frame, text="Action Sequence", padding=5)
        bottom_frame.pack(fill='x', padx=5, pady=5)
        
        self.sequence_text = tk.Text(bottom_frame, height=8, wrap='word', font=('Consolas', 9))
        self.sequence_text.pack(fill='both', expand=True)
        
        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief='sunken')
        status_bar.pack(fill='x', side='bottom')
    
    def _setup_menu(self):
        """Setup menu bar."""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        # File menu
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="New", command=self._new_macro, accelerator="Ctrl+N")
        file_menu.add_command(label="Open...", command=self._open_macro, accelerator="Ctrl+O")
        file_menu.add_command(label="Save", command=self._save_macro, accelerator="Ctrl+S")
        file_menu.add_command(label="Save As...", command=self._save_macro_as, accelerator="Ctrl+Shift+S")
        file_menu.add_separator()
        file_menu.add_command(label="Export as Python", command=self._export_python)
        file_menu.add_command(label="Export as JSON", command=self._export_json)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._exit_app)
        
        # Edit menu
        edit_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Edit", menu=edit_menu)
        edit_menu.add_command(label="Delete Selected", command=self._delete_selected, accelerator="Del")
        edit_menu.add_command(label="Clear All", command=self._clear_canvas)
        
        # Run menu
        run_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Run", menu=run_menu)
        run_menu.add_command(label="Run Macro", command=self._run_macro, accelerator="F5")
        run_menu.add_command(label="Stop", command=self._stop_macro, accelerator="Esc")
        run_menu.add_separator()
        run_menu.add_command(label="Record Actions", command=self._toggle_recording)
        
        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="About", command=self._show_about)
        help_menu.add_command(label="Documentation", command=self._show_docs)
        
        # Keyboard shortcuts
        self.root.bind('<Control-n>', lambda e: self._new_macro())
        self.root.bind('<Control-o>', lambda e: self._open_macro())
        self.root.bind('<Control-s>', lambda e: self._save_macro())
        self.root.bind('<Control-Shift-S>', lambda e: self._save_macro_as())
        self.root.bind('<F5>', lambda e: self._run_macro())
        self.root.bind('<Escape>', lambda e: self._stop_macro())
    
    def _on_palette_drag(self, event, action_type: str):
        """Handle drag from palette."""
        # Get canvas coordinates
        canvas_x = event.x_root - self.canvas.winfo_rootx()
        canvas_y = event.y_root - self.canvas.winfo_rooty()
        
        self.canvas.add_action_block(action_type, canvas_x - 60, canvas_y - 30)
        self._update_sequence_view()
        self.status_var.set(f"Added {action_type} action")
    
    def _on_edit_action(self, event=None):
        """Handle edit action event."""
        if self.canvas.selected_action:
            self.properties.set_action(self.canvas.selected_action)
    
    def _on_action_changed(self, action_data: Dict):
        """Handle action property changes."""
        self._update_sequence_view()
        self.status_var.set("Action updated")
    
    def _update_sequence_view(self):
        """Update the sequence text view."""
        self.sequence_text.delete('1.0', 'end')
        
        sequence = self.canvas.get_sequence()
        for i, action in enumerate(sequence, 1):
            action_type = action['type']
            config = action.get('config', {})
            
            line = f"{i}. {action_type}"
            
            # Add relevant details
            if 'x' in config and 'y' in config:
                line += f" @ ({config['x']}, {config['y']})"
            if 'delay' in config:
                line += f" [+{config['delay']}s]"
            if 'key' in config:
                line += f" [{config['key']}]"
            if 'text' in config:
                line += f" \"{config['text']}\""
            if 'image_path' in config:
                line += f" 📷 {os.path.basename(config['image_path'])}"
            
            self.sequence_text.insert('end', line + '\n')
    
    def _run_macro(self):
        """Run the macro sequence."""
        if not CORE_AVAILABLE:
            messagebox.showwarning("Demo Mode", 
                                  "Core modules not available. Running in demo mode.")
            self._demo_run()
            return
        
        sequence = self.canvas.get_sequence()
        if not sequence:
            messagebox.showinfo("Info", "No actions to run!")
            return
        
        self.status_var.set("Running macro...")
        self.run_thread = threading.Thread(target=self._execute_macro, args=(sequence,))
        self.run_thread.daemon = True
        self.run_thread.start()
    
    def _execute_macro(self, sequence: List[Dict]):
        """Execute macro sequence in background thread."""
        try:
            for action in sequence:
                if not getattr(self, '_stop_flag', False):
                    self._execute_action(action)
                else:
                    break
            
            self.root.after(0, lambda: self.status_var.set("Macro completed"))
        except Exception as e:
            self.root.after(0, lambda: self.status_var.set(f"Error: {str(e)}"))
    
    def _execute_action(self, action: Dict):
        """Execute a single action."""
        action_type = action['type']
        config = action.get('config', {})
        
        try:
            if action_type == 'click':
                x = config.get('x', action['x'] + 60)
                y = config.get('y', action['y'] + 30)
                self.mouse.click(x, y)
            
            elif action_type == 'double_click':
                x = config.get('x', action['x'] + 60)
                y = config.get('y', action['y'] + 30)
                self.mouse.double_click(x, y)
            
            elif action_type == 'right_click':
                x = config.get('x', action['x'] + 60)
                y = config.get('y', action['y'] + 30)
                self.mouse.click(x, y, button='right')
            
            elif action_type == 'move':
                x = config.get('x', action['x'] + 60)
                y = config.get('y', action['y'] + 30)
                self.mouse.move_to(x, y)
            
            elif action_type == 'key_press':
                key = config.get('key', '')
                if key:
                    self.keyboard.tap(ord(key.upper()))
            
            elif action_type == 'wait':
                delay = config.get('delay', 1.0)
                time.sleep(delay)
            
            elif action_type == 'image_search':
                image_path = config.get('image_path', '')
                if image_path and os.path.exists(image_path):
                    threshold = config.get('threshold', 0.9)
                    # Would use vision.find_in_gray here
                    
            elif action_type == 'type_text':
                text = config.get('text', '')
                if text:
                    self.keyboard.type_text(text)
            
            # Add delay between actions
            action_delay = config.get('delay', 0.1)
            time.sleep(action_delay)
            
        except Exception as e:
            print(f"Error executing {action_type}: {e}")
    
    def _demo_run(self):
        """Demo run showing what would execute."""
        sequence = self.canvas.get_sequence()
        demo_text = "Would execute:\n\n"
        
        for i, action in enumerate(sequence, 1):
            demo_text += f"{i}. {action['type']}\n"
        
        messagebox.showinfo("Demo Run", demo_text)
    
    def _stop_macro(self):
        """Stop running macro."""
        self._stop_flag = True
        self.status_var.set("Stopping macro...")
    
    def _toggle_recording(self):
        """Toggle recording mode."""
        if not self.is_recording:
            self.is_recording = True
            self.recorded_actions = []
            self.record_start_time = time.time()
            self.status_var.set("🔴 RECORDING: Click/Type anywhere (Esc to stop)")
            self._start_recording()
        else:
            self.is_recording = False
            self._stop_recording()
            self.status_var.set("Recording stopped - Actions added to canvas")
    
    def _start_recording(self):
        """Start recording mouse/keyboard actions using pynput hooks."""
        if HAS_PYNPUT:
            # Start mouse listener
            self.mouse_listener = mouse.Listener(
                on_click=self._on_mouse_click,
                on_move=self._on_mouse_move
            )
            self.mouse_listener.start()
            
            # Start keyboard listener
            self.keyboard_listener = keyboard.Listener(
                on_press=self._on_key_press
            )
            self.keyboard_listener.start()
            
            self.status_var.set("🔴 Recording active - Press ESC to stop")
        else:
            # Demo mode without pynput
            self._demo_recording_info()
    
    def _stop_recording(self):
        """Stop recording and add actions to canvas."""
        # Stop listeners
        if self.mouse_listener:
            self.mouse_listener.stop()
            self.mouse_listener = None
        
        if self.keyboard_listener:
            self.keyboard_listener.stop()
            self.keyboard_listener = None
        
        # Add all recorded actions to canvas
        self._add_recorded_actions_to_canvas()
        
        self.is_recording = False
    
    def _on_mouse_click(self, x, y, button, pressed):
        """Handle mouse click events during recording."""
        if not self.is_recording or not pressed:
            return
        
        action_type = 'click'
        if button == mouse.Button.right:
            action_type = 'right_click'
        elif button == mouse.Button.middle:
            action_type = 'middle_click'
        
        # Calculate relative time from start
        rel_time = time.time() - self.record_start_time
        
        # Record the action
        self.recorded_actions.append({
            'type': action_type,
            'x': x,
            'y': y,
            'time': rel_time,
            'button': str(button)
        })
        
        # Visual feedback
        self.root.after(0, lambda: self.status_var.set(
            f"🔴 Recorded {action_type} @ ({x}, {y})"
        ))
    
    def _on_mouse_move(self, x, y):
        """Handle mouse move events during recording."""
        if not self.is_recording:
            return
        
        # Only record significant movements (every 50 pixels or so)
        if self.last_recorded_pos:
            dx = abs(x - self.last_recorded_pos[0])
            dy = abs(y - self.last_recorded_pos[1])
            if dx < 50 and dy < 50:
                return
        
        self.last_recorded_pos = (x, y)
        rel_time = time.time() - self.record_start_time
        
        self.recorded_actions.append({
            'type': 'move',
            'x': x,
            'y': y,
            'time': rel_time
        })
    
    def _on_key_press(self, key):
        """Handle key press events during recording."""
        if not self.is_recording:
            return
        
        # Check for escape to stop recording
        if key == keyboard.Key.esc:
            self.root.after(0, self._toggle_recording)
            return False  # Stop listener
        
        rel_time = time.time() - self.record_start_time
        
        # Get key name
        try:
            if hasattr(key, 'char') and key.char:
                key_name = key.char
                action_type = 'key_press'
            else:
                key_name = str(key).replace('Key.', '')
                action_type = 'key_press'
        except:
            key_name = str(key)
            action_type = 'key_press'
        
        self.recorded_actions.append({
            'type': action_type,
            'key': key_name,
            'time': rel_time
        })
        
        # Visual feedback
        self.root.after(0, lambda: self.status_var.set(
            f"🔴 Recorded key: {key_name}"
        ))
    
    def _add_recorded_actions_to_canvas(self):
        """Add all recorded actions to the canvas as nodes."""
        if not self.recorded_actions:
            messagebox.showinfo("Info", "No actions recorded.")
            return
        
        # Sort by time
        self.recorded_actions.sort(key=lambda a: a.get('time', 0))
        
        # Add to canvas with appropriate spacing
        start_x = 50
        start_y = 50
        spacing_x = 140
        spacing_y = 80
        max_per_row = 6
        
        for i, action in enumerate(self.recorded_actions):
            row = i // max_per_row
            col = i % max_per_row
            
            x = start_x + (col * spacing_x)
            y = start_y + (row * spacing_y)
            
            # Add action block
            action_block = self.canvas.add_action_block(action['type'], x, y)
            
            # Configure with recorded data
            config = {}
            if 'x' in action:
                config['x'] = action['x']
            if 'y' in action:
                config['y'] = action['y']
            if 'key' in action:
                config['key'] = action['key']
            
            # Add delay based on timing
            if i > 0:
                prev_time = self.recorded_actions[i-1].get('time', 0)
                curr_time = action.get('time', 0)
                delay = max(0.1, curr_time - prev_time)
                config['delay'] = round(delay, 2)
            
            action_block['config'] = config
        
        self._update_sequence_view()
        
        messagebox.showinfo(
            "Recording Complete", 
            f"Added {len(self.recorded_actions)} actions to the canvas!\n\n"
            "You can now:\n"
            "- Edit properties by double-clicking nodes\n"
            "- Rearrange by dragging\n"
            "- Run the macro with F5"
        )
    
    def _demo_recording_info(self):
        """Show info about recording in demo mode."""
        msg = (
            "DEMO MODE: pynput not installed\n\n"
            "To enable full recording functionality:\n"
            "1. Install pynput: pip install pynput\n"
            "2. Restart the application\n\n"
            "Recording features:\n"
            "- Global mouse click capture\n"
            "- Keyboard input capture\n"
            "- Automatic node creation on canvas\n"
            "- Timing preservation between actions"
        )
        messagebox.showinfo("Recording Info", msg)
    
    def _new_macro(self):
        """Create new macro."""
        if self._ask_save():
            self.canvas.clear_canvas()
            self._update_sequence_view()
            self.current_macro_file = None
            self.status_var.set("New macro created")
    
    def _open_macro(self):
        """Open existing macro."""
        if self._ask_save():
            filepath = filedialog.askopenfilename(
                title="Open Macro",
                filetypes=[("Macro files", "*.macro"), ("JSON files", "*.json"), ("All files", "*.*")]
            )
            if filepath:
                self._load_macro(filepath)
    
    def _save_macro(self):
        """Save macro."""
        if self.current_macro_file:
            self._save_macro_file(self.current_macro_file)
        else:
            self._save_macro_as()
    
    def _save_macro_as(self):
        """Save macro as new file."""
        filepath = filedialog.asksaveasfilename(
            title="Save Macro",
            defaultextension=".macro",
            filetypes=[("Macro files", "*.macro"), ("JSON files", "*.json"), ("All files", "*.*")]
        )
        if filepath:
            self._save_macro_file(filepath)
            self.current_macro_file = filepath
    
    def _save_macro_file(self, filepath: str):
        """Save macro to file."""
        data = {
            'version': '1.0',
            'created': datetime.now().isoformat(),
            'actions': [action for action in self.canvas.actions]
        }
        
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
        
        self.status_var.set(f"Saved to {filepath}")
    
    def _load_macro(self, filepath: str):
        """Load macro from file."""
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            self.canvas.clear_canvas()
            
            for action_data in data.get('actions', []):
                # Recreate action on canvas
                self.canvas.add_action_block(
                    action_data['type'],
                    action_data['x'],
                    action_data['y']
                )
            
            self.current_macro_file = filepath
            self._update_sequence_view()
            self.status_var.set(f"Loaded {filepath}")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load macro: {e}")
    
    def _clear_canvas(self):
        """Clear all actions."""
        if messagebox.askyesno("Confirm", "Clear all actions?"):
            self.canvas.clear_canvas()
            self._update_sequence_view()
    
    def _delete_selected(self):
        """Delete selected action."""
        if self.canvas.selected_action:
            self.canvas.delete(self.canvas.selected_action['rect_id'])
            self.canvas.delete(self.canvas.selected_action['label_id'])
            self.canvas.actions.remove(self.canvas.selected_action)
            self.canvas.selected_action = None
            self._update_sequence_view()
    
    def _export_python(self):
        """Export macro as Python script."""
        filepath = filedialog.asksaveasfilename(
            title="Export as Python",
            defaultextension=".py",
            filetypes=[("Python files", "*.py"), ("All files", "*.*")]
        )
        if filepath:
            self._generate_python_script(filepath)
    
    def _export_json(self):
        """Export macro as JSON."""
        filepath = filedialog.asksaveasfilename(
            title="Export as JSON",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if filepath:
            data = {
                'version': '1.0',
                'actions': [action for action in self.canvas.actions]
            }
            with open(filepath, 'w') as f:
                json.dump(data, f, indent=2)
    
    def _generate_python_script(self, filepath: str):
        """Generate standalone Python script."""
        sequence = self.canvas.get_sequence()
        
        script = '''#!/usr/bin/env python3
"""
Auto-generated macro script from Macro Whiteboard
Generated: {timestamp}
"""
import time
import sys
import os

# Add parent directory to import core modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from core.mouse import Mouse
    from core.keyboard import Keyboard
    CORE_AVAILABLE = True
except ImportError:
    print("Core modules not available")
    CORE_AVAILABLE = False

def run_macro():
    if not CORE_AVAILABLE:
        print("Cannot run: core modules missing")
        return
    
    mouse = Mouse()
    keyboard = Keyboard()
    
    print("Starting macro...")
    
'''
        script = script.format(timestamp=datetime.now().isoformat())
        
        for action in sequence:
            action_type = action['type']
            config = action.get('config', {})
            
            if action_type == 'click':
                x = config.get('x', 0)
                y = config.get('y', 0)
                script += f'    mouse.click({x}, {y})\n'
            
            elif action_type == 'key_press':
                key = config.get('key', '')
                script += f'    keyboard.tap(ord("{key}"))\n'
            
            elif action_type == 'wait':
                delay = config.get('delay', 1.0)
                script += f'    time.sleep({delay})\n'
            
            # Add delay
            delay = config.get('delay', 0.1)
            script += f'    time.sleep({delay})\n'
        
        script += '''
    print("Macro completed!")

if __name__ == "__main__":
    run_macro()
'''
        
        with open(filepath, 'w') as f:
            f.write(script)
        
        self.status_var.set(f"Exported to {filepath}")
    
    def _export_macro(self):
        """Export macro (alias for save as)."""
        self._save_macro_as()
    
    def _ask_save(self) -> bool:
        """Ask to save current macro."""
        if self.canvas.actions:
            response = messagebox.askyesnocancel("Save?", "Save current macro?")
            if response:
                self._save_macro()
                return True
            elif response is None:
                return False
        return True
    
    def _exit_app(self):
        """Exit application."""
        if self._ask_save():
            self.root.quit()
    
    def _show_about(self):
        """Show about dialog."""
        messagebox.showinfo("About", 
                           "Macro Whiteboard v1.0\n\n"
                           "A universal macro creation tool for any game or application.\n\n"
                           "Features:\n"
                           "• Visual drag-and-drop interface\n"
                           "• Click, keyboard, image search actions\n"
                           "• Record and playback\n"
                           "• Export to Python/JSON")
    
    def _show_docs(self):
        """Show documentation."""
        docs = """
MACRO WHITEBOARD USAGE
======================

1. ADD ACTIONS:
   - Drag actions from the left palette onto the canvas
   - Or click an action type then click on canvas

2. CONFIGURE ACTIONS:
   - Double-click an action to edit properties
   - Set coordinates, delays, keys, images, etc.

3. ORGANIZE:
   - Drag actions to reposition
   - Delete with Del key
   - Sequence runs top-to-bottom

4. RUN:
   - Click ▶️ Run or press F5
   - Click ⏹️ Stop or press Esc to stop

5. SAVE/EXPORT:
   - Save as .macro file
   - Export as Python script
   - Export as JSON

ACTION TYPES:
- Mouse: Click, Double Click, Right Click, Move, Drag, Scroll
- Keyboard: Key Press, Key Combo, Type Text
- Vision: Image Search, Image Search + Click, Color Search
- Control: Wait, Loop, Conditional
- Other: Comment/Notes
"""
        messagebox.showinfo("Documentation", docs)
    
    def run(self):
        """Start the application."""
        self.root.mainloop()


def main():
    """Main entry point."""
    app = MacroWhiteboard()
    app.run()


if __name__ == "__main__":
    main()
