# Macro Whiteboard Recorder - User Guide

## Overview
The Macro Whiteboard now includes a powerful **Recorder** feature that captures your mouse clicks and keyboard presses in real-time, automatically creating action nodes on the canvas.

## Features

### 🎯 What Gets Recorded
- **Mouse Clicks**: Left, right, and middle clicks with exact screen coordinates
- **Keyboard Presses**: All key presses including special keys (Enter, Space, Ctrl, etc.)
- **Mouse Movement**: Significant cursor movements (filtered to avoid noise)
- **Timing Information**: Delays between actions are preserved

### 🔴 How to Use the Recorder

1. **Start Recording**
   - Click the **⏺️ Record** button in the toolbar
   - Or use the menu: `Run > Record Actions`
   - Status bar will show: `🔴 RECORDING: Click/Type anywhere (Esc to stop)`

2. **Perform Your Actions**
   - Switch to any game or application
   - Perform the sequence you want to record:
     - Click buttons
     - Type text
     - Move the cursor
   - All actions are captured globally (works across all windows)

3. **Stop Recording**
   - Press **ESC** key (recommended)
   - Or click the **⏺️ Record** button again
   - Status bar will show: `Recording stopped - Actions added to canvas`

4. **Review & Edit**
   - Recorded actions appear as nodes on the canvas
   - Each node is color-coded by action type:
     - 🟢 Green: Mouse clicks
     - 🔵 Blue: Keyboard inputs
     - 🟠 Orange: Vision actions
     - 🟣 Purple: Control flow
   - Double-click any node to edit properties
   - Drag nodes to rearrange
   - Delete unwanted nodes with `Del` key

### ⚙️ Requirements

#### Windows
- Works out of the box with core modules
- Full recording and playback support

#### Linux
- Requires `pynput`: `pip install pynput`
- Requires X11 display server
- May need permissions for global hooks

#### macOS
- Requires `pynput`: `pip install pynput`
- Needs Accessibility permissions in System Preferences

### 📊 Recording Details

**Action Properties Captured:**
| Action Type | Properties Recorded |
|-------------|---------------------|
| Click | x, y coordinates, button type |
| Key Press | Key name/character |
| Move | x, y coordinates (filtered) |

**Timing:**
- Delays between actions are automatically calculated
- Minimum delay: 0.1 seconds
- Preserves relative timing from your performance

**Node Layout:**
- Actions are arranged in a grid on the canvas
- 6 nodes per row, then wraps to next row
- Spacing: 140px horizontal, 80px vertical

### 💡 Tips & Best Practices

1. **Clean Recording**
   - Plan your sequence before recording
   - Avoid unnecessary movements
   - Record in short segments (10-20 actions)

2. **Post-Recording Editing**
   - Remove accidental clicks/movements
   - Adjust delays for reliability
   - Add image search actions for robustness
   - Insert comments for documentation

3. **Hybrid Approach**
   - Record rough sequence first
   - Manually refine with precise coordinates
   - Add vision-based actions for stability
   - Test and iterate

4. **Game-Specific Tips**
   - Record UI interactions (buttons, menus)
   - Capture skill rotations
   - Document farming routes
   - Create crafting macros

### 🛠️ Troubleshooting

**"DEMO MODE: pynput not installed"**
- Install pynput: `pip install pynput`
- Restart the application

**Recorder not capturing actions**
- Ensure you pressed ESC to stop (not just closed window)
- Check if another app is blocking global hooks
- On Linux: ensure X11 is running

**Too many movement nodes**
- Movement is filtered (50px threshold)
- Still too many? Edit and delete excess move nodes
- Focus on clicks/keys instead of paths

**Timing feels off during playback**
- Check individual node delays
- Increase delays for actions that need time to complete
- Add explicit Wait actions where needed

### 📝 Example Workflow

1. Open your game
2. Start recorder in whiteboard
3. Perform combo: Q → W → E → Click
4. Press ESC to stop
5. Review nodes on canvas
6. Adjust delays (add 0.2s between skills)
7. Save as `.macro` file
8. Test with F5

### 🔐 Privacy & Security

- Recording is **local only** - nothing is sent externally
- Hooks are active **only while recording**
- Listeners are properly stopped when recording ends
- No background processes remain after stopping

---

**Note:** The recorder creates nodes for manual editing and refinement. For production macros, consider adding image searches and error handling for robustness across different game states.
