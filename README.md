# PNGTuber

A lightweight, real-time 2-state PNGTuber desktop application built with Python and PyQt6 for livestreaming and podcasts. It switches between Idle and Speaking sprites based on live microphone input and outputs to a freely resizable capture window for OBS Studio or screen sharing.

Written by **atomseptium**.

## Features

- **2-State Audio Reactivity:** Switches cleanly between Idle and Speaking images using smoothed RMS microphone volume detection.
- **Anti-Flicker Hold Timer:** Configurable hold duration (50 ms to 1000 ms) prevents rapid sprite flickering during natural pauses between words.
- **Voice-Reactive Bounce:** Optional rhythmic hop and squash-and-stretch animation while speaking, with adjustable sensitivity (10% to 250%).
- **Scalable Dual-Window Interface:**
  - **Control Deck:** Responsive layout for loading images, selecting microphones, muting, monitoring live input volume, and tuning thresholds.
  - **Stage Window:** Scales sprites proportionally (`KeepAspectRatio`) to any window size without stretching.
- **Multiple Background Modes:** Supports Chroma Green (`#00FF00`), Chroma Magenta (`#FF00FF`), Chroma Blue (`#0000FF`), and Transparent (Frameless, always-on-top, draggable with a bottom-right resize grip).
- **Persistent Configuration:** Automatically saves image paths, microphone selection, sliders, and background settings to `pngtuber_config.json`.

## Requirements

- Python 3.9 or newer
- `PyQt6`
- `sounddevice`
- `numpy`

## Installation

1. Clone or download this repository:

   ```bash
   git clone [https://github.com/atomseptium/pngtuber.git](https://github.com/atomseptium/pngtuber.git)
   cd pngtuber
   ```

2. Install the required dependencies:

   ```bash
   pip install PyQt6 sounddevice numpy
   ```

## Usage

1. Run the application:

   ```bash
   python pngtuber.py
   ```

2. Click **Load Idle PNG** and **Load Speaking PNG** in the Control Deck to select your two avatar images.
3. Select your microphone from the **Mic** dropdown and adjust the **Threshold** slider until the status badge switches to `STATE: SPEAKING` only when you talk.
4. Resize the **PNGTuber Stage** window to your preferred dimensions.

### OBS Studio Setup

1. Add a **Window Capture** source in OBS and select `PNGTuber Stage (Capture in OBS)`.
2. Right-click the source, open **Filters**, and add a **Chroma Key** (or **Color Key**) filter matching your selected background color.

## Building a Standalone Windows Executable (.exe)

To package the script into a single `.exe` with a custom `icon.ico`:

1. Place `icon.ico` in the same directory as `pngtuber.py`.
2. Install PyInstaller:

   ```bash
   pip install pyinstaller
   ```

3. Build the executable:

   ```bash
   pyinstaller --noconfirm --onefile --windowed --icon="icon.ico" --add-data="icon.ico;." --collect-all sounddevice --name "PNGTuber" pngtuber.py
   ```

The compiled executable will be generated at `dist/PNGTuber.exe`. Settings will be saved in `pngtuber_config.json` in the same directory as the `.exe`.

## License

MIT License

Copyright (c) 2026 atomseptium

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
