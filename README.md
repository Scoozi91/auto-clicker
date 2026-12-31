# Box Clicker

A free, simple Windows auto-clicker that works from a list of steps. For each step you draw a box on the screen and give it a delay. When you press **Play**, the steps run in order. Each step waits its delay, plus or minus a random amount you choose, and then clicks a random spot inside its box.

- Left, right, middle or double click for each step
- Each step clicks a random point in its box after a random delay
- Each step can have a description
- **Loop groups** repeat part of the list, for example steps 1–5 ten times before moving on to steps 6–15
- **Repeat whole list** runs the full list a set number of times, or until you stop it
- **Walkthrough** shows each box on screen in turn so you can check them before playing
- Save sequences to a file and open them again later
- Stop at any time with **F8**, the **Stop** button, or by moving the mouse into the top-left corner of the screen

---

## Download

**Option 1: whole project (recommended)**
1. Click the green **Code** button at the top of this page and choose **Download ZIP**, or use [this direct link](https://github.com/Scoozi91/auto-clicker/archive/refs/heads/main.zip).
2. Right-click the downloaded ZIP and choose **Extract All…**.
3. Open the extracted `auto-clicker-main` folder.

**Option 2: just the script**
Open [`box_clicker.py`](box_clicker.py) above and click the **Download raw file** button (the down-arrow icon at the top right of the file view).

## Requirements

- Windows 10 or 11
- [Python 3.8 or newer](https://www.python.org/downloads/). When you install it, tick **"Add python.exe to PATH"** on the first screen.
- The `pynput` package. The first time you run Box Clicker, it offers to install this for you.

The script also runs on macOS and Linux with Python. On macOS you need to allow Accessibility access for Python, and the F8 hotkey is turned off there, so use the Stop button or the corner instead.

## Start it

Use any one of these:

- **Double-click `run_box_clicker.bat`.** It installs `pynput` the first time, then opens the app without a console window.
- **Right-click `box_clicker.py` → Open with → Python.** If Windows asks how to open the file, pick Python and leave "Always use this app" unchecked if you edit .py files in another program. A black console window opens beside the app. Leave it open, because closing it also closes the app.
- **From a terminal** in the project folder:
  ```
  py -m pip install -r requirements.txt
  py box_clicker.py
  ```

Tip: if you rename `box_clicker.py` to `box_clicker.pyw`, double-clicking it starts the app without a console window.

---

## How to use

### 1. Build your steps
In the **New step** section:
1. Choose an **Action**: Left click, Right click, Middle click or Double click.
2. Press **Draw box**. The screen dims. Drag a rectangle over the area you want clicked. A single click without dragging makes a one-pixel box, which always clicks exactly that spot. Press Esc or right-click to cancel.
3. Optionally type a **Description**, such as "Open menu".
4. Enter a **Delay** in seconds, for example `1.5`.
5. Press **Accept** or hit Enter. The step is added to the list.

Repeat for every step. After each step, the action and delay are kept for the next one, and the box and description are cleared.

### 2. How the delay works
The delay comes **before** the click.

- Step 1's delay is the wait after you press **Play**. That gives you time to switch to the window you want clicked.
- Every later step's delay is the wait after the previous step's click.

**Random ± (s)** adds variation. A delay of 2 with ±0.25 waits somewhere between 1.75 and 2.25 seconds, chosen fresh each time.

### 3. Edit the list
- **Edit**, or double-click a step, loads it into the form. Change anything, including redrawing the box, then press **Update step**.
- **Delete** (or the Delete key), **Move up** and **Move down** change the list.
- **Show boxes** shows every box at once, numbered, with their descriptions.

### 4. Loop part of the list
To repeat some steps several times before continuing:
1. Click the first step, then **shift-click** the last one.
2. Press **Loop selected…** and enter how many times those steps should run in a row.

Looped steps are tinted in the list and marked `┌ ×10 … └` in the **Loop** column. The list header shows the total clicks per pass, so you can check your setup.

To change a loop's count, select the same range and press **Loop selected…** again. **Remove loop** takes the loop away. You can have more than one loop group, but they can't overlap.

A loop covers positions in the list. If you move a step across the edge of a loop, that step joins or leaves the loop.

### 5. Repeat the whole list
In the **Playback** section, **Repeat whole list** sets how many times everything runs. `1` runs the list once, and `0` repeats it until you stop it.

**Example:** with 15 steps, steps 1–5 looped ×10, and Repeat whole list = 3, each pass clicks steps 1–5 ten times and then steps 6–15 once. That's 60 clicks per pass, and the whole pass runs 3 times.

### 6. Check your boxes with Walkthrough
Press **👁 Walkthrough**. Each box is shown by itself with its number, description, action, delay and loop. After the number of seconds set in **Walkthrough (s per box)**, 2 by default, it moves to the next box.

- **Space**, a click or **→** goes to the next box right away
- **←** goes back one box
- **Esc** ends the walkthrough

Walkthrough doesn't click anything.

### 7. Play
Press **▶ Play**. The main window hides so it can't cover your boxes, and a small status window in the top-right corner shows the current pass, loop run, step, description and countdown. When playback finishes or you stop it, the main window comes back.

**To stop**, use any of these:
- Press **F8**
- Click **Stop** in the status window
- Move the mouse into the **top-left corner** of your main screen

### 8. Save and open
**File → Save…** writes your steps, loops, descriptions and playback settings to a `.json` file. **File → Open…** loads one back.

---

## Troubleshooting

- **Clicks do nothing in a certain program.** If that program runs as administrator, Windows blocks clicks from normal programs. Run Box Clicker as administrator too: right-click `run_box_clicker.bat` → Run as administrator.
- **A click hit the status window.** The status window always stays on top. Drag it away from your boxes before or during playback.
- **The app closed when I closed the black window.** That console window belongs to the app. Use `run_box_clicker.bat` or rename the script to `.pyw` to run without it.
- **"Python was not found".** Install Python from python.org and tick "Add python.exe to PATH", then try again.
- **Boxes are in the wrong place.** Draw them again if you change your display scaling, resolution or monitor layout, because boxes are saved as screen pixel positions.

Before automating a game or website, check whether its rules allow auto-clickers.

---

## License

Box Clicker is free for anyone to download, use, change and share, but **it may not be sold**. That includes selling a modified version or charging for a service built on it. See [LICENSE](LICENSE) for the full terms, which are the MIT License with the Commons Clause added. If you share Box Clicker or a modified version, keep the license notice with it.
