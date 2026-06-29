# SVG Vectorization and Automation Tool

[![Python Version](https://img.shields.io/badge/python-3.8%2B-blue?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=FastAPI&logoColor=white)](https://fastapi.tiangolo.com/)
[![Potrace](https://img.shields.io/badge/Potrace-Vectorizer-blue?style=for-the-badge)](http://potrace.sourceforge.net/)
[![Platform Support](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey?style=for-the-badge)](#installation)

A high-performance, cross-platform local web application and command-line automation interface built to convert raster images (PNG, JPEG, BMP) into standardized, pure vector SVG graphics. 

This tool is built to satisfy strict styling guidelines: enforcing grayscale formatting, 100% RGB solid black output, automatic canvas scaling to a minimum size preserving aspect ratio, and custom line-weight thickening for AI-generated line-art.

![Application Web UI](static/screenshot.png)

---

## Key Features

* **Direct Potrace Vectorization**: Integrates with the high-fidelity Potrace tracing engine, operating entirely headlessly and executing conversions in under 50 milliseconds.
* **Smart SVG Post-Processing**: An automated XML processor handles output styling directly:
  * Eliminates all colored fills/styles and replaces them with solid 100% RGB Black (#000000).
  * Automatically scales the SVG viewBox and dimension units to a minimum of 5 inches, preserving the original image's aspect ratio.
  * Optionally adds or thickens stroke outlines (default 0.725pt) for AI-generated sketches and coloring pages.
  * Strips out raw embedded base64 raster image wrappers to ensure the final SVG is a clean, pure vector graphic.
* **GDS Style Web Interface**: A clean, light-themed web portal designed following design system principles, featuring:
  * Drag-and-drop file upload with side-by-side original and vector previews.
  * Interactive folder selection modal to explore and select directory paths locally without copy-pasting absolute paths.
  * Real-time progress logs and status reports for batch conversions.
* **Developer CLI Scripts**:
  * `cli_regular.py` (Script One): Automates batch processing for standard raster images.
  * `cli_ai.py` (Script Two): Automates batch processing for AI-generated images with line-weight adjustments.

---

## Technical Architecture

The vectorization pipeline operates as follows:

```
[Input Raster (PNG/JPG)] -> [Pillow Pre-Processor] -> [Monochrome 1-Bit BMP]
                                                               |
[Optimized Vector SVG] <- [XML Post-Processor]  <- [Potrace Tracing Engine]
(Enforced Black, 5" Min,      (Remove Base64,
 0.725pt Stroke for AI)        Thicken Lines)
```

---

## Requirements

* Python 3.8 or higher
* Potrace CLI utility installed and available on the system PATH

---

## Installation

### 1. Install Potrace

Install the lightweight Potrace binary based on your operating system:

* **Linux (Ubuntu/Debian)**:
  ```bash
  sudo apt update
  sudo apt install -y potrace
  ```
* **macOS**:
  ```bash
  brew install potrace
  ```
* **Windows**:
  * Install via Chocolatey: `choco install potrace`
  * Install via Scoop: `scoop install potrace`
  * Alternatively, download the Windows zip package from the official Potrace website, extract the contents, and add the directory containing `potrace.exe` to your system environment variables (PATH).

### 2. Run the Application

The repository includes a helper shell script to configure a virtual environment, install Python dependencies, and launch the service:

```bash
chmod +x start.sh
./start.sh
```

The script will automatically start the FastAPI server on `http://127.0.0.1:8000` and open it in your default web browser.

---

## Usage Guide

### Web Interface
1. Navigate to `http://127.0.0.1:8000`.
2. **Single Image**: Upload your raster file, choose your configurations, click "Vectorize", and download the clean SVG output.
3. **Batch Processing**: Use the directory picker buttons to select your local source directory and output directory, select the image type, and click "Start Batch Job". Monitor execution progress in the real-time log window.

### Command Line Interface (CLI)

Both CLI scripts take a source directory and a destination directory as arguments.

* **For Script One (Standard Raster Images)**:
  ```bash
  ./venv/bin/python cli_regular.py /path/to/source/images /path/to/output/svgs
  ```
* **For Script Two (AI-Generated Sketches / Line-Art)**:
  ```bash
  ./venv/bin/python cli_ai.py /path/to/source/images /path/to/output/svgs
  ```

---

## Project Structure

```
├── main.py              # FastAPI server, API endpoints, XML post-processor
├── start.sh             # Venv setup and server launcher script
├── cli_regular.py       # Script One batch command-line utility
├── cli_ai.py            # Script Two batch command-line utility
├── static/
│   └── index.html       # Web UI styled following GDS principles
└── README.md            # Project documentation
```

---

## License

This project is licensed under the MIT License.
