NAME = 'file_extractor'
DESCRIPTION = 'Extract files from archives (ZIP, TAR, etc.)'
import zipfile
import tarfile
import os

def run(args, cwd=None):
    archive_path = args.get('path')
    extract_to = args.get('to', '.')
    
    # Resolve archive_path to an absolute path
    search_paths = []
    if cwd:
        search_paths.append(cwd)
    search_paths.append(os.getcwd())
    search_paths.append(os.path.expanduser('~'))
    search_paths.append('/data/data/com.termux/files/home/')
    search_paths.append('/sdcard/Download/')
    
    resolved_path = None
    for base in search_paths:
        candidate = os.path.join(base, archive_path)
        if os.path.exists(candidate):
            resolved_path = candidate
            break
    
    if not resolved_path:
        # If still not found, try the path as-is (absolute or relative to cwd)
        if os.path.exists(archive_path):
            resolved_path = archive_path
        else:
            return f'Error: File {archive_path} not found'
    
    archive_path = resolved_path
    
    if archive_path.endswith('.zip'):
        with zipfile.ZipFile(archive_path, 'r') as zipf:
            zipf.extractall(extract_to)
            num_files = len(zipf.namelist())
            return f'Extracted {num_files} files to {extract_to}'
    elif archive_path.endswith('.tar') or archive_path.endswith('.tar.gz') or archive_path.endswith('.tgz'):
        with tarfile.open(archive_path, 'r:*') as tarf:
            num_files = len(tarf.getnames())
            return f'Extracted {num_files} files to {extract_to}'
    else:
        return 'Unsupported archive format. Supported: .zip, .tar, .tar.gz, .tgz'