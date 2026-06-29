import os
import sys
import re
import shutil
import tempfile
import subprocess
import webbrowser
import xml.etree.ElementTree as ET
from typing import Optional
from fastapi import FastAPI, Request, Form, File, UploadFile, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

app = FastAPI(title="GDS Inkscape Vectorization Service")

# Allow CORS for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory status for background batch operations
batch_jobs = {}

def get_inkscape_path(custom_path: Optional[str] = None) -> Optional[str]:
    """Helper to detect Inkscape binary path."""
    if custom_path and os.path.exists(custom_path):
        return custom_path
    
    # Try looking in standard PATH
    path = shutil.which("inkscape")
    if path:
        return path
    
    # Common standard installation paths on Linux/Windows/Mac
    common_paths = [
        "/usr/bin/inkscape",
        "/usr/local/bin/inkscape",
        "/Applications/Inkscape.app/Contents/MacOS/inkscape",
        "C:\\Program Files\\Inkscape\\bin\\inkscape.exe",
        "C:\\Program Files\\Inkscape\\inkscape.exe"
    ]
    for p in common_paths:
        if os.path.exists(p):
            return p
            
    return None

def process_svg_styling(
    svg_path: str,
    image_type: str,
    canvas_size_inch: float,
    line_weight: float,
    thicken_lines: bool
):
    """Parses SVG XML to enforce GDS requirements:
    1. Grayscale -> 100% RGB Black (#000000)
    2. Canvas resizing (aspect-ratio preserved, minimum size of canvas_size_inch)
    3. Thicken line weights for AI-generated images
    """
    ET.register_namespace('', "http://www.w3.org/2000/svg")
    try:
        tree = ET.parse(svg_path)
        root = tree.getroot()
    except Exception as e:
        raise Exception(f"Failed to parse traced SVG XML: {str(e)}")

    # 1. Enforce 100% RGB Black for filled and stroked paths
    for elem in root.iter():
        # Clean tag namespace representation for comparison
        tag = elem.tag.split('}')[-1]
        
        # Check direct attributes
        fill = elem.get('fill')
        if fill and fill.lower() != 'none':
            elem.set('fill', '#000000')
            
        stroke = elem.get('stroke')
        if stroke and stroke.lower() != 'none':
            elem.set('stroke', '#000000')
            
        # Parse inline styles
        style = elem.get('style')
        if style:
            parts = style.split(';')
            new_parts = []
            for part in parts:
                if not part.strip():
                    continue
                if ':' in part:
                    key, val = part.split(':', 1)
                    key = key.strip().lower()
                    val = val.strip()
                    if key == 'fill' and val.lower() != 'none':
                        new_parts.append("fill:#000000")
                    elif key == 'stroke' and val.lower() != 'none':
                        new_parts.append("stroke:#000000")
                    else:
                        new_parts.append(f"{key}:{val}")
                else:
                    new_parts.append(part)
            elem.set('style', ';'.join(new_parts))

    # 2. Resize canvas to at least canvas_size_inch x canvas_size_inch (preserving aspect ratio)
    viewbox = root.get('viewBox')
    width_val = root.get('width')
    height_val = root.get('height')
    
    w, h = 0.0, 0.0
    if viewbox:
        try:
            parts = [float(x) for x in re.split(r'[\s,]+', viewbox.strip())]
            if len(parts) == 4:
                _, _, w, h = parts
        except ValueError:
            pass

    if (w <= 0 or h <= 0) and width_val and height_val:
        # Fallback to direct width/height parsing
        try:
            w = float(re.findall(r'[\d\.]+', width_val)[0])
            h = float(re.findall(r'[\d\.]+', height_val)[0])
        except Exception:
            pass

    # Scale calculation
    if w > 0 and h > 0:
        r = w / h
        if r >= 1.0:
            # Width is larger or equal, scale height to target minimum
            h_in = canvas_size_inch
            w_in = canvas_size_inch * r
        else:
            # Height is larger, scale width to target minimum
            w_in = canvas_size_inch
            h_in = canvas_size_inch / r
        root.set('width', f"{w_in:.3f}in")
        root.set('height', f"{h_in:.3f}in")
    else:
        # Hard fallback
        root.set('width', f"{canvas_size_inch}in")
        root.set('height', f"{canvas_size_inch}in")

    # 3. Add stroke or thicken existing lines for AI images if requested
    if image_type == 'ai' or thicken_lines:
        weight_str = f"{line_weight}pt"
        for elem in root.iter():
            tag = elem.tag.split('}')[-1]
            if tag in ['path', 'line', 'polyline', 'polygon', 'rect', 'circle', 'ellipse']:
                # Update attributes or style to apply stroke thickness
                style = elem.get('style')
                if style:
                    parts = style.split(';')
                    new_parts = []
                    has_stroke = False
                    has_stroke_width = False
                    for part in parts:
                        if not part.strip():
                            continue
                        if ':' in part:
                            key, val = part.split(':', 1)
                            key = key.strip().lower()
                            val = val.strip()
                            if key == 'stroke-width':
                                new_parts.append(f"stroke-width:{weight_str}")
                                has_stroke_width = True
                            elif key == 'stroke':
                                new_parts.append("stroke:#000000")
                                has_stroke = True
                            else:
                                new_parts.append(f"{key}:{val}")
                        else:
                            new_parts.append(part)
                    if not has_stroke:
                        new_parts.append("stroke:#000000")
                    if not has_stroke_width:
                        new_parts.append(f"stroke-width:{weight_str}")
                    elem.set('style', ';'.join(new_parts))
                else:
                    elem.set('stroke', '#000000')
                    elem.set('stroke-width', weight_str)

    # 4. Remove any original embedded raster images to keep file pure vector,
    # but only if we have actual vector paths (so we don't return an empty page if tracing failed)
    has_vector_paths = any(elem.tag.split('}')[-1] in ['path', 'polyline', 'polygon', 'rect', 'circle', 'ellipse'] for elem in root.iter())
    if has_vector_paths:
        parent_map = {c: p for p in root.iter() for c in p}
        for elem in list(root.iter()):
            tag = elem.tag.split('}')[-1]
            if tag == 'image':
                parent = parent_map.get(elem)
                if parent is not None:
                    parent.remove(elem)

    # Save output
    tree.write(svg_path, encoding='utf-8', xml_declaration=True)

