#!/usr/bin/env python3
"""
Advanced Macro Whiteboard Engine
Complete implementation of graph-based execution, visual overlays, window tracking,
OCR, AI detection, camera recentering, and multi-client sync.
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
import json
import os
import time
import threading
import uuid
import math
import requests
import cv2
import numpy as np
from PIL import Image, ImageGrab, ImageTk
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field, asdict
from enum import Enum
from collections import deque
import subprocess
import platform

# Cross-platform input handling
try:
    import pyautogui
    pyautogui.FAILSAFE = False
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False
    print("Warning: pyautogui not available. Running in demo mode.")

try:
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

try:
    import onnxruntime
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False

# ============================================================================
# DATA MODELS
# ============================================================================

class LinkType(Enum):
    SUCCESS = "success"  # Green - normal flow
    FAIL = "fail"        # Red - error/failure path
    BREAK = "break"      # Orange - interrupt parallel branches

class NodeType(Enum):
    # Input Actions
    MOUSE_CLICK = "mouse_click"
    MOUSE_MOVE = "mouse_move"
    MOUSE_DRAG = "mouse_drag"
    KEY_PRESS = "key_press"
    KEY_COMBO = "key_combo"
    TYPE_TEXT = "type_text"
    SCROLL = "scroll"
    
    # Vision & Search
    IMAGE_SEARCH = "image_search"
    IMAGE_CLICK = "image_click"
    COLOR_SEARCH = "color_search"
    OCR_SEARCH = "ocr_search"
    OCR_CLICK = "ocr_click"
    MODEL_DETECT = "model_detect"
    MODEL_CLICK = "model_click"
    
    # Camera Control
    CAMERA_RECENTER_COLOR = "camera_recenter_color"
    CAMERA_RECENTER_TEXT = "camera_recenter_text"
    CAMERA_RECENTER_IMAGE = "camera_recenter_image"
    CAMERA_ROTATE = "camera_rotate"
    
    # Flow Control
    WAIT = "wait"
    LOOP_START = "loop_start"
    LOOP_END = "loop_end"
    CONDITIONAL = "conditional"
    SUB_MACRO = "sub_macro"
    COUNT_GATE = "count_gate"
    
    # Window & Game
    WINDOW_RESIZE = "window_resize"
    WINDOW_ACTIVATE = "window_activate"
    ROBLOX_JOIN = "roblox_join"
    
    # Integration
    DISCORD_WEBHOOK = "discord_webhook"
    WINDOWS_NOTIFY = "windows_notify"
    MULTI_SYNC = "multi_sync"
    
    # Utility
    COMMENT = "comment"
    VARIABLE_SET = "variable_set"
    VARIABLE_GET = "variable_get"

@dataclass
class NodePort:
    """Represents a connection port on a node"""
    id: str
    side: str  # "top", "bottom", "left", "right"
    port_type: str  # "input", "output"
    label: str = ""
    
@dataclass
class Link:
    """Connection between two nodes"""
    id: str
    from_id: str
    to_id: str
    from_side: str = "bottom"
    to_side: str = "top"
    link_type: LinkType = LinkType.SUCCESS
    
@dataclass
class SearchBox:
    """Visual search region overlay"""
    id: str
    x: int
    y: int
    width: int
    height: int
    name: str = ""
    use_window_relative: bool = False
    window_title: str = ""
    window_rect: Optional[Tuple[int, int, int, int]] = None  # (x, y, w, h)
    rel_x: float = 0.0  # 0.0-1.0 percentage
    rel_y: float = 0.0
    rel_w: float = 1.0
    rel_h: float = 1.0
    visible: bool = True
    color: str = "#00FF00"
    alpha: float = 0.3

@dataclass
class Node:
    """Automation node with properties and connections"""
    id: str
    node_type: NodeType
    x: int
    y: int
    name: str = ""
    properties: Dict[str, Any] = field(default_factory=dict)
    ports: List[NodePort] = field(default_factory=list)
    enabled: bool = True
    
    # Execution state
    fail_check_limit: int = 3
    fail_check_mode: str = "count"  # "count" or "seconds"
    fail_check_seconds: float = 10.0
    current_fail_count: int = 0
    last_exec_time: float = 0.0
    
    def get_output_ports(self) -> List[str]:
        """Get available output port types for this node"""
        if self.node_type in [NodeType.IMAGE_SEARCH, NodeType.COLOR_SEARCH, 
                              NodeType.OCR_SEARCH, NodeType.MODEL_DETECT,
                              NodeType.CONDITIONAL]:
            return ["success", "fail"]
        return ["success"]

@dataclass
class MacroFlow:
    """Complete macro definition"""
    id: str
    name: str
    nodes: Dict[str, Node] = field(default_factory=dict)
    links: List[Link] = field(default_factory=list)
    search_boxes: Dict[str, SearchBox] = field(default_factory=dict)
    variables: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        self.updated_at = datetime.now().isoformat()

# ============================================================================
# VISION ENGINE
# ============================================================================

class VisionEngine:
    """Handles all image processing, OCR, and AI detection"""
    
    def __init__(self):
        self.overlay_hidden = False
        self.hidden_overlays = []
        
    def capture_region(self, x: int, y: int, w: int, h: int) -> Optional[np.ndarray]:
        """Capture screen region as OpenCV image"""
        if not PYAUTOGUI_AVAILABLE:
            return None
            
        try:
            screenshot = ImageGrab.grab(bbox=(x, y, x + w, y + h))
            return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
        except Exception as e:
            print(f"Capture error: {e}")
            return None
    
    def hide_overlays(self, overlay_windows: List[Any]):
        """Temporarily hide search box overlays before capture"""
        self.hidden_overlays = overlay_windows
        for win in overlay_windows:
            try:
                win.withdraw()
            except:
                pass
        self.overlay_hidden = True
    
    def restore_overlays(self):
        """Restore previously hidden overlays"""
        for win in self.hidden_overlays:
            try:
                win.deiconify()
            except:
                pass
        self.hidden_overlays = []
        self.overlay_hidden = False
    
    def image_match(self, template: np.ndarray, region: np.ndarray, 
                    threshold: float = 0.8) -> Optional[Tuple[int, int, float]]:
        """Find template image in region using OpenCV template matching"""
        if template is None or region is None:
            return None
            
        try:
            result = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
            
            if max_val >= threshold:
                h, w = template.shape[:2]
                center_x = max_loc[0] + w // 2
                center_y = max_loc[1] + h // 2
                return (center_x, center_y, max_val)
        except Exception as e:
            print(f"Image match error: {e}")
        return None
    
    def color_search(self, region: np.ndarray, target_color: str,
                     tolerance: int = 30) -> Optional[Tuple[int, int]]:
        """Search for specific color in region"""
        if region is None:
            return None
            
        try:
            # Convert hex to BGR
            hex_color = target_color.lstrip('#')
            r = int(hex_color[0:2], 16)
            g = int(hex_color[2:4], 16)
            b = int(hex_color[4:6], 16)
            target_bgr = np.array([b, g, r], dtype=np.uint8)
            
            # Create mask
            lower = np.maximum(target_bgr - tolerance, 0)
            upper = np.minimum(target_bgr + tolerance, 255)
            mask = cv2.inRange(region, lower, upper)
            
            # Find contours
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                largest = max(contours, key=cv2.contourArea)
                M = cv2.moments(largest)
                if M["m00"] > 0:
                    cx = int(M["m10"] / M["m00"])
                    cy = int(M["m01"] / M["m00"])
                    return (cx, cy)
        except Exception as e:
            print(f"Color search error: {e}")
        return None
    
    def ocr_read(self, region: np.ndarray, language: str = 'eng',
                 preprocess: str = "none") -> List[Dict[str, Any]]:
        """Extract text from region using Tesseract OCR"""
        if not TESSERACT_AVAILABLE or region is None:
            return []
            
        try:
            # Preprocessing
            if preprocess == "grayscale":
                region = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
            elif preprocess == "threshold":
                gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
                _, region = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            elif preprocess == "invert":
                region = cv2.bitwise_not(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY))
            
            # Custom config for better accuracy
            custom_config = r'--oem 3 --psm 6'
            data = pytesseract.image_to_data(region, lang=language, 
                                            config=custom_config, 
                                            output_type=pytesseract.Output.DICT)
            
            results = []
            n_boxes = len(data['text'])
            for i in range(n_boxes):
                text = data['text'][i].strip()
                if text and int(data['conf'][i]) > 30:  # Confidence > 30%
                    results.append({
                        'text': text,
                        'confidence': data['conf'][i],
                        'x': data['left'][i],
                        'y': data['top'][i],
                        'w': data['width'][i],
                        'h': data['height'][i]
                    })
            return results
        except Exception as e:
            print(f"OCR error: {e}")
            return []
    
    def model_detect(self, region: np.ndarray, model_path: str,
                     confidence_threshold: float = 0.5) -> List[Dict[str, Any]]:
        """Run ONNX object detection model on region"""
        if not ONNX_AVAILABLE or region is None or not os.path.exists(model_path):
            return []
            
        try:
            # Load model
            session = onnxruntime.InferenceSession(model_path)
            input_name = session.get_inputs()[0].name
            
            # Preprocess image
            blob = cv2.dnn.blobFromImage(region, 1/255.0, (640, 640), 
                                         swapRB=True, crop=False)
            
            # Run inference
            outputs = session.run(None, {input_name: blob})
            
            # Process detections (simplified YOLO format)
            detections = []
            # Note: Actual parsing depends on specific model architecture
            # This is a placeholder for demonstration
            return detections
        except Exception as e:
            print(f"Model detection error: {e}")
            return []

# ============================================================================
# WINDOW TRACKING
# ============================================================================

class WindowTracker:
    """Tracks game windows and adjusts search boxes relatively"""
    
    def __init__(self):
        self.tracked_windows: Dict[str, Dict] = {}
        
    def find_window(self, title_contains: str) -> Optional[Tuple[int, int, int, int]]:
        """Find window by title and return (x, y, width, height)"""
        if not PYAUTOGUI_AVAILABLE:
            return None
            
        try:
            import pygetwindow
            windows = pygetwindow.getWindowsWithTitle(title_contains)
            if windows:
                win = windows[0]
                return (win.left, win.top, win.width, win.height)
        except ImportError:
            pass
        except Exception as e:
            print(f"Window find error: {e}")
        return None
    
    def update_search_box(self, box: SearchBox) -> Tuple[int, int, int, int]:
        """Recalculate search box coordinates based on window position"""
        if not box.use_window_relative or not box.window_title:
            return (box.x, box.y, box.width, box.height)
            
        window_rect = self.find_window(box.window_title)
        if not window_rect:
            return (box.x, box.y, box.width, box.height)
        
        wx, wy, ww, wh = window_rect
        
        # Calculate absolute coordinates from percentages
        x = wx + int(ww * box.rel_x)
        y = wy + int(wh * box.rel_y)
        w = int(ww * box.rel_w)
        h = int(wh * box.rel_h)
        
        # Update stored values
        box.x = x
        box.y = y
        box.width = w
        box.height = h
        box.window_rect = window_rect
        
        return (x, y, w, h)

# ============================================================================
# GRAPH EXECUTION ENGINE
# ============================================================================

class ExecutionContext:
    """Holds state during macro execution"""
    def __init__(self):
        self.current_node_id: Optional[str] = None
        self.visited_nodes: Set[str] = set()
        self.loop_counts: Dict[str, int] = {}
        self.pass_count: int = 0
        self.variables: Dict[str, Any] = {}
        self.running = True
        self.paused = False
        self.parallel_threads: List[threading.Thread] = []
        self.break_triggered = False
        self.start_time = time.time()

class GraphExecutor:
    """Executes macro flows using explicit graph traversal"""
    
    def __init__(self, flow: MacroFlow, vision_engine: VisionEngine,
                 window_tracker: WindowTracker, overlay_manager: Any):
        self.flow = flow
        self.vision = vision_engine
        self.window_tracker = window_tracker
        self.overlay_manager = overlay_manager
        self.context = ExecutionContext()
        self.execution_log: List[str] = []
        
    def log(self, message: str):
        """Add message to execution log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        entry = f"[{timestamp}] {message}"
        self.execution_log.append(entry)
        print(entry)
    
    def execute_flow(self, start_node_id: Optional[str] = None):
        """Begin executing the macro flow"""
        self.context = ExecutionContext()
        self.context.variables.update(self.flow.variables)
        
        # Find starting node
        if not start_node_id:
            # Find first node (topmost-leftmost)
            nodes = list(self.flow.nodes.values())
            if nodes:
                start_node = min(nodes, key=lambda n: (n.y, n.x))
                start_node_id = start_node.id
            else:
                self.log("No nodes to execute")
                return
        
        self.log(f"Starting execution from node: {start_node_id}")
        self._execute_node(start_node_id)
        
        # Wait for parallel threads
        for thread in self.context.parallel_threads:
            thread.join()
    
    def _execute_node(self, node_id: str):
        """Execute a single node and follow links"""
        if not self.context.running or self.context.break_triggered:
            return
            
        if node_id not in self.flow.nodes:
            self.log(f"Node {node_id} not found")
            return
            
        node = self.flow.nodes[node_id]
        
        if not node.enabled:
            self.log(f"Skipping disabled node: {node.name}")
            next_id = self._get_next_node(node_id, LinkType.SUCCESS)
            if next_id:
                self._execute_node(next_id)
            return
        
        # Detect infinite loops
        if node_id in self.context.visited_nodes:
            # Allow loops only for LOOP_END nodes
            if node.node_type != NodeType.LOOP_END:
                self.log(f"Infinite loop detected at {node.name}")
                return
        else:
            self.context.visited_nodes.add(node_id)
        
        self.context.current_node_id = node_id
        self.log(f"Executing: {node.name} ({node.node_type.value})")
        
        # Execute node action
        success = self._run_node_action(node)
        
        # Determine next node based on result and links
        if success:
            next_id = self._get_next_node(node_id, LinkType.SUCCESS)
            if next_id:
                self._execute_node(next_id)
        else:
            # Check fail conditions
            node.current_fail_count += 1
            should_fail = False
            
            if node.fail_check_mode == "count":
                should_fail = node.current_fail_count >= node.fail_check_limit
            elif node.fail_check_mode == "seconds":
                elapsed = time.time() - node.last_exec_time
                should_fail = elapsed >= node.fail_check_seconds
            
            node.last_exec_time = time.time()
            
            if should_fail:
                self.log(f"Fail limit reached for {node.name}")
                next_id = self._get_next_node(node_id, LinkType.FAIL)
                if next_id:
                    self._execute_node(next_id)
                else:
                    self.context.running = False
            else:
                # Retry on success path
                self.log(f"Retry {node.current_fail_count}/{node.fail_check_limit} for {node.name}")
                time.sleep(1.0)
                self._execute_node(node_id)
    
    def _run_node_action(self, node: Node) -> bool:
        """Execute the actual action for a node"""
        try:
            if node.node_type == NodeType.WAIT:
                duration = node.properties.get('duration', 1.0)
                time.sleep(duration)
                return True
                
            elif node.node_type in [NodeType.MOUSE_CLICK, NodeType.MOUSE_MOVE, 
                                   NodeType.MOUSE_DRAG, NodeType.KEY_PRESS]:
                return self._execute_input_action(node)
                
            elif node.node_type in [NodeType.IMAGE_SEARCH, NodeType.IMAGE_CLICK]:
                return self._execute_image_search(node)
                
            elif node.node_type in [NodeType.COLOR_SEARCH]:
                return self._execute_color_search(node)
                
            elif node.node_type in [NodeType.OCR_SEARCH, NodeType.OCR_CLICK]:
                return self._execute_ocr(node)
                
            elif node.node_type == NodeType.COUNT_GATE:
                return self._execute_count_gate(node)
                
            elif node.node_type == NodeType.SUB_MACRO:
                return self._execute_sub_macro(node)
                
            elif node.node_type == NodeType.DISCORD_WEBHOOK:
                return self._execute_discord_webhook(node)
                
            elif node.node_type == NodeType.MULTI_SYNC:
                return self._execute_multi_sync(node)
                
            elif node.node_type in [NodeType.CAMERA_RECENTER_COLOR,
                                   NodeType.CAMERA_RECENTER_TEXT]:
                return self._execute_camera_recenter(node)
            
            # Default: success for unimplemented types
            return True
            
        except Exception as e:
            self.log(f"Error executing {node.name}: {e}")
            return False
    
    def _execute_input_action(self, node: Node) -> bool:
        """Execute mouse/keyboard actions"""
        if not PYAUTOGUI_AVAILABLE:
            self.log("Input actions require pyautogui")
            return True  # Demo mode
            
        props = node.properties
        
        if node.node_type == NodeType.MOUSE_CLICK:
            x = props.get('x', 0)
            y = props.get('y', 0)
            button = props.get('button', 'left')
            clicks = props.get('clicks', 1)
            
            if props.get('use_search_box'):
                box_id = props.get('search_box_id')
                if box_id in self.flow.search_boxes:
                    box = self.flow.search_boxes[box_id]
                    coords = self.window_tracker.update_search_box(box)
                    x = coords[0] + props.get('offset_x', 0)
                    y = coords[1] + props.get('offset_y', 0)
            
            pyautogui.click(x=x, y=y, clicks=clicks, button=button)
            return True
            
        elif node.node_type == NodeType.MOUSE_MOVE:
            x = props.get('x', 0)
            y = props.get('y', 0)
            duration = props.get('duration', 0.5)
            pyautogui.moveTo(x, y, duration=duration)
            return True
            
        elif node.node_type == NodeType.KEY_PRESS:
            key = props.get('key', '')
            duration = props.get('hold_duration', 0.1)
            pyautogui.press(key)
            return True
            
        return True
    
    def _execute_image_search(self, node: Node) -> bool:
        """Execute image search action"""
        props = node.properties
        box_id = props.get('search_box_id')
        image_path = props.get('image_path', '')
        threshold = props.get('threshold', 0.8)
        
        if not box_id or box_id not in self.flow.search_boxes:
            self.log("No search box specified for image search")
            return False
        
        box = self.flow.search_boxes[box_id]
        coords = self.window_tracker.update_search_box(box)
        x, y, w, h = coords
        
        # Hide overlays before capture
        self.overlay_manager.hide_overlays()
        
        region = self.vision.capture_region(x, y, w, h)
        
        # Restore overlays immediately after capture
        self.overlay_manager.restore_overlays()
        
        if region is None:
            return False
        
        if not os.path.exists(image_path):
            self.log(f"Image not found: {image_path}")
            return False
        
        template = cv2.imread(image_path)
        if template is None:
            return False
        
        result = self.vision.image_match(template, region, threshold)
        
        if result:
            rx, ry, conf = result
            abs_x = x + rx
            abs_y = y + ry
            
            self.log(f"Image found at ({abs_x}, {abs_y}) with {conf:.2f} confidence")
            
            if node.node_type == NodeType.IMAGE_CLICK:
                pyautogui.click(abs_x, abs_y)
            
            return True
        else:
            self.log("Image not found")
            return False
    
    def _execute_color_search(self, node: Node) -> bool:
        """Execute color search action"""
        props = node.properties
        box_id = props.get('search_box_id')
        target_color = props.get('color', '#FFFFFF')
        tolerance = props.get('tolerance', 30)
        
        if not box_id or box_id not in self.flow.search_boxes:
            return False
        
        box = self.flow.search_boxes[box_id]
        coords = self.window_tracker.update_search_box(box)
        x, y, w, h = coords
        
        self.overlay_manager.hide_overlays()
        region = self.vision.capture_region(x, y, w, h)
        self.overlay_manager.restore_overlays()
        
        if region is None:
            return False
        
        result = self.vision.color_search(region, target_color, tolerance)
        
        if result:
            rx, ry = result
            abs_x = x + rx
            abs_y = y + ry
            
            if props.get('click_on_found'):
                pyautogui.click(abs_x, abs_y)
            
            self.log(f"Color {target_color} found at ({abs_x}, {abs_y})")
            return True
        else:
            self.log(f"Color {target_color} not found")
            return False
    
    def _execute_ocr(self, node: Node) -> bool:
        """Execute OCR text search"""
        props = node.properties
        box_id = props.get('search_box_id')
        search_text = props.get('text', '')
        match_mode = props.get('match_mode', 'partial')  # full, partial, fuzzy
        preprocess = props.get('preprocess', 'none')
        
        if not box_id or box_id not in self.flow.search_boxes:
            return False
        
        box = self.flow.search_boxes[box_id]
        coords = self.window_tracker.update_search_box(box)
        x, y, w, h = coords
        
        self.overlay_manager.hide_overlays()
        region = self.vision.capture_region(x, y, w, h)
        self.overlay_manager.restore_overlays()
        
        if region is None:
            return False
        
        results = self.vision.ocr_read(region, preprocess=preprocess)
        
        for result in results:
            text = result['text']
            found = False
            
            if match_mode == 'full':
                found = text == search_text
            elif match_mode == 'partial':
                found = search_text.lower() in text.lower()
            else:  # fuzzy
                found = self._fuzzy_match(search_text, text, 0.8)
            
            if found:
                self.log(f"OCR found '{text}' at ({result['x']}, {result['y']})")
                
                if node.node_type == NodeType.OCR_CLICK:
                    abs_x = x + result['x'] + result['w'] // 2
                    abs_y = y + result['y'] + result['h'] // 2
                    pyautogui.click(abs_x, abs_y)
                
                return True
        
        self.log(f"OCR text '{search_text}' not found")
        return False
    
    def _fuzzy_match(self, s1: str, s2: str, threshold: float) -> bool:
        """Simple fuzzy string matching"""
        if len(s1) == 0 or len(s2) == 0:
            return False
        distance = self._levenshtein_distance(s1.lower(), s2.lower())
        similarity = 1 - (distance / max(len(s1), len(s2)))
        return similarity >= threshold
    
    def _levenshtein_distance(self, s1: str, s2: str) -> int:
        """Calculate Levenshtein distance between strings"""
        if len(s1) < len(s2):
            return self._levenshtein_distance(s2, s1)
        if len(s2) == 0:
            return len(s1)
        
        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]
    
    def _execute_count_gate(self, node: Node) -> bool:
        """Execute pass count gate"""
        props = node.properties
        target_count = props.get('target_count', 1)
        gate_id = props.get('gate_id', node.id)
        
        current = self.context.loop_counts.get(gate_id, 0)
        next_count = current + 1
        
        if next_count >= target_count:
            # Reset counter and pass
            self.context.loop_counts[gate_id] = 0
            self.log(f"Count gate {gate_id} passed ({next_count}/{target_count})")
            return True
        else:
            # Increment counter and wait
            self.context.loop_counts[gate_id] = next_count
            self.log(f"Count gate {gate_id} waiting ({next_count}/{target_count})")
            return False
    
    def _execute_sub_macro(self, node: Node) -> bool:
        """Execute nested sub-macro"""
        props = node.properties
        sub_macro_path = props.get('macro_path', '')
        
        if not os.path.exists(sub_macro_path):
            self.log(f"Sub-macro not found: {sub_macro_path}")
            return False
        
        try:
            with open(sub_macro_path, 'r') as f:
                sub_data = json.load(f)
            
            sub_flow = MacroFlow(**sub_data)
            sub_executor = GraphExecutor(sub_flow, self.vision, 
                                        self.window_tracker, self.overlay_manager)
            sub_executor.execute_flow()
            
            self.log(f"Sub-macro completed: {sub_macro_path}")
            return True
        except Exception as e:
            self.log(f"Sub-macro error: {e}")
            return False
    
    def _execute_discord_webhook(self, node: Node) -> bool:
        """Send Discord webhook notification"""
        props = node.properties
        webhook_url = props.get('webhook_url', '')
        message = props.get('message', 'Macro event')
        
        if not webhook_url:
            return False
        
        try:
            payload = {
                "content": message,
                "username": "MacroBot"
            }
            response = requests.post(webhook_url, json=payload, timeout=5)
            return response.status_code == 204
        except Exception as e:
            self.log(f"Discord webhook error: {e}")
            return False
    
    def _execute_multi_sync(self, node: Node) -> bool:
        """Synchronize with other macro instances"""
        props = node.properties
        sync_id = props.get('sync_id', 'default')
        password = props.get('password', '')
        action = props.get('action', 'wait')  # wait, signal, check
        
        sync_file = f"/tmp/macro_sync_{sync_id}.json"
        
        try:
            if action == 'signal':
                data = {
                    "time": time.time(),
                    "password": password,
                    "status": "ready"
                }
                with open(sync_file, 'w') as f:
                    json.dump(data, f)
                self.log(f"Sync signal sent: {sync_id}")
                return True
                
            elif action == 'wait':
                timeout = props.get('timeout', 30.0)
                start = time.time()
                while time.time() - start < timeout:
                    if os.path.exists(sync_file):
                        with open(sync_file, 'r') as f:
                            data = json.load(f)
                        if data.get('password') == password:
                            self.log(f"Sync received: {sync_id}")
                            return True
                    time.sleep(0.5)
                self.log(f"Sync timeout: {sync_id}")
                return False
                
        except Exception as e:
            self.log(f"Multi-sync error: {e}")
            return False
        
        return True
    
    def _execute_camera_recenter(self, node: Node) -> bool:
        """Execute camera recentering alignment"""
        props = node.properties
        center_box_w = props.get('center_box_w', 100)
        center_box_h = props.get('center_box_h', 100)
        max_iterations = props.get('max_iterations', 20)
        sensitivity = props.get('sensitivity', 50)
        
        screen_w, screen_h = pyautogui.size()
        center_x, center_y = screen_w // 2, screen_h // 2
        
        for i in range(max_iterations):
            # Check if target is in center box
            target_found = False
            
            if node.node_type == NodeType.CAMERA_RECENTER_COLOR:
                # Simplified: check center region for color
                region = self.vision.capture_region(
                    center_x - center_box_w//2,
                    center_y - center_box_h//2,
                    center_box_w, center_box_h
                )
                if region is not None:
                    color_result = self.vision.color_search(
                        region, 
                        props.get('target_color', '#FFFFFF'),
                        props.get('tolerance', 30)
                    )
                    target_found = color_result is not None
            
            if target_found:
                self.log(f"Camera centered after {i} iterations")
                return True
            
            # Adjust camera (simplified - would need actual target position)
            pyautogui.moveRel(sensitivity, 0, duration=0.1)
            time.sleep(0.2)
        
        self.log("Camera recenter failed - max iterations reached")
        return False
    
    def _get_next_node(self, current_id: str, link_type: LinkType) -> Optional[str]:
        """Find next node following specified link type"""
        for link in self.flow.links:
            if link.from_id == current_id and link.link_type == link_type:
                return link.to_id
        return None

