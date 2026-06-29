#!/bin/bash

# Navigate to the script's directory
cd "$(dirname "$0")"

echo "========================================="
echo " GOV.UK SVG Vectorizer - Startup Script"
echo "========================================="

# Verify virtual environment exists
if [ ! -d "venv" ]; then
    echo "Virtual environment not found. Setting it up now..."
    python3 -m venv venv
    ./venv/bin/pip install fastapi uvicorn python-multipart
fi

# Check if Inkscape is installed
if ! command -v inkscape &> /dev/null; then
    echo "WARNING: Inkscape is not installed on this machine or not in PATH."
    echo "To install on Ubuntu/Debian, run: sudo apt install -y inkscape"
    echo "You can still run this server and specify custom inkscape path in the UI settings."
    echo ""
fi

echo "Starting Local Server..."
echo "Opening web browser at http://127.0.0.1:8000"
echo "Press Ctrl+C to stop the server."
echo ""

# Start FastAPI server inside virtual environment
./venv/bin/python main.py
