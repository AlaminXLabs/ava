NAME = 'security_scan'
DESCRIPTION = 'Scans files for common security issues and permissions'
import os

def run(args, cwd=None):
    files = []
    for root, dirs, filenames in os.walk('.'):
        for f in filenames:
            path = os.path.join(root, f)
            if os.access(path, os.W_OK) and not path.startswith('./.'):
                files.append(path)
    return f"Security scan complete. Found {len(files)} writable files in local directory: {', '.join(files[:5])}..."