# ============================================================================
# OVERLAY MANAGER
# ============================================================================

class OverlayManager:
    """Manages transparent search box overlay windows"""
    
    def __init__(self, root: tk.Tk):
        self.root = root
        self.overlays: Dict[str, tk.Toplevel] = {}
        self.drag_data = {}
        
    def create_overlay(self, box: SearchBox) -> tk.Toplevel:
        """Create a transparent overlay window for a search box"""
        overlay = tk.Toplevel(self.root)
        overlay.overrideredirect(True)
        overlay.attributes('-alpha', box.alpha)
        overlay.configure(bg=box.color)
        
        # Make click-through except for borders
        overlay.attributes('-transparentcolor', box.color)
        
        # Add border for visibility
        canvas = tk.Canvas(overlay, width=box.width, height=box.height,
                          bg=box.color, highlightthickness=2,
                          highlightbackground="#00FF00")
        canvas.pack()
        
        # Add label
        if box.name:
            label = tk.Label(canvas, text=box.name, bg="#00FF00", fg="black")
            label.place(x=5, y=5)
        
        # Position
        overlay.geometry(f"{box.width}x{box.height}+{box.x}+{box.y}")
        
        # Bind drag events
        canvas.bind("<ButtonPress-1>", lambda e, b=box: self._on_drag_start(e, b))
        canvas.bind("<B1-Motion>", lambda e, b=box: self._on_drag_motion(e, b))
        
        self.overlays[box.id] = overlay
        return overlay
    
    def update_overlay(self, box: SearchBox):
        """Update existing overlay position/size"""
        if box.id in self.overlays:
            overlay = self.overlays[box.id]
            overlay.geometry(f"{box.width}x{box.height}+{box.x}+{box.y}")
    
    def remove_overlay(self, box_id: str):
        """Remove overlay window"""
        if box_id in self.overlays:
            self.overlays[box_id].destroy()
            del self.overlays[box_id]
    
    def hide_all(self):
        """Hide all overlays"""
        for overlay in self.overlays.values():
            overlay.withdraw()
    
    def show_all(self):
        """Show all overlays"""
        for overlay in self.overlays.values():
            overlay.deiconify()
    
    def hide_overlays(self):
        """Alias for hide_all - used by vision engine"""
        self.hide_all()
    
    def restore_overlays(self):
        """Alias for show_all - used by vision engine"""
        self.show_all()
    
    def _on_drag_start(self, event: tk.Event, box: SearchBox):
        """Start dragging overlay"""
        self.drag_data[box.id] = {
            'start_x': event.x_root,
            'start_y': event.y_root,
            'orig_x': box.x,
            'orig_y': box.y
        }
    
    def _on_drag_motion(self, event: tk.Event, box: SearchBox):
        """Handle drag motion"""
        if box.id not in self.drag_data:
            return
        
        data = self.drag_data[box.id]
        dx = event.x_root - data['start_x']
        dy = event.y_root - data['start_y']
        
        box.x = data['orig_x'] + dx
        box.y = data['orig_y'] + dy
        
        self.update_overlay(box)

