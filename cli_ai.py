import sys
import os
import shutil
from main import run_batch_job, batch_jobs

def main():
    if len(sys.argv) < 3:
        print("GDS SVG Vectorizer - Script Two (AI Generated Images CLI)")
        print("Usage: ./venv/bin/python cli_ai.py <source_folder_path> <destination_folder_path>")
        sys.exit(1)

    source = os.path.abspath(sys.argv[1])
    dest = os.path.abspath(sys.argv[2])
    
    potrace_path = shutil.which("potrace")
    if not potrace_path:
        print("ERROR: Potrace binary not found in system PATH.")
        print("Please install Potrace (e.g. sudo apt install potrace).")
        sys.exit(1)

    print(f"Ingesting folder: {source}")
    print(f"Output folder   : {dest}")
    print("Settings: AI-Generated (Grayscale, 100% RGB Black, min 5x5 inch size, min 0.725pt line thickness)\n")
    print("Processing batch, please wait...")

    job_id = "cli_ai_job"
    run_batch_job(
        job_id=job_id,
        source_dir=source,
        output_dir=dest,
        image_type="ai",
        canvas_size_inch=5.0,
        line_weight=0.725,
        brightness_threshold=0.45,
        thicken_lines=True
    )

    res = batch_jobs[job_id]
    print("\n--- Batch Run Completed ---")
    print(f"Total processed: {res['total']}")
    print(f"Successful     : {res['success']}")
    print(f"Failed         : {res['failed']}")

    if res['failed'] > 0:
        print("\nErrors encountered:")
        for err in res['errors']:
            print(f"  - {err}")
        sys.exit(1)
    
    sys.exit(0)

if __name__ == "__main__":
    main()