def execute_trace(
    input_file: str,
    output_file: str,
    inkscape_path: str,
    brightness_threshold: float = 0.45
) -> str:
    """Invokes Potrace (primary) or Inkscape CLI (fallback) to perform Trace Bitmap."""
    potrace_path = shutil.which("potrace")
    
    if potrace_path:
        # 1. Primary Engine: Pure Potrace (super fast, robust, no GUI required)
        from PIL import Image
        temp_bmp_path = None
        try:
            # Pre-process image to 1-bit BMP using Pillow
            with Image.open(input_file) as img:
                img_gray = img.convert('L')
                # Thresholding
                threshold_val = int(brightness_threshold * 255)
                img_mono = img_gray.point(lambda p: 255 if p > threshold_val else 0)
                img_bitmap = img_mono.convert('1')
                
                with tempfile.NamedTemporaryFile(suffix='.bmp', delete=False) as tmp_bmp:
                    temp_bmp_path = tmp_bmp.name
                img_bitmap.save(temp_bmp_path)
            
            # Run potrace
            # -s: SVG output
            # -o: output file
            cmd = [potrace_path, "-s", "-o", output_file, temp_bmp_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise Exception(f"Potrace failed: {result.stderr}")
                
            if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
                raise Exception("Potrace executed but did not generate a valid SVG.")
            return output_file
        finally:
            if temp_bmp_path and os.path.exists(temp_bmp_path):
                os.remove(temp_bmp_path)
    else:
        # 2. Fallback Engine: Inkscape CLI (with GUI context)
        # selection-trace scans, smooth, stack, remove_background, speckles, smooth_corners, optimize
        actions = f"select-all;selection-trace;export-filename:{output_file};export-do;quit"
        
        cmd = [
            inkscape_path,
            input_file,
            "--batch-process",
            "--actions",
            actions
        ]
        
        # Run with Xvfb fallback wrapper on Linux in case headless complains about display
        if sys.platform.startswith('linux') and not os.environ.get('DISPLAY'):
            if shutil.which("xvfb-run"):
                cmd = ["xvfb-run", "-a"] + cmd
                
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise Exception(
                f"Inkscape CLI execution failed (Code {result.returncode}).\n"
                f"Stderr: {result.stderr}\n"
                f"Stdout: {result.stdout}"
            )
            
        # Check if the output file contains paths. If it doesn't, selection-trace failed
        if os.path.exists(output_file):
            try:
                tree = ET.parse(output_file)
                root = tree.getroot()
                has_vector_paths = any(elem.tag.split('}')[-1] in ['path', 'polyline', 'polygon', 'rect', 'circle', 'ellipse'] for elem in root.iter())
                if not has_vector_paths:
                    raise Exception(
                        "Inkscape completed but could not perform vector tracing because the 'selection-trace' action is not registered in this environment.\n"
                        "To resolve this, please install potrace on your system:\n"
                        "  sudo apt install potrace"
                    )
            except Exception as e:
                if "selection-trace" in str(e):
                    raise e
            
        if not os.path.exists(output_file) or os.path.getsize(output_file) == 0:
            raise Exception("Inkscape completed but did not generate a valid SVG output.")
            
        return output_file

@app.get("/api/check-environment")
def check_environment():
    """Verify if Inkscape and Potrace are installed."""
    ink_path = get_inkscape_path()
    xvfb_present = shutil.which("xvfb-run") is not None if sys.platform.startswith('linux') else True
    potrace_present = shutil.which("potrace") is not None
    return {
        "inkscape_installed": ink_path is not None,
        "inkscape_path": ink_path,
        "xvfb_available": xvfb_present,
        "potrace_installed": potrace_present,
        "os": sys.platform
    }

@app.post("/api/vectorize")
async def vectorize_image(
    file: UploadFile = File(...),
    image_type: str = Form("regular"),
    canvas_size_inch: float = Form(5.0),
    line_weight: float = Form(0.725),
    brightness_threshold: float = Form(0.45),
    thicken_lines: bool = Form(False),
    inkscape_path_override: Optional[str] = Form(None)
):
    """Processes a single uploaded image."""
    ink_path = get_inkscape_path(inkscape_path_override)
    if not ink_path:
        return JSONResponse(
            status_code=400,
            content={"error": "Inkscape binary could not be found. Please install Inkscape or supply the path."}
        )

    # Create temporary input and output files
    suffix = os.path.splitext(file.filename)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp_in:
        shutil.copyfileobj(file.file, tmp_in)
        tmp_in_path = tmp_in.name

    tmp_out_path = tmp_in_path + ".svg"

    try:
        # Run Inkscape CLI vectorization
        execute_trace(tmp_in_path, tmp_out_path, ink_path, brightness_threshold)
        
        # Enforce GDS formatting requirements on the output XML
        process_svg_styling(
            tmp_out_path,
            image_type,
            canvas_size_inch,
            line_weight,
            thicken_lines
        )
        
        # Return the processed file
        return FileResponse(
            tmp_out_path,
            media_type="image/svg+xml",
            filename=f"vectorized_{os.path.splitext(file.filename)[0]}.svg"
        )
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
    finally:
        # Cleanup input file; output file is returned via FileResponse, we can remove it later
        if os.path.exists(tmp_in_path):
            os.remove(tmp_in_path)

def run_batch_job(
    job_id: str,
    source_dir: str,
    output_dir: str,
    image_type: str,
    canvas_size_inch: float,
    line_weight: float,
    brightness_threshold: float,
    thicken_lines: bool,
    ink_path: str
):
    """Executes a batch job processing all images in a source directory."""
    if not os.path.exists(source_dir):
        batch_jobs[job_id] = {"status": "error", "message": f"Source directory '{source_dir}' does not exist.", "processed": 0, "total": 0}
        return
        
    os.makedirs(output_dir, exist_ok=True)
    
    # Find all PNG/JPEG images
    extensions = ('.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.webp')
    files = [f for f in os.listdir(source_dir) if f.lower().endswith(extensions)]
    
    total = len(files)
    if total == 0:
        batch_jobs[job_id] = {"status": "completed", "message": "No compatible raster images found in source folder.", "processed": 0, "total": 0}
        return
        
    batch_jobs[job_id] = {
        "status": "processing",
        "total": total,
        "processed": 0,
        "success": 0,
        "failed": 0,
        "errors": []
    }
    
    for idx, filename in enumerate(files):
        in_path = os.path.join(source_dir, filename)
        out_filename = os.path.splitext(filename)[0] + ".svg"
        out_path = os.path.join(output_dir, out_filename)
        
        try:
            # Trace image
            execute_trace(in_path, out_path, ink_path, brightness_threshold)
            
            # Post-process SVG
            process_svg_styling(
                out_path,
                image_type,
                canvas_size_inch,
                line_weight,
                thicken_lines
            )
            
            batch_jobs[job_id]["success"] += 1
        except Exception as e:
            batch_jobs[job_id]["failed"] += 1
            batch_jobs[job_id]["errors"].append(f"{filename}: {str(e)}")
            
        batch_jobs[job_id]["processed"] += 1
        
    batch_jobs[job_id]["status"] = "completed"

@app.post("/api/batch")
def start_batch_processing(
    background_tasks: BackgroundTasks,
    source_dir: str = Form(...),
    output_dir: str = Form(...),
    image_type: str = Form("regular"),
    canvas_size_inch: float = Form(5.0),
    line_weight: float = Form(0.725),
    brightness_threshold: float = Form(0.45),
    thicken_lines: bool = Form(False),
    inkscape_path_override: Optional[str] = Form(None)
):
    """Starts directory batch conversion in background."""
    ink_path = get_inkscape_path(inkscape_path_override)
    if not ink_path:
        return JSONResponse(
            status_code=400,
            content={"error": "Inkscape binary could not be found. Please install Inkscape."}
        )
        
    job_id = f"job_{len(batch_jobs) + 1}"
    batch_jobs[job_id] = {
        "status": "pending",
        "total": 0,
        "processed": 0,
        "success": 0,
        "failed": 0,
        "errors": []
    }
    
    background_tasks.add_task(
        run_batch_job,
        job_id,
        source_dir,
        output_dir,
        image_type,
        canvas_size_inch,
        line_weight,
        brightness_threshold,
        thicken_lines,
        ink_path
    )
    
    return {"job_id": job_id, "message": "Batch job started successfully."}

@app.get("/api/batch/{job_id}")
def check_batch_status(job_id: str):
    """Get the status of a background batch job."""
    if job_id not in batch_jobs:
        return JSONResponse(status_code=404, content={"error": "Job not found"})
    return batch_jobs[job_id]

@app.get("/api/browse-folders")
def browse_folders(path: Optional[str] = None):
    """Lists directories in a path for the front-end folder explorer."""
    if not path:
        path = os.path.expanduser("~")
    
    # Standardize path
    path = os.path.abspath(path)
    
    if not os.path.exists(path) or not os.path.isdir(path):
        return JSONResponse(status_code=400, content={"error": f"Path '{path}' is not a valid directory."})
        
    try:
        entries = os.listdir(path)
        folders = []
        for entry in entries:
            # Skip hidden files/folders
            if entry.startswith('.'):
                continue
            full_path = os.path.join(path, entry)
            try:
                if os.path.isdir(full_path):
                    folders.append(entry)
            except OSError:
                pass
                
        folders.sort(key=str.lower)
        
        parent_path = os.path.dirname(path)
        if parent_path == path:  # At system root
            parent_path = None
            
        return {
            "current_path": path,
            "parent_path": parent_path,
            "folders": folders
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

# Serve single-page frontend
@app.get("/", response_class=HTMLResponse)
def read_index():
    index_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return f.read()
    return "HTML file not found in static folder."

# Mount static folder
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")

if __name__ == "__main__":
    # Autostart browser window
    def open_browser():
        webbrowser.open("http://localhost:8000")
        
    # Schedule browser open in background after 1.5 seconds
    import threading
    timer = threading.Timer(1.5, open_browser)
    timer.start()
    
    # Run FastAPI
    uvicorn.run("main:app", host="127.0.0.1", port=8000, log_level="info")
