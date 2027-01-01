NAME = 'file_creator'
DESCRIPTION = 'বিভিন্ন ফরম্যাটের ফাইল তৈরি করার টুল (txt, json, zip, pdf, docx)'
import json
import zipfile

def run(args, cwd=None):
    action = args.get('action')
    filename = args.get('name')
    content = args.get('content', '')
    
    if action == 'txt':
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(content)
        return f'Text file {filename} created.'
    elif action == 'json':
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(content, f, ensure_ascii=False, indent=4)
        return f'JSON file {filename} created.'
    elif action == 'zip':
        with zipfile.ZipFile(filename, 'w') as zipf:
            for file in args.get('files', []):
                zipf.write(file)
        return f'ZIP file {filename} created.'
    return 'Unsupported format'