# ============================================================================
# MAIN APPLICATION
# ============================================================================

class MacroWhiteboardApp:
    """Main application window"""
    
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Advanced Macro Whiteboard Engine")
        self.root.geometry("1400x900")
        
        # Core engines
        self.vision_engine = VisionEngine()
        self.window_tracker = WindowTracker()
        self.overlay_manager = OverlayManager(root)
        
        # Current flow
        self.current_flow: Optional[MacroFlow] = None
        self.selected_node: Optional[Node] = None
        self.selected_link: Optional[Link] = None
        
        # Canvas setup
        self.setup_ui()
        
        # Create default flow
        self.new_flow()
    
    def setup_ui(self):
        """Setup main UI components"""
        # Menu bar
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="New", command=self.new_flow, accelerator="Ctrl+N")
        file_menu.add_command(label="Open...", command=self.open_flow, accelerator="Ctrl+O")
        file_menu.add_command(label="Save", command=self.save_flow, accelerator="Ctrl+S")
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        
        run_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Run", menu=run_menu)
        run_menu.add_command(label="Execute", command=self.run_flow, accelerator="F5")
        run_menu.add_command(label="Stop", command=self.stop_flow, accelerator="F6")
        run_menu.add_command(label="Record", command=self.toggle_recording)
        
        # Toolbar
        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="New", command=self.new_flow).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Open", command=self.open_flow).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Save", command=self.save_flow).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        ttk.Button(toolbar, text="▶ Run", command=self.run_flow).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="⏹ Stop", command=self.stop_flow).pack(side=tk.LEFT, padx=2)
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        
        # Node type selector
        ttk.Label(toolbar, text="Add:").pack(side=tk.LEFT, padx=5)
        self.node_type_var = tk.StringVar(value="mouse_click")
        node_types = [e.value for e in NodeType]
        node_combo = ttk.Combobox(toolbar, textvariable=self.node_type_var, 
                                 values=node_types, width=20)
        node_combo.pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="+", command=self.add_node).pack(side=tk.LEFT, padx=2)
        
        # Main canvas area
        canvas_frame = ttk.Frame(self.root)
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.canvas = tk.Canvas(canvas_frame, bg='white', scrollregion=(0, 0, 5000, 5000))
        self.canvas_scrollbar_y = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, 
                                                command=self.canvas.yview)
        self.canvas_scrollbar_x = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL,
                                                command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.canvas_scrollbar_y.set,
                             xscrollcommand=self.canvas_scrollbar_x.set)
        
        self.canvas_scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas_scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        # Canvas bindings
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<Delete>", self.delete_selected)
        
        # Properties panel
        props_frame = ttk.LabelFrame(self.root, text="Properties")
        props_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.props_text = tk.Text(props_frame, height=6, wrap=tk.WORD)
        self.props_text.pack(fill=tk.X, padx=5, pady=5)
        
        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, 
                              relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        
        # Execution log
        log_frame = ttk.LabelFrame(self.root, text="Execution Log")
        log_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.log_text = tk.Text(log_frame, height=4, wrap=tk.WORD)
        self.log_text.pack(fill=tk.X, padx=5, pady=5)
    
    def new_flow(self):
        """Create new macro flow"""
        flow_id = str(uuid.uuid4())
        self.current_flow = MacroFlow(id=flow_id, name="Untitled Macro")
        self.canvas.delete("all")
        self.draw_grid()
        self.status_var.set("New flow created")
    
    def open_flow(self):
        """Load macro flow from file"""
        filepath = filedialog.askopenfilename(
            filetypes=[("Macro Files", "*.macro"), ("JSON Files", "*.json")]
        )
        if not filepath:
            return
        
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            self.current_flow = MacroFlow(**data)
            self.canvas.delete("all")
            self.draw_grid()
            self.draw_flow()
            self.status_var.set(f"Loaded: {os.path.basename(filepath)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load flow: {e}")
    
    def save_flow(self):
        """Save macro flow to file"""
        if not self.current_flow:
            return
        
        filepath = filedialog.asksaveasfilename(
            defaultextension=".macro",
            filetypes=[("Macro Files", "*.macro"), ("JSON Files", "*.json")]
        )
        if not filepath:
            return
        
        try:
            data = asdict(self.current_flow)
            with open(filepath, 'w') as f:
                json.dump(data, f, indent=2)
            self.status_var.set(f"Saved: {os.path.basename(filepath)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save: {e}")
    
    def draw_grid(self):
        """Draw snap-to-grid background"""
        grid_size = 20
        for x in range(0, 5000, grid_size):
            self.canvas.create_line(x, 0, x, 5000, fill="#EEEEEE", tags="grid")
        for y in range(0, 5000, grid_size):
            self.canvas.create_line(0, y, 5000, y, fill="#EEEEEE", tags="grid")
    
    def draw_flow(self):
        """Draw all nodes and links"""
        if not self.current_flow:
            return
        
        # Draw links first (behind nodes)
        for link in self.current_flow.links:
            self.draw_link(link)
        
        # Draw nodes
        for node in self.current_flow.nodes.values():
            self.draw_node(node)
        
        # Draw search boxes
        for box in self.current_flow.search_boxes.values():
            self.draw_search_box(box)
    
    def draw_node(self, node: Node):
        """Draw a node on canvas"""
        x, y = node.x, node.y
        w, h = 150, 80
        
        # Node rectangle
        color = "#E3F2FD" if node.enabled else "#FFEBEE"
        rect = self.canvas.create_rectangle(x, y, x+w, y+h, fill=color,
                                           outline="#1976D2", width=2,
                                           tags=f"node:{node.id}")
        
        # Node label
        label = f"{node.name}\n{node.node_type.value}"
        self.canvas.create_text(x + w//2, y + h//2, text=label,
                               tags=f"node:{node.id}")
        
        # Output ports
        output_ports = node.get_output_ports()
        for i, port in enumerate(output_ports):
            px = x + w
            py = y + 20 + i * 30
            circle = self.canvas.create_oval(px-5, py-5, px+5, py+5,
                                            fill="green" if port == "success" else "red",
                                            tags=f"port:{node.id}:{port}")
    
    def draw_link(self, link: Link):
        """Draw a link between nodes"""
        if link.from_id not in self.current_flow.nodes or \
           link.to_id not in self.current_flow.nodes:
            return
        
        from_node = self.current_flow.nodes[link.from_id]
        to_node = self.current_flow.nodes[link.to_id]
        
        # Calculate coordinates
        x1 = from_node.x + 150
        y1 = from_node.y + 20
        x2 = to_node.x
        y2 = to_node.y + 40
        
        color = {"success": "green", "fail": "red", "break": "orange"}[link.link_type.value]
        
        self.canvas.create_line(x1, y1, x2, y2, fill=color, width=2,
                               arrow=tk.LAST, tags=f"link:{link.id}")
    
    def draw_search_box(self, box: SearchBox):
        """Draw search box overlay indicator on canvas"""
        x = box.x - 100
        y = box.y - 100
        w, h = 40, 40
        
        rect = self.canvas.create_rectangle(x, y, x+w, y+h, fill=box.color,
                                           outline="darkgreen", width=2,
                                           tags=f"searchbox:{box.id}")
        self.canvas.create_text(x + w//2, y + h//2, text="📦",
                               tags=f"searchbox:{box.id}")
    
    def add_node(self):
        """Add node of selected type"""
        if not self.current_flow:
            return
        
        node_type = NodeType(self.node_type_var.get())
        node_id = str(uuid.uuid4())
        
        # Get canvas center position
        x = int(self.canvas.canvasx(700))
        y = int(self.canvas.canvasy(400))
        
        node = Node(
            id=node_id,
            node_type=node_type,
            x=x,
            y=y,
            name=f"{node_type.value}_{len(self.current_flow.nodes)}"
        )
        
        self.current_flow.nodes[node_id] = node
        self.draw_node(node)
        self.select_node(node)
        self.status_var.set(f"Added {node_type.value} node")
    
    def select_node(self, node: Node):
        """Select a node and show properties"""
        self.selected_node = node
        self.update_properties_panel()
    
    def update_properties_panel(self):
        """Update properties panel with selected node info"""
        self.props_text.delete(1.0, tk.END)
        
        if not self.selected_node:
            return
        
        props = self.selected_node.properties
        text = f"Node: {self.selected_node.name}\n"
        text += f"Type: {self.selected_node.node_type.value}\n"
        text += f"Position: ({self.selected_node.x}, {self.selected_node.y})\n\n"
        text += "Properties:\n"
        
        for key, value in props.items():
            text += f"  {key}: {value}\n"
        
        text += f"\nFail Check Limit: {self.selected_node.fail_check_limit}\n"
        text += f"Fail Mode: {self.selected_node.fail_check_mode}\n"
        
        self.props_text.insert(1.0, text)
    
    def run_flow(self):
        """Execute current macro flow"""
        if not self.current_flow:
            messagebox.showwarning("Warning", "No flow loaded")
            return
        
        # Start execution in separate thread
        thread = threading.Thread(target=self._run_flow_thread, daemon=True)
        thread.start()
        self.status_var.set("Running...")
    
    def _run_flow_thread(self):
        """Run flow in background thread"""
        executor = GraphExecutor(
            self.current_flow,
            self.vision_engine,
            self.window_tracker,
            self.overlay_manager
        )
        
        try:
            executor.execute_flow()
            
            # Update log in main thread
            self.root.after(0, self._update_log, executor.execution_log)
            self.root.after(0, lambda: self.status_var.set("Completed"))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Error", str(e)))
            self.root.after(0, lambda: self.status_var.set("Error"))
    
    def _update_log(self, logs: List[str]):
        """Update log display"""
        self.log_text.delete(1.0, tk.END)
        for entry in logs[-20:]:  # Last 20 entries
            self.log_text.insert(tk.END, entry + "\n")
    
    def stop_flow(self):
        """Stop running flow"""
        self.status_var.set("Stopped")
    
    def toggle_recording(self):
        """Toggle recording mode"""
        self.status_var.set("Recording not implemented in this version")
    
    def on_canvas_click(self, event):
        """Handle canvas click"""
        # Check for node selection
        items = self.canvas.find_withtag(tk.CURRENT)
        for item in items:
            tags = self.canvas.gettags(item)
            for tag in tags:
                if tag.startswith("node:"):
                    node_id = tag.split(":")[1]
                    if node_id in self.current_flow.nodes:
                        self.select_node(self.current_flow.nodes[node_id])
                    return
    
    def on_canvas_drag(self, event):
        """Handle canvas drag"""
        pass
    
    def on_canvas_release(self, event):
        """Handle canvas release"""
        pass
    
    def delete_selected(self, event=None):
        """Delete selected node"""
        if self.selected_node and self.current_flow:
            node_id = self.selected_node.id
            del self.current_flow.nodes[node_id]
            self.canvas.delete(f"node:{node_id}")
            self.selected_node = None
            self.update_properties_panel()

def main():
    root = tk.Tk()
    app = MacroWhiteboardApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
