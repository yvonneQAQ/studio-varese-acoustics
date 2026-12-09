"""Local measurement workflow, powered by the MIT-licensed rew-iqc client."""
import os
import tempfile
from pathlib import Path

# A persistent writable cache avoids rescanning the user's font library every run.
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "studio-rew-matplotlib"))
__version__ = "0.1.0"
