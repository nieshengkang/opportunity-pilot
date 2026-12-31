"""Start a local dashboard from an initialized Starter project."""
import sys
from pathlib import Path

if __name__ == "__main__":
    scripts = Path(__file__).resolve().parent
    # Installed under scripts/ in a project or in the versioned portable bundle.
    sys.path.insert(0, str(scripts / "canvas" if (scripts / "canvas").is_dir() else scripts))
    from server import main
    sys.exit(main(scripts.parent))
