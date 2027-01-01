"""WhatsApp voice messages from the owner: turn them into text, then work as usual."""
import os

from .tools import mediakit


def attach(bot):
    plain = bot._on_message

    def on_message(br, event, agents):
        audio = event.get("audio")
        if audio:
            path = bot.DIR / "media" / os.path.basename(audio)
            try:
                heard = mediakit._transcribe(path).strip()
            except Exception as error:
                br.send(event.get("from"), "ভয়েস বুঝতে পারিনি: %s" % str(error)[:250])
                return None
            finally:
                if path.is_file():
                    path.unlink()
            if not heard:
                br.send(event.get("from"), "ভয়েসে কোনো কথা পাইনি।")
                return None
            br.send(event.get("from"), "_শুনেছি:_ %s" % heard[:500])
            event = {"type": "message", "from": event.get("from"), "text": heard}
        return plain(br, event, agents)

    bot._on_message = on_message
