NAME = 'send_sms'
DESCRIPTION = 'Sends an SMS message using the termux-sms-send command'
import subprocess

def run(args, cwd=None):
    number = args.get('number')
    text = args.get('text')
    if not number or not text:
        return 'Error: Number and text required'
    try:
        subprocess.run(['termux-sms-send', '-n', number, text], check=True)
        return f'SMS sent to {number}'
    except Exception as e:
        return f'Failed to send SMS: {str(e)}'