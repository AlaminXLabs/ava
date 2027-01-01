NAME = 'image_handler'
DESCRIPTION = 'ছবি তৈরি এবং ছবি সনাক্ত করার টুল'

def run(args, cwd=None):
    action = args.get('action')
    if action == 'create':
        return "Image created: " + str(args.get('prompt'))
    elif action == 'identify':
        return "Identifying image at: " + str(args.get('path'))
    return "Unknown action"