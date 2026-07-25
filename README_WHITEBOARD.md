# Macro Whiteboard - Universal Macro Creator

A visual, game-agnostic tool for creating macros for **any** game or application. This whiteboard provides a drag-and-drop interface for building automation sequences using generic functions like clicks, image searches, keyboard inputs, and more.

## Features

### 🎨 Visual Canvas Interface
- **Drag-and-drop** action blocks from the palette
- **Visual arrangement** of macro sequence on a grid canvas
- **Color-coded** action types for easy identification
- **Reposition** actions by dragging

### 🖱️ Mouse Actions
- Click (left/right/double)
- Move to position
- Drag between points
- Scroll up/down

### ⌨️ Keyboard Actions
- Single key press
- Key combinations (shortcuts)
- Type text strings

### 🔍 Vision/Image Actions
- Image search (find image on screen)
- Image search + click (find and click)
- Color search (find specific color)
- Take screenshot

### ⏳ Control Flow
- Wait/delay
- Loop start/end
- Conditional execution
- Comments/notes

### 💾 Save & Export
- Save as `.macro` files (JSON format)
- Export as standalone Python scripts
- Export as JSON data
- Load existing macros

## Usage

### Running the Application

```bash
python whiteboard.py
```

### Creating a Macro

1. **Add Actions**: Drag action blocks from the left palette onto the canvas
2. **Configure**: Double-click an action to edit its properties (coordinates, delays, keys, images, etc.)
3. **Organize**: Drag actions to reposition; sequence runs top-to-bottom, left-to-right
4. **Test**: Click "Run" (▶️) or press F5 to execute
5. **Save**: Use File > Save or Ctrl+S to save your macro

### Action Properties

Each action type has configurable properties:

| Property | Description | Applicable Actions |
|----------|-------------|-------------------|
| X, Y | Screen coordinates | Click, Move, Drag |
| Delay | Time to wait (seconds) | All actions |
| Key | Keyboard key | Key Press, Combo |
| Text | Text to type | Type Text |
| Image Path | Reference image file | Image Search |
| Threshold | Match sensitivity (0-1) | Image Search |
| Color | Hex color code | Color Search |
| Tolerance | Color match tolerance | Color Search |
| Scroll Amount | Scroll notches | Scroll |
| Loop Count | Number of iterations | Loop |
| Condition | Conditional expression | Conditional |
| Comment | Notes/documentation | Comment |

### Exporting Macros

#### As Python Script
Exports a standalone `.py` file that can be run independently:

```python
#!/usr/bin/env python3
from core.mouse import Mouse
from core.keyboard import Keyboard

mouse = Mouse()
keyboard = Keyboard()

mouse.click(500, 300)
time.sleep(0.5)
keyboard.tap(ord("A"))
```

#### As JSON
Exports raw macro data for programmatic use:

```json
{
  "version": "1.0",
  "actions": [
    {
      "id": 1,
      "type": "click",
      "x": 100,
      "y": 200,
      "config": {"delay": 0.5}
    }
  ]
}
```

## Architecture

The whiteboard is built with these components:

- **ActionPalette**: Left panel with categorized action buttons
- **CanvasWidget**: Central drawing area for arranging actions
- **PropertiesPanel**: Right panel for editing action configuration
- **MacroWhiteboard**: Main application controller

### Core Integration

On Windows, the whiteboard integrates with the existing core modules:
- `core.mouse`: Mouse control (clicks, movement, scroll)
- `core.keyboard`: Keyboard input (key presses, typing)
- `core.vision`: Image/template matching
- `core.window`: Window management

On non-Windows platforms, it runs in demo mode showing the UI without executing actions.

## Game Agnostic Design

This tool is intentionally **game-agnostic**:

- ❌ No hardcoded game-specific logic
- ❌ No game-specific coordinate presets
- ❌ No game content assumptions
- ✅ Generic input functions only
- ✅ User-defined image references
- ✅ Configurable coordinates
- ✅ Exportable to any context

You can create macros for:
- Any PC game (RPG, strategy, simulation, etc.)
- Desktop applications
- Web browsers
- Testing automation
- Repetitive task automation

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+N | New macro |
| Ctrl+O | Open macro |
| Ctrl+S | Save macro |
| Ctrl+Shift+S | Save as |
| F5 | Run macro |
| Esc | Stop macro |
| Del | Delete selected action |

## File Formats

### .macro (JSON-based)
Native format storing all action data, positions, and configurations.

### .py (Python)
Standalone executable script using core modules.

### .json
Raw data export for integration with other tools.

## Requirements

- Python 3.8+
- tkinter (usually included with Python)
- For full functionality on Windows:
  - The core modules from this repository
  - OpenCV (for image matching)
  - numpy (for image processing)

## Demo Mode

On non-Windows systems or when core modules aren't available, the application runs in demo mode:
- Full UI functionality works
- Canvas editing works
- Save/load works
- Export works
- "Run" shows what would execute (without actual input)

## Tips

1. **Use Image Search** for dynamic UI elements that move
2. **Add delays** between actions for reliability
3. **Use comments** to document complex sequences
4. **Test incrementally** - run small sections first
5. **Export to Python** for advanced customization
6. **Use loops** for repetitive patterns

## License

Same license as the parent project.

---

Created as a universal macro creation tool - bring your own game!
